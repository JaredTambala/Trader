"""Read a versioned human scope decision for the local release harness."""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from http.client import HTTPException, HTTPSConnection
from collections.abc import Mapping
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
    sources: dict[str, Any]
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
    markdown = endpoint == "markdown"
    path = f"/v1/pages/{object_id}/markdown" if markdown else f"/v1/{endpoint}/{object_id}"
    headers = {"Authorization": f"Bearer {token}", "Notion-Version": "2026-12-01" if markdown else "2025-09-03"}
    for attempt in range(3):
        connection = HTTPSConnection("api.notion.com", timeout=10)
        try:
            connection.request("GET", path, headers=headers)
            response = connection.getresponse()
            if response.status == 429 and attempt < 2:
                delay = response.getheader("Retry-After", "")
                if delay.isdigit() and 0 <= int(delay) <= 10:
                    connection.close()
                    time.sleep(int(delay))
                    continue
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
    raise ScopeError("Notion API retry limit reached")


def _revision(record: dict[str, Any]) -> str:
    edited = record["last_edited_time"]
    edited_at = datetime.fromisoformat(edited.replace("Z", "+00:00"))
    if edited_at.utcoffset() is None or edited_at > datetime.now(UTC):
        raise ScopeError("Notion revision is missing a timezone or is future-dated")
    return edited


def _active_page(page_id: str) -> dict[str, Any]:
    page = _notion_get("pages", page_id)
    if (page.get("object") != "page" or notion_id(page.get("id")) != page_id
            or page.get("archived") is not False or page.get("in_trash") is not False):
        raise ScopeError("Expected an active Notion source page")
    return page


def state_revision(page_id: str) -> dict[str, str]:
    """Read the identity and last-edited revision of the active capability baseline."""
    try:
        return {"state_page_id": page_id, "state_last_edited_time": _revision(_active_page(page_id))}
    except ScopeError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ScopeError("Could not verify the Notion capability baseline revision") from exc


def _content_pin(page_id: str, *, work_item: bool) -> dict[str, str]:
    page = _active_page(page_id)
    rendered = _notion_get("markdown", page_id)
    if (rendered.get("object") != "page_markdown" or notion_id(rendered.get("id")) != page_id
            or rendered.get("truncated") is not False or rendered.get("unknown_block_ids") != []
            or not isinstance(rendered.get("markdown"), str)):
        raise ScopeError("Notion returned an incomplete scope source")
    # Database properties are not part of page Markdown. Include the actual
    # title and acceptance criteria; assignment/status changes need no new review.
    properties = page["properties"]
    title = next((p["title"] for p in properties.values() if p["type"] == "title"), None)
    if not isinstance(title, list) or not title:
        raise ScopeError("Notion scope source needs a title")
    criteria = []
    if work_item:
        criteria = properties["Acceptance criteria"]["rich_text"]
        if not criteria and not rendered["markdown"].strip():
            raise ScopeError("Notion work item has no substantive scope")
    elif not rendered["markdown"].strip():
        raise ScopeError("Notion vision page is empty")
    if not isinstance(criteria, list) or len(title) >= 25 or len(criteria) >= 25:
        raise ScopeError("Notion scope properties may be incomplete; keep long requirements in the page body")
    content = json.dumps([title, criteria, rendered["markdown"]], sort_keys=True, ensure_ascii=False)
    return {"page_id": page_id, "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest()}


def source_pins(vision_page_id: str, item_pages: Mapping[str, str]) -> dict[str, Any]:
    """Fingerprint the vision and each work item's authored body and acceptance criteria."""
    try:
        return {
            "vision": _content_pin(vision_page_id, work_item=False),
            "items": {name: _content_pin(page, work_item=True) for name, page in item_pages.items()},
        }
    except ScopeError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ScopeError("Could not verify the complete Notion scope sources") from exc


def read_decision(
    page_id: str, block_id: str, scope: tuple[str, ...], state_page_id: str, reviewer_id: str,
    vision_page_id: str, item_pages: Mapping[str, str],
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
        sources = source_pins(vision_page_id, item_pages)
        if decision["sources"] != sources:
            raise ScopeError("Notion vision or work-item scope differs from the human-approved contents")
        state = state_revision(state_page_id)
        if (notion_id(decision["state_page_id"]) != state_page_id
                or decision["state_last_edited_time"] != state["state_last_edited_time"]):
            raise ScopeError("Notion capability baseline differs from the human-reviewed revision")
        authority = decision["authority"]
        if not isinstance(authority, str) or not authority.strip():
            raise ScopeError("Notion decision must reference the explicit human authorization")
        reviewed = date.fromisoformat(decision["reviewed_on"])
        edited_on = datetime.fromisoformat(edited.replace("Z", "+00:00")).astimezone(UTC).date()
        if reviewed != edited_on:
            raise ScopeError("Declared review date differs from the authenticated Notion edit date (UTC)")
        if not 0 <= (datetime.now(UTC).date() - edited_on).days <= 14:
            raise ScopeError("Notion scope review is stale or future-dated")
    except ScopeError:
        raise
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ScopeError("Notion decision is missing valid scope, revision or human review evidence") from exc
    # Several Notion sources were read. A concurrent revocation or edit to the
    # human's record during those reads must invalidate this verification.
    if _notion_get("blocks", block_id) != block:
        raise ScopeError("Notion decision changed during verification")
    revision = json.dumps([page_id, block_id, edited, reviewer_id, content], ensure_ascii=False).encode("utf-8")
    return ScopeDecision(page_id, block_id, edited, hashlib.sha256(revision).hexdigest(),
                         scope, authority, reviewer_id, sources, reviewed.isoformat(), **state)
