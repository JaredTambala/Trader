"""Owner-scoped immutable Library queries with commit-stable keyset pagination.

A cursor retains PostgreSQL's transaction visibility snapshot, not a timestamp
cutoff. Transactions still in progress on page one cannot appear on later pages,
even if their timestamps sort before the last row. Only immutable artifacts and
human receipts contribute; live worker status is a different read contract.
"""

import asyncio
import base64
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from trader_console_api.investigation_editors import InvestigationEditors, editor_key
from trader_research.foundation import ArtifactReference, json_payload_hash, stable_research_id
from trader_research.methodology.signal_interfaces import signal_contract
from trader_research.foundation.artifacts import research_artifact_uri
from trader_research.governance.artifacts import DOMAIN_OWNER_BY_ARTIFACT_TYPE
from trader_research.infrastructure.postgres import PostgresKnowledgeStore
from trader_research.knowledge.component_evidence import configured_component_evidence
from trader_research.methodology import ComponentDefinition
from trader_research.methodology.numerical_conformance import VALIDATOR as NUMERICAL_CONFORMANCE
from trader_research.methodology.numerical_review import OPERATION as NUMERICAL_OPERATION, numerical_review

from ..component_library_contracts import (
    ComponentEvidenceKind, ComponentEvidencePage, ComponentLibraryDetail, ComponentLibraryItem,
    ComponentLibraryPage, ComponentLibraryQuery, ComponentSourceCheck, NumericalExampleResult, SignalCaller, SourcePassage,
)
from ..contracts import PageInfo
from .database import ConsoleDatabase
from .research_authoring_bridge import SynchronousConnectionBridge, run_transaction_service
from .resources import _row_dicts
from .source_assertions import asserted_passage


class ComponentLibraryNotFound(RuntimeError):
    """No exact definition is visible to this owner and scope."""


class ComponentLibraryInvalid(ValueError):
    """A cursor or retained evidence violates the declared read contract."""


