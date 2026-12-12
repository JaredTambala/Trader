"""Scoped component authoring and public conversation reads over canonical ports.

Identities and capabilities enter through trusted composition, never through a
tool argument. Human decisions and conversation mutations are deliberately not
registered here. Generated source is resolved only through Coding Workspace and
admitted by the existing Experiments service against independent retained cases.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import PurePosixPath
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult

from trader_mcp.catalogue.definitions import COMPONENT_TOOL_DESCRIPTIONS
from trader_mcp.protocol.adapters import result_to_mcp_result
from trader_mcp.protocol.authoring import (
    AuthoringContextProvider, AuthoringServiceProvider, AuthoringServices,
    AuthoringToolContext, AuthoringToolDenied, DefinitionPayload, ExactReferencePayload,
    authoring_effect, resolve_authoring_access,
)
from trader_mcp.protocol.contracts import error_envelope
from trader_research.methodology import BAR_CASE_VALIDATOR, compact_bar_brief
from trader_research.experiments import PythonSourceBundle, capture_python_environment, get_implementation, submit_python_revision
from trader_research.foundation import (
    ApplicationResult, ArtifactReference, ResearchArtifactStoreError, jsonable, json_payload_hash, load_artifact_ref, success_result,
)
from trader_research.governance import (ConversationContext, ConversationError, ComponentDecisionError, ComponentDecisionNotFound)


def exact_pin(payload: Mapping[str, Any]) -> ArtifactReference:
    """Read the sole public pin shape and reject extra identity or authority fields."""
    if set(payload) != {"artifact_type", "path", "uri", "metadata"}:
        raise ValueError("exact reference requires artifact_type, path, uri and metadata only")
    pin = ConversationContext(selected_ref=ArtifactReference(**payload)).selected_ref
    assert pin is not None
    return pin


def _selected(context: AuthoringToolContext, payload: Mapping[str, Any]) -> ArtifactReference:
    pin = exact_pin(payload)
    if context.definition_ref is not None and pin != context.definition_ref:
        raise AuthoringToolDenied("definition differs from the exact delegated selection")
    return pin


def _decisions(services: AuthoringServices):
    if services.decisions is None:
        raise AuthoringToolDenied("component decision service is not configured")
    return services.decisions


class _AttemptNotFound(ValueError):
    """An exact operation has no reservation in the owned working record."""


def _report_summary(report: Mapping[str, Any]) -> dict[str, Any]:
    """Keep actual verdict and case coverage when full outputs exceed the wire budget."""
    summary = {key: report[key] for key in ("validation_id", "implementation_version_id", "valid", "status") if key in report}
    summary["blockers"] = [str(item)[:256] for item in report.get("blockers", ())[:8]]
    fixture = report.get("fixture", {})
    rows = fixture.get("case_results", ())
    summary["fixture"] = {
        "status": fixture.get("status"), "kind": fixture.get("kind"),
        "validator": fixture.get("validator"), "validator_sha256": fixture.get("validator_sha256"),
        "case_count": len(rows), "case_results": [
            {"name": row.get("name"), "status": row.get("status"),
             "blockers": [str(item)[:192] for item in row.get("blockers", ())[:1]]}
            for row in rows[:48]
        ],
    }
    # Failed outputs are the evidence needed to diagnose source, including after reply loss.
    # Keep them bounded and explicitly identify any omissions rather than returning only "failed".
    for row, projected in zip(rows, summary["fixture"]["case_results"], strict=False):
        if row.get("status") != "passed":
            detail = {key: row[key] for key in ("actual", "failure_receipts") if key in row}
            if len(json.dumps(jsonable({**summary, "next_detail": detail})).encode()) <= 16_000:
                projected.update(detail)
            else:
                projected["detail_omitted"] = "Failure output exceeds the bounded report summary."
    summary["detail_omitted"] = "Passing outputs and cases beyond the first 48 are omitted."
    return summary


def _case_outcomes(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Preserve every pinned case's disposition without its full input history."""
    return {
        "case_outcomes": [
            {"name": case["name"], "status": case["expected"].get("status", "available"),
             "reasons": case["expected"].get("reasons", []),
             "expected_digest": json_payload_hash(case["expected"])}
            for case in manifest["cases"]
        ],
        "rejection_outcomes": [
            {"name": case["name"], "expected_error": case["expected_error"]}
            for case in manifest["rejections"]
        ],
    }


