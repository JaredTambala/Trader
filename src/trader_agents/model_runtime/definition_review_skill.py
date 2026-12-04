"""Expose the Supervisor's single reviewed definition guide through Deep Agents."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from hashlib import sha256
from importlib.resources import files
from time import perf_counter
from typing import Any

from deepagents.backends.protocol import BackendProtocol, FileDownloadResponse, LsResult
from deepagents.middleware.skills import SkillsMiddleware
from langchain_core.messages import ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.runtime import Runtime

from trader_agents.contracts.authoring import AuthoringInvocation, DefinitionReviewPin
from trader_agents.mcp.policy import BudgetLedger, PolicyViolation
from trader_mcp.protocol.contracts import SideEffect
from trader_research.governance import PublicIntent

from .native_state import PendingCommand


DEFINITION_REVIEW_TOOL = "load_definition_review_skill"
_SOURCE = "/skills/"
_NAME = "definition-review"
_DIRECTORY = f"{_SOURCE}{_NAME}"
_FILE = f"{_DIRECTORY}/SKILL.md"
_MAX_FILE_BYTES = 4096
_MAX_DESCRIPTION_CHARS = 180
_REVIEWED = DefinitionReviewPin(version="1.0.0", sha256="1c0d4e956f1ca57ab4bfdae029ef2e3ee92e861d45af39ff5e7882e61d40cec6")


def _package_bytes() -> bytes:
    try:
        with files("trader_agents").joinpath(_FILE.removeprefix("/")).open("rb") as source:
            data = source.read(_MAX_FILE_BYTES + 1)
    except OSError:
        raise PolicyViolation("definition_review_unavailable", "The packaged definition-review guide is unavailable.") from None
    if len(data) > _MAX_FILE_BYTES or sha256(data).hexdigest() != _REVIEWED.sha256:
        raise PolicyViolation("definition_review_changed", "The packaged definition-review guide does not match its reviewed digest.")
    return data


class _DefinitionReviewBackend(BackendProtocol):
    """Serve one immutable virtual file to SDK discovery without filesystem access."""

    def ls(self, path: str) -> LsResult:
        if path == _SOURCE:
            return LsResult(entries=[{"path": _DIRECTORY, "is_dir": True}])
        return LsResult(error="Only the packaged definition-review skill source is accessible.")

    def download_files(self, paths: list[str]) -> list[FileDownloadResponse]:
        return [FileDownloadResponse(path, content=_package_bytes()) if path == _FILE
                else FileDownloadResponse(path, error="file_not_found") for path in paths]


class DefinitionReviewSkill:
    """Discover one reviewed skill and rehydrate its guide from a durable identity.

    The SDK parses the package frontmatter. Trader exposes the resulting index
    through its prepared, budgeted prompt and admits a no-argument read tool
    while component meaning is open. Only the selected version and hash persist.
    """

    def __init__(self) -> None:
        self._backend = _DefinitionReviewBackend()
        self._sdk = SkillsMiddleware(backend=self._backend, sources=[_SOURCE], system_prompt=None)
        self.tool = StructuredTool.from_function(coroutine=self._read_identity, name=DEFINITION_REVIEW_TOOL)

    def enabled(self, invocation: AuthoringInvocation) -> bool:
        """Offer definition guidance on open proposal, clarification and revision turns."""
        return (invocation.meaning_receipt_id is None
                and invocation.intent in (PublicIntent.PROPOSE, PublicIntent.ANSWER, PublicIntent.REVISE))

    def prompt(self, invocation: AuthoringInvocation, pin: DefinitionReviewPin | None) -> str:
        """Render the one-entry index until the tool is selected, then the reviewed guide."""
        if pin is not None:
            return self.review_prompt(invocation, pin)
        if not self.enabled(invocation):
            return ""
        loaded = self._sdk.before_agent({"messages": []}, Runtime(), {})
        metadata = loaded["skills_metadata"] if loaded else []
        if len(metadata) != 1:
            raise PolicyViolation("definition_review_unavailable", "The definition-review skill could not be indexed.")
        entry = metadata[0]
        if (entry["name"] != _NAME or entry["path"] != _FILE or entry["allowed_tools"]
                or entry["metadata"].get("version") != _REVIEWED.version
                or len(entry["description"]) > _MAX_DESCRIPTION_CHARS):
            raise PolicyViolation("definition_review_changed", "The definition-review skill index differs from its reviewed format.")
        return (f"Available reviewed skill: {_NAME} v{_REVIEWED.version}. {entry['description']} "
                f"Call {DEFINITION_REVIEW_TOOL} when reviewing a proposed definition.")

    def review_prompt(self, invocation: AuthoringInvocation, pin: DefinitionReviewPin | None) -> str:
        """Return transient guide text for an exact prior selection, including final-only review."""
        if pin is None:
            return ""
        self._validate_pin(invocation, pin)
        data = self._backend.download_files([_FILE])[0].content
        if data is None:
            raise PolicyViolation("definition_review_unavailable", "The reviewed definition guide could not be read.")
        _, _, guide = data.decode("utf-8").split("---\n", maxsplit=2)
        return f"Reviewed skill {_NAME} v{pin.version} (sha256 {pin.sha256})\n\n{guide.strip()}"

    def validate(self, invocation: AuthoringInvocation, pin: DefinitionReviewPin | None) -> None:
        """Verify a retained selection against both current authority and the installed bytes."""
        if pin is not None:
            self._validate_pin(invocation, pin)
            _package_bytes()

    def seal(self, call_id: str, arguments: Mapping[str, Any], invocation: AuthoringInvocation,
             pin: DefinitionReviewPin | None) -> PendingCommand:
        """Seal the exact guide identity behind an empty model-supplied tool input."""
        if arguments or pin is not None or not self.enabled(invocation):
            raise PolicyViolation("definition_review_forbidden", "This turn cannot load the definition-review guide.")
        return PendingCommand.seal(DEFINITION_REVIEW_TOOL, call_id, _REVIEWED.model_dump(mode="json"), recovery="replay")

    async def load(self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], Awaitable[Any]],
                   command: PendingCommand, invocation: AuthoringInvocation, ledger: BudgetLedger) -> DefinitionReviewPin:
        """Load the exact reviewed file under the tool grant and return its safe checkpoint projection."""
        pin = DefinitionReviewPin.model_validate(command.arguments)
        self._validate_pin(invocation, pin)
        ledger.ensure_tool_call_available(side_effect=SideEffect.READ_ONLY)
        started = perf_counter()
        message = await handler(request.override(tool_call={**request.tool_call, "args": {}}))
        ledger.record_tool_call(side_effect=SideEffect.READ_ONLY, duration_ms=round((perf_counter() - started) * 1000))
        if (not isinstance(message, ToolMessage) or not isinstance(message.content, str)
                or DefinitionReviewPin.model_validate_json(message.content) != pin):
            raise PolicyViolation("definition_review_unavailable", "The definition-review tool did not return the reviewed guide identity.")
        return pin

    async def _read_identity(self) -> str:
        """Load the reviewed guide for a proposed signal or allocation definition."""
        _package_bytes()
        return _REVIEWED.model_dump_json()

    def _validate_pin(self, invocation: AuthoringInvocation, pin: DefinitionReviewPin) -> None:
        if not self.enabled(invocation):
            raise PolicyViolation("definition_review_forbidden", "This turn cannot use a prior definition-review selection.")
        if pin != _REVIEWED:
            raise PolicyViolation("definition_review_changed", "The retained definition-review identity differs from the reviewed guide.")
