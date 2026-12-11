"""Read a versioned human scope decision for the local release harness."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import UTC, date, datetime
from http.client import HTTPException, HTTPSConnection
from typing import Any
from uuid import UUID


class ScopeError(ValueError):
    """The human scope decision cannot be verified for this landing."""


def notion_id(value: object) -> str:
    """Normalize a Notion page or block identifier before constructing an API path."""
    if not isinstance(value, str):
        raise ValueError("Expected a Notion UUID")
    return str(UUID(value))


@dataclass(frozen=True)
class ScopeDecision:
    """An inspectable decision plus a fingerprint of its identity, revision and content."""

    page_id: str
    block_id: str
    last_edited_time: str
    sha256: str
    scope: tuple[str, ...]
    authority: str
    reviewer_id: str
    reviewed_on: str
    state_page_id: str
    state_last_edited_time: str

    def receipt(self) -> dict[str, str]:
        """Return the technical reference retained in ignored local release state."""
        return {
            "page_id": self.page_id,
            "block_id": self.block_id,
            "last_edited_time": self.last_edited_time,
            "sha256": self.sha256,
            "reviewer_id": self.reviewer_id,
            "state_page_id": self.state_page_id,
            "state_last_edited_time": self.state_last_edited_time,
        }


def _notion_get(endpoint: str, object_id: str) -> dict[str, Any]:
    token = os.environ.get("NOTION_TOKEN")
    if not token:
        raise ScopeError("Set NOTION_TOKEN with read access to the scope decision")
    connection = HTTPSConnection("api.notion.com", timeout=10)
    try:
        connection.request("GET", f"/v1/{endpoint}/{object_id}", headers={
            "Authorization": f"Bearer {token}",
            "Notion-Version": "2025-09-03",
        })
        response = connection.getresponse()
        if response.status != 200:
            raise ScopeError(f"Notion scope decision unavailable (HTTP {response.status})")
        raw = response.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ScopeError("Notion approval evidence exceeds the response limit")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ScopeError("Notion returned an invalid object")
        return payload
    except (OSError, HTTPException, json.JSONDecodeError, UnicodeError) as exc:
        raise ScopeError("Could not read the decision from the Notion API") from exc
    finally:
        connection.close()


def _revision(record: dict[str, Any]) -> str:
    edited = record["last_edited_time"]
    edited_at = datetime.fromisoformat(edited.replace("Z", "+00:00"))
    if edited_at.utcoffset() is None or edited_at > datetime.now(UTC):
        raise ScopeError("Notion revision is missing a timezone or is future-dated")
    return edited


def state_revision(page_id: str) -> dict[str, str]:
    """Read the identity and last-edited revision of the active capability baseline."""
    page = _notion_get("pages", page_id)
    try:
        if (page["object"] != "page" or notion_id(page["id"]) != page_id
                or page["archived"] is not False or page["in_trash"] is not False):
            raise ScopeError("Expected the active Notion capability baseline page")
        return {"state_page_id": page_id, "state_last_edited_time": _revision(page)}
    except ScopeError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ScopeError("Invalid Notion capability baseline revision") from exc


def read_decision(
    page_id: str, block_id: str, scope: tuple[str, ...], state_page_id: str, reviewer_id: str,
) -> ScopeDecision:
    """Resolve a current leaf decision on its owning page, matching the exact track order.

    Notion supplies the last editor, account type, current record and revision.
    The clone administrator supplies the trusted human identity independently of
    the candidate. Free-text authority cannot satisfy the identity check.
    """
    try:
        block_id = notion_id(block_id)
    except ValueError as exc:
        raise ScopeError("Specify a valid Notion decision block UUID") from exc
    block = _notion_get("blocks", block_id)
    try:
        parent = block["parent"]
        if (block["object"] != "block" or block["type"] != "code"
                or notion_id(block["id"]) != block_id
                or parent["type"] != "page_id" or notion_id(parent["page_id"]) != page_id
                or block["archived"] is not False or block["in_trash"] is not False
                or block["has_children"] is not False):
            raise ScopeError("Expected an active top-level decision code block on the configured Notion page")
        if notion_id(block["last_edited_by"]["id"]) != reviewer_id:
            raise ScopeError("The configured human reviewer must approve the current decision revision")
        reviewer = _notion_get("users", reviewer_id)
        if (reviewer["object"] != "user" or reviewer["type"] != "person"
                or notion_id(reviewer["id"]) != reviewer_id):
            raise ScopeError("Notion scope reviewer must be a person")
        edited = _revision(block)
        content = "".join(span["plain_text"] for span in block["code"]["rich_text"])
        decision = json.loads(content)
        if decision["decision"] != "approve" or decision["scope"] != list(scope):
            raise ScopeError("Notion decision must approve this exact ordered track scope")
        state = state_revision(state_page_id)
        if (notion_id(decision["state_page_id"]) != state_page_id
                or decision["state_last_edited_time"] != state["state_last_edited_time"]):
            raise ScopeError("Notion capability baseline differs from the human-reviewed revision")
        authority = decision["authority"]
        if not isinstance(authority, str) or not authority.strip():
            raise ScopeError("Notion decision must reference the explicit human authorization")
        reviewed = date.fromisoformat(decision["reviewed_on"])
        if not 0 <= (datetime.now(UTC).date() - reviewed).days <= 14:
            raise ScopeError("Notion scope review is stale or future-dated")
    except ScopeError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ScopeError("Notion decision is missing valid scope, revision or human review evidence") from exc
    revision = json.dumps([page_id, block_id, edited, reviewer_id, content], ensure_ascii=False).encode("utf-8")
    return ScopeDecision(page_id, block_id, edited, hashlib.sha256(revision).hexdigest(),
                         scope, authority, reviewer_id, reviewed.isoformat(), **state)