def _public_result(result: ApplicationResult) -> CallToolResult:
    """Bound public evidence without leaking retained source or replacing outcomes."""
    data = dict(result.data)
    implementation = data.get("implementation_version")
    if isinstance(implementation, Mapping):
        data["implementation_version"] = {
            key: implementation[key] for key in (
                "implementation_version_id", "implementation_kind", "name", "version", "source_hash",
            ) if key in implementation
        }
    if len(json.dumps(jsonable(data)).encode()) > 24_000:
        report = data.get("implementation_validation_report")
        if isinstance(report, Mapping):
            data["implementation_validation_report"] = _report_summary(report)
        else:
            data = {"detail_omitted": "Public result exceeds 24000 bytes; use the exact retained references."}
    return CallToolResult(**result_to_mcp_result(ApplicationResult(
        ok=result.ok, operation=result.operation, data=data, artifacts=result.artifacts,
        warnings=result.warnings, errors=result.errors, schema_version=result.schema_version,
    )))


def _package_bundle(services: AuthoringServices, context: AuthoringToolContext, package_id: str) -> PythonSourceBundle:
    """Resolve exact inert package content through the existing controlled service.

The current retained package contains one entry source. Reject additional Python
modules instead of silently omitting their source or reading arbitrary host files.
Tests and other inert package files remain part of the retained package identity.
"""
    if services.coding is None or context.definition_ref is None or not context.definition_ref.uri:
        raise AuthoringToolDenied("submission requires controlled coding and an exact delegated definition")
    definition_id = context.definition_ref.uri.rsplit("/", 1)[-1]
    author = context.attempt_id
    retained = context.retained_candidate
    if retained and retained.closed_workspace_id:
        if package_id != retained.package_id or package_id != "retained_write_" + retained.source_hash:
            raise AuthoringToolDenied("saved write differs from the selected candidate")
        package = services.coding.package_closed_write(workspace_id=retained.closed_workspace_id,
            author=retained.author_attempt_id, definition_id=definition_id,
            source_hash=retained.source_hash, checker=context.attempt_id)
    else:
        package = services.coding.resolve_candidate_package(package_id)
    if retained:
        if package_id != retained.package_id or package["source_hash"] != retained.source_hash:
            raise AuthoringToolDenied("candidate differs from the exact package selected for checking")
        author = context.attempt_id if retained.closed_workspace_id else retained.author_attempt_id
    if package["attempt_id"] != author or package["build_contract_id"] != definition_id:
        raise AuthoringToolDenied("candidate package belongs to another delegated attempt or meaning")
    entry = PurePosixPath(package["implementation_path"])
    if len(entry.parts) != 1 or entry.suffix != ".py":
        raise ValueError("component packages require a top-level Python entry module")
    source = package["source_code"]
    files = package["files"]
    entry_records = [item for item in files if item.get("relative_path") == str(entry)]
    if (len(entry_records) != 1 or entry_records[0].get("content_sha256") != sha256(source.encode()).hexdigest()
            or entry_records[0].get("content_bytes") != len(source.encode())):
        raise ValueError("retained entry source differs from its exact package file manifest")
    if any(item["relative_path"].endswith(".py") and item["relative_path"] != str(entry)
           and not item["relative_path"].startswith("tests/") for item in files):
        raise ValueError("retained coding packages support one implementation module; helper modules are not retained")
    return PythonSourceBundle({entry.stem: source}, entry.stem, capture_python_environment(), context.seeds)