class _Cursor(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    version: int = Field(default=1, ge=1, le=1, strict=True)
    query: str = Field(pattern=r"^[0-9a-f]{64}$")
    snapshot: str = Field(max_length=10000)
    last_key: str = Field(max_length=200)
    last_id: str = Field(pattern=r"^component_[0-9a-f]{16}$")


def _query_digest(query: ComponentLibraryQuery, owner: str, scope: str, history: str | None) -> str:
    return json_payload_hash({"query": query.model_dump(exclude={"cursor"}),
                              "owner": owner, "scope": scope, "history": history})


def _decode(value: str, expected: str) -> _Cursor:
    try:
        raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
        cursor = _Cursor.model_validate_json(raw)
        if cursor.query != expected or re.fullmatch(r"[0-9]+:[0-9]+:(?:[0-9]+(?:,[0-9]+)*)?", cursor.snapshot) is None:
            raise ValueError("cursor belongs to different filters, history or owner")
        low, high, active = cursor.snapshot.split(":")
        numbers = [int(low), int(high), *(int(item) for item in active.split(",") if item)]
        if int(low) > int(high) or any(item < 0 or item > 2**63 - 1 for item in numbers):
            raise ValueError("invalid transaction snapshot")
        if active and (numbers[2:] != sorted(set(numbers[2:]))
                       or any(item < int(low) or item >= int(high) for item in numbers[2:])):
            raise ValueError("invalid active transaction set")
        return cursor
    except (ValueError, ValidationError, UnicodeError) as exc:
        raise ComponentLibraryInvalid("Library cursor is invalid; restart this collection") from exc


def _encode(value: _Cursor) -> str:
    return base64.urlsafe_b64encode(value.model_dump_json().encode()).decode().rstrip("=")


def _pin(record: dict[str, Any]) -> dict[str, Any]:
    digest = json_payload_hash(record["payload"])
    if record["source_hash"] != digest or record["metadata"].get("payload_sha256") != digest:
        raise ComponentLibraryInvalid("Immutable Library evidence has a mismatched content digest")
    if record["domain_owner"] != DOMAIN_OWNER_BY_ARTIFACT_TYPE[record["artifact_type"]]:
        raise ComponentLibraryInvalid("Library evidence has an incompatible domain owner")
    return {"artifact_type": record["artifact_type"], "path": None,
            "uri": research_artifact_uri(record["artifact_type"], record["artifact_id"]),
            "metadata": {"payload_sha256": digest}}


def _public_blockers(values: list[str]) -> tuple[str, ...]:
    """Exclude embedded worker exception payloads from public review summaries."""
    public = []
    for value in values:
        # ManagedExecutionError embeds stderr in JSON; aggregate blockers may
        # prefix that JSON with the case name. Neither form is a UI contract.
        if '"diagnostics"' in value or '"attempt_id"' in value:
            prefix = value.split("{", 1)[0].strip()
            public.append((prefix + " " if prefix else "") + "Managed check failed; inspect the classified failure.")
        else:
            public.append(value)
    return tuple(public)


def _public_case(case: dict[str, Any]) -> dict[str, Any]:
    """Project worker failures without stderr or candidate exception messages."""
    result = dict(case)
    if "failure_receipts" in result:
        result["failure_receipts"] = [
            {key: failure[key] for key in ("code", "operation", "request_index", "exit_code", "status")
             if key in failure}
            for failure in result["failure_receipts"]
        ]
    if "blockers" in result:
        result["blockers"] = _public_blockers(result["blockers"])
    return result


def _detail(row: dict[str, Any], owner: str, scope: str) -> ComponentLibraryDetail:
    try:
        record = row["definition"]
        definition = ComponentDefinition.from_dict(record["payload"])
        if (definition.definition_id != record["artifact_id"] or definition.requested_by != owner
                or definition.scope_id != scope):
            raise ComponentLibraryInvalid("Library definition identity differs from its scoped record")
        definition_ref = _pin(record)
        formal, report, implementation = row["formal_record"], row["technical_record"], row["implementation_record"]
        formal_ref = _pin(formal) if formal else None
        report_ref = _pin(report) if report else None
        implementation_ref = _pin(implementation) if implementation else None
        if formal and formal["payload"]["definition"] != definition_ref:
            raise ComponentLibraryInvalid("Formal evidence belongs to a different exact meaning")
        if report and (not implementation or report["payload"]["source_hash"] != implementation["payload"]["source_hash"]
                       or implementation["payload"]["runtime_requirements"]["component"]["definition"] != definition_ref):
            raise ComponentLibraryInvalid("Technical evidence differs from the exact implementation or meaning")
        receipt = row["human_receipt"]
        if receipt and receipt["command"]["definition_ref"] != definition_ref:
            raise ComponentLibraryInvalid("Human decision belongs to a different exact meaning")
        item = ComponentLibraryItem.model_validate(dict(
            definition_id=definition.definition_id, lineage_root_id=row["lineage_root_id"], definition_ref=definition_ref,
            name=definition.name, purpose=definition.purpose, kind=definition.kind, created_at=record["created_at"],
            formal=row["formal_status"], formal_report_ref=formal_ref,
            technical=row["technical_status"], implementation_ref=implementation_ref, technical_report_ref=report_ref,
            human=row["human_status"], human_receipt_id=receipt["receipt_id"] if receipt else None,
            human_implementation_ref=receipt["command"]["implementation_ref"] if receipt else None,
            has_successor=row["has_successor"],
        ))
        outcomes = numerical_review(definition).outcomes() if definition.operation == NUMERICAL_OPERATION else {}
        examples = {key: [NumericalExampleResult.model_validate(result) for result in results]
                    for key, results in outcomes.items()}
        required = signal_contract(definition.to_dict())
        caller = SignalCaller(required=required, recorded=row.get("recorded_contract"),
                              check=row.get("caller_check")) if required else None
        return ComponentLibraryDetail(item=item, definition=definition.to_dict(), numerical_examples=examples,
                                      signal_caller=caller,
                                      independent_numerical_cases=bool(formal and formal["payload"].get("validator") == NUMERICAL_CONFORMANCE),
                                      originating_conversation_id=row.get("originating_conversation_id"),
                                      formal_blockers=tuple(formal["payload"]["blockers"]) if formal else (),
                                      technical_blockers=_public_blockers(report["payload"]["blockers"]) if report else ())
    except (KeyError, TypeError, ValueError) as exc:
        raise ComponentLibraryInvalid("Retained component evidence is invalid") from exc


_BASE = """
WITH RECURSIVE visible AS NOT MATERIALIZED (
    SELECT * FROM research_artifacts
    WHERE immutable AND requested_by=%(owner)s AND metadata->>'scope_id'=%(scope)s
      AND artifact_type IN ('component_definition','component_formal_report',
                            'implementation_version','implementation_validation_report')
      AND txid_visible_in_snapshot(recorded_txid, %(snapshot)s::txid_snapshot)
), definitions AS (
    SELECT * FROM visible WHERE artifact_type='component_definition'
), lineage AS (
    SELECT artifact_id,artifact_id AS root_id FROM definitions WHERE payload->'predecessor'='null'::jsonb
    UNION
    SELECT d.artifact_id,l.root_id FROM definitions d JOIN lineage l
      ON d.payload->'predecessor'->>'uri'='research://postgres/component_definition/' || l.artifact_id
), items AS (
 SELECT to_jsonb(d) AS definition, d.artifact_id, d.created_at, lineage.root_id AS lineage_root_id,
        lower(d.payload->>'name') COLLATE "C" AS name_key,
        to_jsonb(f) AS formal_record, to_jsonb(t) AS technical_record,
        to_jsonb(i) AS implementation_record, h.payload AS human_receipt,
        coalesce(f.status,'unchecked') AS formal_status,
        coalesce(t.status,'unchecked') AS technical_status,
        CASE h.payload->'command'->>'action' WHEN 'adopt' THEN 'adopted'
             WHEN 'reject' THEN 'rejected' ELSE 'undecided' END AS human_status,
        EXISTS(SELECT 1 FROM definitions s WHERE s.payload->'predecessor'->>'uri'=
               'research://postgres/component_definition/' || d.artifact_id) AS has_successor
 FROM definitions d
 JOIN lineage ON lineage.artifact_id=d.artifact_id
 LEFT JOIN LATERAL (
    SELECT h.payload FROM research_component_decision_receipts h
    WHERE h.payload->>'requested_by'=%(owner)s AND h.payload->>'scope_id'=%(scope)s
      AND h.payload->'command'->'definition_ref'->>'uri'='research://postgres/component_definition/' || d.artifact_id
      AND h.payload->'command'->>'action' IN ('adopt','reject')
      AND (%(adoption)s::text IS NULL OR (h.receipt_id=%(adoption)s AND h.payload->'command'->>'action'='adopt'))
      AND txid_visible_in_snapshot(h.recorded_txid,%(snapshot)s::txid_snapshot)
    ORDER BY h.revision DESC,h.receipt_id DESC LIMIT 1
 ) h ON true
 LEFT JOIN LATERAL (
    SELECT f.* FROM visible f WHERE f.artifact_type='component_formal_report'
      AND f.payload->'definition'->>'uri'='research://postgres/component_definition/' || d.artifact_id
    ORDER BY f.created_at DESC, f.artifact_id DESC LIMIT 1
 ) f ON true
 LEFT JOIN LATERAL (
    SELECT t.* FROM visible t JOIN visible v ON v.artifact_type='implementation_version'
      AND v.artifact_id=t.payload->>'implementation_version_id'
    WHERE t.artifact_type='implementation_validation_report'
      AND v.payload->'runtime_requirements'->'component'->'definition'->>'uri'=
          'research://postgres/component_definition/' || d.artifact_id
      AND (%(adoption)s::text IS NULL OR h.payload->'command'->'report_ref'->>'uri'=
           'research://postgres/implementation_validation_report/' || t.artifact_id)
    ORDER BY t.created_at DESC,t.artifact_id DESC LIMIT 1
 ) t ON true
 LEFT JOIN visible i ON i.artifact_type='implementation_version'
      AND i.artifact_id=t.payload->>'implementation_version_id'

 WHERE (%(history)s::text IS NULL OR lineage.root_id=(SELECT root_id FROM lineage WHERE artifact_id=%(history)s))
   AND (%(identity)s::text IS NULL OR d.artifact_id=%(identity)s)
   AND (%(adoption)s::text IS NULL OR h.payload IS NOT NULL)
   AND (%(kind)s::text IS NULL OR d.payload->>'kind'=%(kind)s)
   AND (position(lower(%(search)s) in lower(d.payload->>'name'))>0
        OR position(lower(%(search)s) in lower(d.payload->>'purpose'))>0)
)
SELECT * FROM items
WHERE (%(formal)s::text IS NULL OR formal_status=%(formal)s)
  AND (%(technical)s::text IS NULL OR technical_status=%(technical)s)
  AND (%(human)s::text IS NULL OR human_status=%(human)s)
"""


# A discussion may cite the same evidence. Only Engineering or the submission-only
# saved checker can establish the origin of a checked result.
_CHECK_CONVERSATIONS = """
SELECT c.conversation_id
FROM research_conversations c
WHERE c.requested_by = %(owner)s AND c.scope_id = %(scope)s AND EXISTS (
    SELECT 1
    FROM research_conversation_turns result
    JOIN research_conversation_turns request
      ON request.conversation_id = result.conversation_id
     AND request.turn_id = result.payload->>'in_reply_to_turn_id'
    WHERE result.conversation_id = c.conversation_id
      AND (result.payload->>'role' = 'strategy_engineering'
           OR (request.payload->>'intent' = 'check_retained'
               AND result.payload->>'role' = 'system'
               AND result.payload->>'operation_key' = 'saved-check-' || NULLIF(result.payload->>'attempt_id','')))
      AND request.payload->>'role' = 'human'
      AND request.payload->>'intent' IN ('execute', 'check_retained')
      AND request.payload->'context'->'selected_ref' = %(definition)s
      AND result.payload->'context'->'selected_ref' = %(definition)s
      AND %(implementation)s IN (SELECT jsonb_array_elements(result.payload->'context'->'evidence_refs'))
      AND %(report)s IN (SELECT jsonb_array_elements(result.payload->'context'->'evidence_refs'))
)
LIMIT 2
"""


async def _has_conversation_history(connection: AsyncConnection) -> bool:
    # Installations that expose only Library evidence have no conversation ledger.
    cursor = await connection.execute(
        "SELECT to_regclass('research_conversations') IS NOT NULL "
        "AND to_regclass('research_conversation_turns') IS NOT NULL"
    )
    row = await cursor.fetchone()
    return bool(row and row[0])


async def _draft_conversation(
    connection: AsyncConnection, owner: str, scope: str, definition: dict[str, Any],
) -> str | None:
    actor = definition["actor"]
    if (definition["producer_tool"] != "research_define_component" or not isinstance(actor, str)
            or not actor.startswith("agent:specialist_attempt_") or not await _has_conversation_history(connection)):
        return None
    cursor = await connection.execute("""
        SELECT DISTINCT c.conversation_id, result.payload->>'delegation_id'
        FROM research_conversations c
        JOIN research_conversation_turns result ON result.conversation_id=c.conversation_id
        JOIN research_conversation_turns request ON request.conversation_id=c.conversation_id
          AND request.turn_id=result.payload->>'in_reply_to_turn_id'
        WHERE c.requested_by=%s AND c.scope_id=%s AND request.payload->>'role'='human'
          AND result.payload->>'role'='quant_methods_agent'
          AND result.payload->>'delegation_id' IS NOT NULL
          AND %s IN (SELECT jsonb_array_elements(result.payload->'context'->'evidence_refs'))
        """, [owner, scope, Jsonb(_pin(definition))])
    origin = None
    async for conversation, delegation in cursor:
        # The conversational authoring graph issues one attempt per delegation. A later
        # validation may return the same definition, but has a different producer.
        attempt = stable_research_id("specialist_attempt", {"delegation_id": delegation, "attempt": 1})
        if actor == f"agent:{attempt}":
            if origin is not None and origin != conversation:
                return None
            origin = conversation
    return origin


async def _check_conversation(
    connection: AsyncConnection, owner: str, scope: str, command: dict[str, Any],
) -> str | None:
    if not command.get("implementation_ref") or not command.get("report_ref"):
        return None
    if not await _has_conversation_history(connection):
        return None
    matches = await connection.execute(_CHECK_CONVERSATIONS, {
        "owner": owner, "scope": scope, "definition": Jsonb(command["definition_ref"]),
        "implementation": Jsonb(command["implementation_ref"]), "report": Jsonb(command["report_ref"]),
    })
    origins = await matches.fetchall()
    return origins[0][0] if len(origins) == 1 else None


def _checked_folder(root: Path, conversation: str, definition: str, digest: str) -> str | None:
    """Find the unique editor copy of the checked bytes independently of the latest pointer."""
    if not all(re.fullmatch(r"[a-zA-Z0-9_-]+", key) for key in (conversation, definition)):
        return None
    match = None
    try:
        directory = root.resolve() / conversation / definition
        if directory.resolve() != directory:
            return None
        for count, folder in enumerate(directory.glob("coding_workspace_*")):
            if count >= 64:
                return None
            if not re.fullmatch(r"coding_workspace_[a-zA-Z0-9_-]+", folder.name):
                continue
            source = folder / "candidate" / "implementation.py"
            if source.resolve() != source or not source.is_file():
                continue
            with source.open("rb") as stream:
                content = stream.read(512_001)
            if len(content) <= 512_000 and sha256(content).hexdigest() == digest:
                if match:
                    return None
                match = folder.name
    except (OSError, RuntimeError):
        return None
    return match


class ComponentLibraryRepository:
    """Read immutable component evidence in one server-configured Console scope."""

    def __init__(self, database: ConsoleDatabase, scope_id: str, *, source_root: Path | None = None,
                 corpus_path: Path | None = None,
                 editors: InvestigationEditors | None = None,
                 editor_conversations: frozenset[str] = frozenset()) -> None:
        """Bind the bounded pool and trusted scope, never a request body identity."""
        self._database, self._scope_id = database, scope_id
        self._source_root = source_root
        self._corpus_path = corpus_path
        self._editors = editors
        self._editor_conversations = editor_conversations

    async def assertions(self, definition: dict[str, Any], review: ComponentSourceCheck,
                         citation_id: str | None) -> SourcePassage | None:
        """Use the same corpus grant and field verifier as component authoring on a read transaction."""
        if self._corpus_path is None:
            return None
        async with self._database.transaction(repeatable_read=True) as connection:
            previous = connection.row_factory
            connection.row_factory = dict_row
            try:
                def apply() -> SourcePassage | None:
                    store = PostgresKnowledgeStore.from_connection(SynchronousConnectionBridge(connection))
                    try:
                        evidence = configured_component_evidence(self._corpus_path, store,
                            requested_by=definition["requested_by"], scope_id=self._scope_id)
                    except (OSError, ValueError, TypeError):
                        return None
                    return asserted_passage(evidence, definition, review, citation_id)

                return await run_transaction_service(apply)
            finally:
                connection.row_factory = previous

    async def _query(self, owner: str, query: ComponentLibraryQuery, *,
                     history: str | None = None, identity: str | None = None,
                     adoption: str | None = None) -> tuple[list[dict], str, str]:
        digest = _query_digest(query, owner, self._scope_id, history)
        cursor = _decode(query.cursor, digest) if query.cursor else None
        async with self._database.transaction(repeatable_read=True) as connection:
            snapshot = cursor.snapshot if cursor else (await (await connection.execute(
                "SELECT txid_current_snapshot()::text")).fetchone())[0]
            if len(snapshot) > 10000:
                raise ComponentLibraryInvalid("Library snapshot exceeds its cursor bound; retry after active work settles")
            params = {**query.model_dump(exclude={"cursor", "sort"}), "owner": owner,
                      "scope": self._scope_id, "snapshot": snapshot, "history": history,
                      "identity": identity, "adoption": adoption, "limit": query.limit + 1}
            if history:
                exists = await connection.execute(
                    "SELECT 1 FROM research_artifacts WHERE artifact_type='component_definition' "
                    "AND artifact_id=%s AND requested_by=%s AND metadata->>'scope_id'=%s "
                    "AND immutable AND txid_visible_in_snapshot(recorded_txid,%s::txid_snapshot)",
                    [history, owner, self._scope_id, snapshot])
                if not await exists.fetchone():
                    raise ComponentLibraryNotFound("Component is unavailable in this owner/scope")
            sql = _BASE
            if cursor:
                params.update(last_key=cursor.last_key, last_id=cursor.last_id)
                if query.sort == "newest":
                    try:
                        params["last_key"] = datetime.fromisoformat(cursor.last_key)
                    except ValueError as exc:
                        raise ComponentLibraryInvalid("Library date cursor is invalid") from exc
                    sql += " AND (created_at,artifact_id)<(%(last_key)s,%(last_id)s)"
                else:
                    sql += ' AND (name_key,artifact_id)>(%(last_key)s COLLATE "C",%(last_id)s)'
            sql += (" ORDER BY created_at DESC,artifact_id DESC" if query.sort == "newest"
                    else ' ORDER BY name_key COLLATE "C",artifact_id') + " LIMIT %(limit)s"
            result = await connection.execute(sql, params)
            rows = _row_dicts(result, await result.fetchall())
            if identity and rows:
                await self._resolve_editor(connection, owner, rows[0])
            return rows, snapshot, digest

    async def _resolve_editor(self, connection: AsyncConnection, owner: str, row: dict[str, Any]) -> None:
        implementation = row["implementation_record"]
        if row["human_status"] == "adopted":
            pins = row["human_receipt"]["command"]
        elif implementation and row["technical_record"]:
            pins = {"definition_ref": _pin(row["definition"]), "implementation_ref": _pin(implementation),
                    "report_ref": _pin(row["technical_record"])}
        else:
            row["originating_conversation_id"] = await _draft_conversation(connection, owner, self._scope_id, row["definition"])
            return
        origin = await _check_conversation(connection, owner, self._scope_id, pins)
        row["originating_conversation_id"] = origin
        if not pins.get("implementation_ref"):
            return
        if not implementation or _pin(implementation) != pins["implementation_ref"]:
            # A newer check cannot change the implementation selected by adoption.
            cursor = await connection.execute(
                "SELECT to_jsonb(a) FROM research_artifacts a WHERE immutable AND artifact_type='implementation_version' "
                "AND artifact_id=%s AND requested_by=%s AND metadata->>'scope_id'=%s",
                [pins["implementation_ref"]["uri"].rsplit("/", 1)[-1], owner, self._scope_id])
            saved = await cursor.fetchone()
            if not saved or _pin(saved[0]) != pins["implementation_ref"]:
                return
            implementation = saved[0]
        payload = implementation["payload"]
        if payload["runtime_requirements"]["component"]["definition"] == _pin(row["definition"]):
            row["recorded_contract"] = payload.get("entrypoint", {}).get("runtime_contract")
            report = row["technical_record"]
            if pins.get("report_ref") and (not report or _pin(report) != pins["report_ref"]):
                cursor = await connection.execute(
                    "SELECT to_jsonb(a) FROM research_artifacts a WHERE immutable "
                    "AND artifact_type='implementation_validation_report' AND artifact_id=%s "
                    "AND requested_by=%s AND metadata->>'scope_id'=%s",
                    [pins["report_ref"]["uri"].rsplit("/", 1)[-1], owner, self._scope_id])
                saved_report = await cursor.fetchone()
                report = saved_report[0] if saved_report else None
            if report and _pin(report) == pins.get("report_ref"):
                fixture = report["payload"].get("fixture") or {}
                if fixture.get("runtime_contract") == row["recorded_contract"]:
                    row["caller_check"] = fixture.get("caller_check")
            if origin and (self._editors or origin in self._editor_conversations):
                row["editor_digest"] = payload["source_hash"]

    async def list(self, owner: str, query: ComponentLibraryQuery, *, history: str | None = None) -> ComponentLibraryPage:
        """Page stable immutable membership, including failed and superseded versions."""
        rows, snapshot, digest = await self._query(owner, query, history=history)
        items = tuple(_detail(row, owner, self._scope_id).item for row in rows[:query.limit])
        continuation = None
        if len(rows) > query.limit:
            last = rows[query.limit - 1]
            key = last["created_at"].isoformat() if query.sort == "newest" else last["name_key"]
            continuation = _encode(_Cursor(query=digest, snapshot=snapshot, last_key=key, last_id=last["artifact_id"]))
        return ComponentLibraryPage(items=items, next_cursor=continuation)

    async def get(self, owner: str, definition_id: str, *, adoption: str | None = None) -> ComponentLibraryDetail:
        """Reopen a revision with its latest evidence or the exact evidence selected by an adoption."""
        rows, _, _ = await self._query(owner, ComponentLibraryQuery(limit=1), identity=definition_id, adoption=adoption)
        if not rows:
            raise ComponentLibraryNotFound("Component is unavailable in this owner/scope")
        row = rows[0]
        detail = _detail(row, owner, self._scope_id)
        if adoption is not None:
            pins = row["human_receipt"]["command"]
            item = detail.item
            if (item.human_receipt_id != adoption or item.technical != "passed"
                    or not item.implementation_ref or item.implementation_ref.to_dict() != pins.get("implementation_ref")
                    or not item.technical_report_ref or item.technical_report_ref.to_dict() != pins.get("report_ref")):
                raise ComponentLibraryInvalid("The adopted implementation and report could not be verified")
        origin = detail.originating_conversation_id
        if self._source_root and origin and row.get("editor_digest"):
            key = editor_key(origin, owner, self._editor_conversations, self._editors)
            if key is None:
                return detail
            folder = await asyncio.to_thread(_checked_folder, self._source_root, key, definition_id,
                                             row["editor_digest"])
            return detail.model_copy(update={"checked_workspace_id": folder})
        return detail

    async def evidence(self, owner: str, definition_id: str | None, artifact_type: ComponentEvidenceKind,
                       artifact_id: str, *, offset: int, limit: int) -> ComponentEvidencePage:
        """Reopen a pinned check and bounded full case rows without rerunning it.

        Only immutable owner/scoped evidence tied to this exact definition may
        enter the response. A page never splits a case, and reports a continuation
        when the one-megabyte transport bound requires fewer than requested rows.
        """
        if artifact_type not in {"component_formal_report", "component_reference_cases", "implementation_validation_report"}:
            raise ComponentLibraryInvalid("Unsupported component evidence type")
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 20:
            raise ComponentLibraryInvalid("Evidence page requires a nonnegative offset and limit from 1 to 20")
        async with self._database.transaction(repeatable_read=True) as connection:
            async def load(kind: str, identity: str) -> dict[str, Any]:
                cursor = await connection.execute(
                    "SELECT to_jsonb(a) FROM research_artifacts a WHERE immutable AND artifact_type=%s "
                    "AND artifact_id=%s AND requested_by=%s AND metadata->>'scope_id'=%s",
                    [kind, identity, owner, self._scope_id])
                row = await cursor.fetchone()
                if row is None:
                    raise ComponentLibraryNotFound("Exact component evidence is unavailable in this owner/scope")
                _pin(row[0])
                return row[0]

            record = await load(artifact_type, artifact_id)
            payload = record["payload"]
            if definition_id is None:
                if artifact_type != "component_formal_report":
                    raise ComponentLibraryInvalid("A definition is required for this evidence type")
                definition_id = payload["definition"]["uri"].rsplit("/", 1)[-1]
            definition_record = await load("component_definition", definition_id)
            definition = ComponentDefinition.from_dict(definition_record["payload"])
            if definition.definition_id != definition_id or (definition.requested_by, definition.scope_id) != (owner, self._scope_id):
                raise ComponentLibraryInvalid("Component meaning differs from the requested owner or identity")
            definition_ref = _pin(definition_record)
            cases: list[dict[str, Any]] = []
            if artifact_type == "component_formal_report":
                bound = payload.get("definition") == definition_ref
                metadata = {key: payload[key] for key in ("validator", "validator_sha256", "valid", "blockers",
                            "unresolved_fields", "reference_cases", "obligations") if key in payload}
            elif artifact_type == "component_reference_cases":
                bound = (payload.get("definition_id") == definition_id
                         and payload.get("definition_digest") == definition_ref["metadata"]["payload_sha256"])
                metadata = {key: payload[key] for key in ("schema_version", "validator", "validator_sha256", "numeric_policy",
                    "definition_id", "definition_digest", "provenance", "required_case_names",
                    "implementation_check_available", "selected") if key in payload}
                cases = (payload["worked_examples"] if payload.get("implementation_check_available") is False
                         else [*payload["cases"], *payload["rejections"]])
            else:
                implementation = await load("implementation_version", payload["implementation_version_id"])
                binding = implementation["payload"]["runtime_requirements"]["component"]
                bound = (binding["definition"] == definition_ref
                         and payload["source_hash"] == implementation["payload"]["source_hash"])
                fixture = payload.get("fixture", {})
                metadata = {key: payload[key] for key in ("valid", "warnings", "blockers") if key in payload}
                metadata["blockers"] = _public_blockers(metadata.get("blockers", []))
                metadata["implementation_ref"] = _pin(implementation)
                metadata.update({key: fixture[key] for key in ("kind", "validator", "validator_sha256", "reference_cases")
                                 if key in fixture})
                cases = fixture.get("case_results", [])
            if not bound:
                raise ComponentLibraryNotFound("Evidence does not belong to this exact component definition")
            metadata["status"] = record["status"]
            selected: list[dict[str, Any]] = []
            used = len(json.dumps(metadata, ensure_ascii=False).encode())
            for case in cases[offset:offset + limit]:
                allowed = ({"name", "input_digest", "expected_digest", "actual", "failure_receipts", "blockers", "status"}
                           if artifact_type == "implementation_validation_report" else
                           {"name", "purpose", "input", "expected", "expected_error", "input_contract", "output_contract"})
                if not isinstance(case, dict) or set(case) - allowed:
                    raise ComponentLibraryInvalid("Retained case has fields outside the canonical public evidence contract")
                case = _public_case(case)
                size = len(json.dumps(case, ensure_ascii=False).encode())
                if used + size > 990_000:
                    if not selected:
                        raise ComponentLibraryInvalid("This complete case exceeds the evidence viewer's one-megabyte bound")
                    break
                selected.append(case)
                used += size
            if used > 990_000:
                raise ComponentLibraryInvalid("Evidence metadata exceeds the viewer's one-megabyte bound")
            return ComponentEvidencePage(artifact_ref=ArtifactReference(**_pin(record)),
                definition_ref=ArtifactReference(**definition_ref),
                metadata=metadata, cases=tuple(selected),
                page=PageInfo(limit=limit, offset=offset, total=len(cases), has_more=offset + len(selected) < len(cases)))