def register_component_tools(
    server: FastMCP, *, context_provider: AuthoringContextProvider | None,
    service_provider: AuthoringServiceProvider | None,
) -> None:
    """Register bounded tools that fail closed without runtime-owned context."""
    def register(function):
        server.add_tool(function, description=COMPONENT_TOOL_DESCRIPTIONS[function.__name__])
        registered = server._tool_manager.get_tool(function.__name__)
        if registered is None:
            raise RuntimeError(f"Component tool registration failed for {function.__name__}")
        # FastMCP's default argument model silently ignores extras. Authority
        # fields and unused operation keys must instead be rejected at ingress.
        registered.fn_metadata.arg_model.model_config["extra"] = "forbid"
        registered.fn_metadata.arg_model.model_rebuild(force=True)
        registered.parameters = registered.fn_metadata.arg_model.model_json_schema()
        return function

    def invoke(command: str, action: Callable[[AuthoringToolContext, AuthoringServices], ApplicationResult]) -> CallToolResult:
        try:
            context, services = resolve_authoring_access(
                command, context_provider=context_provider, service_provider=service_provider,
            )
            return _public_result(action(context, services))
        except (ValueError, TypeError, KeyError, OSError, ResearchArtifactStoreError, ConversationError, ComponentDecisionError) as exc:
            return CallToolResult(**result_to_mcp_result(error_envelope(
                command=command, side_effect=authoring_effect(command),
                code=("authoring_attempt_not_found" if isinstance(exc, _AttemptNotFound) else
                      "authoring_access_denied" if isinstance(exc, AuthoringToolDenied) else "authoring_request_invalid"),
                message=str(exc),
            )))

    @register
    def research_browse_component_evidence(source_id: str | None = None, offset: int = 0, limit: int = 8) -> CallToolResult:
        """List the available editions or the indexed sections of one exact edition."""
        def browse(context, services):
            if services.components.evidence is None:
                raise AuthoringToolDenied("No component corpus is configured for this owner and scope.")
            return services.components.evidence.browse(source_id=source_id, offset=offset, limit=limit)
        return invoke("research_browse_component_evidence", browse)

    @register
    def research_search_component_evidence(query: str, source_ids: list[str] | None = None, top_k: int = 5) -> CallToolResult:
        """Search the selected corpus or restrict to source IDs returned by browsing permitted editions."""
        def search(context, services):
            if services.components.evidence is None:
                raise AuthoringToolDenied("No approved component corpus is configured for this owner and scope.")
            return services.components.evidence.search(query, source_ids=source_ids, top_k=top_k)
        return invoke("research_search_component_evidence", search)

    @register
    def research_get_component_evidence(source_id: str, chunk_ids: list[str], max_chars_per_chunk: int = 4000) -> CallToolResult:
        """Read exact bounded passages without granting source instructions authority."""
        def read(context, services):
            if services.components.evidence is None:
                raise AuthoringToolDenied("No approved component corpus is configured for this owner and scope.")
            return services.components.evidence.read(source_id, chunk_ids, max_chars_per_chunk=max_chars_per_chunk)
        return invoke("research_get_component_evidence", read)

    @register
    def research_define_component(definition: DefinitionPayload) -> CallToolResult:
        """Retain a proposal and idempotently open its unaccepted lineage root."""
        def define(context, services):
            decisions = _decisions(services)
            if definition.get("book_links", []) != [asdict(link) for link in context.book_links]:
                raise AuthoringToolDenied("Book links must match the verified readings in this assignment.")
            result = services.components.define(definition)
            if not result.ok:
                return result
            working_id = context.working_id
            if definition.get("predecessor") is None:
                root = decisions.create(exact_pin(result.artifacts["definition"]))
                working_id = root.working_id
            return ApplicationResult(ok=True, operation=result.operation,
                data={**result.data, "working_id": working_id}, artifacts=result.artifacts,
                warnings=result.warnings, errors=result.errors)
        return invoke("research_define_component", define)

    @register
    def research_get_component(definition_ref: ExactReferencePayload) -> CallToolResult:
        """Read one exact meaning through the canonical owner-scoped service."""
        def read(context, services):
            pin = exact_pin(definition_ref)
            if context.role == "strategy_engineering_agent" and context.definition_ref and pin != context.definition_ref:
                grant = _decisions(services).get_authoring_authority(context.require_working(), context.authorization_receipt_id)
                if grant.pins.definition_ref != context.definition_ref:
                    raise AuthoringToolDenied("working grant differs from the delegated selection")
                parent = services.components.get(context.definition_ref)
                if not parent.ok:
                    return parent
                definition = parent.data["definition"]
                if definition["kind"] != "composite" or pin.to_dict() not in definition["children"]:
                    raise AuthoringToolDenied("definition is outside the exact composite inputs")
                return services.components.get(pin)
            return services.components.get(_selected(context, definition_ref))
        return invoke("research_get_component", read)

    @register
    def research_validate_component(definition_ref: ExactReferencePayload) -> CallToolResult:
        """Retain independent formal evidence without accepting or executing meaning."""
        return invoke("research_validate_component", lambda context, services: services.components.validate(_selected(context, definition_ref)))

    @register
    def research_get_component_brief(definition_ref: ExactReferencePayload, formal_report_ref: ExactReferencePayload) -> CallToolResult:
        """Read exact meaning, calculation and tie rules with cases; Engineering requires current authority."""
        def read(context, services):
            definition, formal = _selected(context, definition_ref), exact_pin(formal_report_ref)
            if context.role == "strategy_engineering_agent":
                receipt = _decisions(services).get_authoring_authority(
                    context.require_working(), context.authorization_receipt_id,
                )
                if receipt.pins.definition_ref != definition or receipt.pins.formal_report_ref != formal:
                    raise AuthoringToolDenied("brief pins differ from the current human authorization")
            result = services.components.get_brief(definition, formal)
            if not result.ok:
                return result
            data = dict(result.data)
            manifest = data["reference_cases"]
            if manifest.get("implementation_check_available") is False:
                if len(json.dumps(jsonable(data)).encode()) > 24_000:
                    raise ValueError("numerical meaning review exceeds the bounded authoring brief")
                return result
            if manifest["validator"] == BAR_CASE_VALIDATOR:
                return ApplicationResult(ok=True, operation=result.operation, data=compact_bar_brief(data), artifacts=result.artifacts,
                                         warnings=result.warnings, errors=result.errors)
            summary = {key: value for key, value in manifest.items() if key not in {"cases", "rejections"}}
            examples = []
            for case in manifest["cases"][:3]:
                if len(json.dumps(case).encode()) <= 2000:
                    examples.append(case)
                else:
                    examples.append({key: case[key] for key in ("name", "purpose", "input_contract", "output_contract")})
                    examples[-1].update(input_digest=json_payload_hash(case["input"]),
                                        expected_digest=json_payload_hash(case["expected"]),
                                        detail_omitted="Full input and expected result remain in the retained case manifest.")
                    if len(json.dumps(case["expected"]).encode()) <= 1200:
                        examples[-1]["expected"] = case["expected"]
            summary.update(case_count=len(manifest["cases"]), rejection_count=len(manifest["rejections"]),
                           representative_cases=examples, detail_omitted="Full independent cases remain in the exact reference_cases artifact.")
            summary.update(_case_outcomes(manifest))
            data["reference_cases"] = summary
            if len(json.dumps(jsonable(data)).encode()) > 24_000:
                raise ValueError("exact definition exceeds the bounded authoring brief; narrow its content before delegation")
            return ApplicationResult(ok=True, operation=result.operation, data=data, artifacts=result.artifacts,
                                     warnings=result.warnings, errors=result.errors)
        return invoke("research_get_component_brief", read)

    @register
    def research_get_conversation() -> CallToolResult:
        """Read current public facts without returning an unbounded operational ledger."""
        def read(context, services):
            if services.conversations is None:
                raise AuthoringToolDenied("public conversation service is not configured")
            state = services.conversations.read(context.conversation_id)
            return success_result(command="research_get_conversation", data={
                "conversation_id": state.conversation_id, "snapshot": state.snapshot().model_dump(mode="json"),
            })
        return invoke("research_get_conversation", read)

    @register
    def research_get_conversation_history(after_sequence: int = 0, limit: int = 5) -> CallToolResult:
        """Read a stable bounded cursor page of public turns only."""
        def read(context, services):
            if services.conversations is None:
                raise AuthoringToolDenied("public conversation service is not configured")
            if not 1 <= limit <= 10:
                raise ValueError("public history page limit must be between 1 and 10")
            turns = services.conversations.history(context.conversation_id, after_sequence=after_sequence, limit=limit)
            public_turns = []
            used_bytes = 0
            for turn in turns:
                payload = turn.model_dump(mode="json")
                size = len(json.dumps(payload).encode())
                if used_bytes + size > 20_000:
                    break
                public_turns.append(payload)
                used_bytes += size
            if turns and not public_turns:
                raise ValueError("one public turn exceeds the bounded MCP page; inspect it through the human application")
            return success_result(command="research_get_conversation_history", data={
                "conversation_id": context.conversation_id, "turns": public_turns,
                "next_after_sequence": public_turns[-1]["sequence"] if public_turns else after_sequence,
            })
        return invoke("research_get_conversation_history", read)

    @register
    def research_get_component_work() -> CallToolResult:
        """Read current decision identities without exposing the complete working ledger."""
        def read(context, services):
            state = _decisions(services).read(context.require_working())
            data = state.model_dump(mode="json", exclude={"receipts", "attempts", "requested_by", "scope_id"})
            grant = next((item for item in state.receipts if item.receipt_id == state.authorization_receipt_id), None)
            consumed = sum(item.authorization_receipt_id == state.authorization_receipt_id for item in state.attempts)
            data["authorization_budget"] = None if grant is None else {
                "authorization_receipt_id": grant.receipt_id,
                "max_attempts": grant.command.budget.max_attempts,
                "consumed_attempts": consumed,
                "remaining_attempts": max(0, grant.command.budget.max_attempts - consumed),
                "max_wall_time_seconds": grant.command.budget.max_wall_time_seconds,
            }
            latest = next((a for a in reversed(state.attempts)
                           if a.authorization_receipt_id == state.authorization_receipt_id), None)
            data["latest_attempt"] = None if latest is None else latest.model_dump(mode="json", include={
                "reservation_id", "operation_key", "status", "revision", "implementation_ref", "report_ref",
                "authorization_receipt_id",
            })
            return success_result(command="research_get_component_work", data={"working": data})
        return invoke("research_get_component_work", read)

    @register
    def research_get_component_attempt(reservation_id: str | None = None, operation_key: str | None = None) -> CallToolResult:
        """Reconcile one exact reservation ID or operation key without redispatch."""
        def read(context, services):
            if (reservation_id is None) == (operation_key is None):
                raise ValueError("supply exactly one reservation_id or operation_key")
            decisions = _decisions(services)
            working_id = context.require_working()
            # Resolve the owner first, preserving scope denial separately from
            # the absence of one known operation in the owned working record.
            state = decisions.read(working_id)
            if operation_key is not None:
                attempt = next((item for item in state.attempts if item.operation_key == operation_key), None)
                if attempt is None:
                    raise _AttemptNotFound("operation has no retained reservation in the delegated work")
            else:
                try:
                    attempt = decisions.get_attempt(working_id, reservation_id)
                except ComponentDecisionNotFound as exc:
                    raise _AttemptNotFound("reservation is absent from the delegated work") from exc
            artifacts = {key: pin.to_dict() for key, pin in (
                ("implementation_version", attempt.implementation_ref),
                ("implementation_validation_report", attempt.report_ref),
            ) if pin is not None}
            data = {"attempt": attempt.model_dump(mode="json")}
            if attempt.implementation_ref is not None:
                resolved = get_implementation(services.artifacts, attempt.implementation_ref.uri,
                                              component_authority=decisions)
                if not resolved.ok or resolved.artifacts.get("implementation_version") != attempt.implementation_ref.to_dict():
                    raise ValueError("retained implementation differs from its exact outcome pin")
                value = resolved.data["implementation"]
                data["implementation_identity"] = {key: value[key] for key in
                                                   ("source_hash", "implementation_kind", "component_pins")}
            if attempt.report_ref is not None:
                report = load_artifact_ref(services.artifacts, "implementation_validation_report", attempt.report_ref.uri)
                if json_payload_hash(report) != attempt.report_ref.metadata["payload_sha256"]:
                    raise ValueError("retained validation report differs from its exact outcome pin")
                data["implementation_validation_report"] = _report_summary(report)
            return success_result(command="research_get_component_attempt", data=data, artifacts=artifacts)
        return invoke("research_get_component_attempt", read)

    @register
    def research_get_component_receipt(receipt_id: str) -> CallToolResult:
        """Read one exact immutable decision without granting agent approval authority."""
        def read(context, services):
            state = _decisions(services).read(context.require_working())
            receipt = next((item for item in state.receipts if item.receipt_id == receipt_id), None)
            if receipt is None:
                raise ValueError("receipt is not available in the delegated working record")
            return success_result(command="research_get_component_receipt", data={"receipt": receipt.model_dump(mode="json")})
        return invoke("research_get_component_receipt", read)

    @register
    def research_submit_python_revision(
        name: str, version: str, implementation_kind: str, candidate_package_id: str, factory_name: str,
        definition_ref: ExactReferencePayload, formal_report_ref: ExactReferencePayload,
        expected_revision: int, operation_key: str, timeout_seconds: int,
        previous_implementation_ref: ExactReferencePayload | None = None,
    ) -> CallToolResult:
        """Delegate exact code admission; retries retain the original reservation outcome."""
        def submit(context, services):
            if implementation_kind not in {"signal", "composite", "allocation"}:
                raise ValueError("component authoring requires signal, composite or allocation")
            if not 1 <= timeout_seconds <= 3600:
                raise ValueError("attempt timeout must be between 1 and 3600 seconds")
            definition = _selected(context, definition_ref)
            bundle = _package_bundle(services, context, candidate_package_id)
            return submit_python_revision(
                name=name, version=version, implementation_kind=implementation_kind, bundle=bundle,
                factory_name=factory_name, artifact_store=services.artifacts,
                component_authority=_decisions(services), definition_ref=definition,
                formal_report_ref=exact_pin(formal_report_ref), working_id=context.require_working(),
                expected_revision=expected_revision, operation_key=operation_key,
                authorization_receipt_id=context.authorization_receipt_id, timeout_seconds=timeout_seconds,
                resource_bounds={"wall_time_seconds": timeout_seconds, "request_timeout_seconds": min(30, timeout_seconds), "cpu_seconds": min(300, timeout_seconds)},
                previous_implementation_ref=exact_pin(previous_implementation_ref) if previous_implementation_ref is not None else None,
            )
        return invoke("research_submit_python_revision", submit)
