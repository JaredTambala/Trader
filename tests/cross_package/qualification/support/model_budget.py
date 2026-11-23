"""Bound physical requests and spending for an explicitly declared model campaign.

The native provider owns request/response semantics. This qualification transport
only records public accounting around actual HTTP dispatch. Its append-only log
survives a process failure, so changing a run label cannot reset the campaign cap.
"""

from __future__ import annotations

from contextlib import nullcontext
from decimal import Decimal
from hashlib import sha256
import fcntl
import json
import os
from pathlib import Path
from time import perf_counter, time
from typing import Literal
from uuid import uuid4

import anyio
import httpx
from tests.cross_package.qualification.support.campaign_control import validate_campaign_dispatch
from trader_agents.model_runtime.request_budget import context_breakdown, wire_input_bound
from trader_agents.model_runtime.profiles import (
    HY4_FLASH_EVALUATION_MODEL_PROFILE_ID, OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID,
    OPENROUTER_GPT55_MODEL_PROFILE_ID, OPENAI_MINI_MODEL_PROFILE_ID, OPENAI_TERRA_PROFILE_ID, NEMOTRON_ULTRA_MODEL_PROFILE_ID, ModelProfile,
)


CampaignStage = Literal["capability", "methods", "full_authoring"]
_QUALIFICATION_PRICING = {
    NEMOTRON_ULTRA_MODEL_PROFILE_ID: ("0", "0", (48, "0")),
    OPENAI_TERRA_PROFILE_ID: ("0.000002", "0.000012", (48, "3.00")),
    OPENAI_MINI_MODEL_PROFILE_ID: ("0.00000075", "0.0000045", (48, "1.50")),
    HY4_FLASH_EVALUATION_MODEL_PROFILE_ID: ("0.000000070", "0.000000281", {
        "capability": (200, "0.10"), "methods": (180, "0.50"), "full_authoring": (120, "2.00"),
    }),
    OPENROUTER_GPT54_MINI_MODEL_PROFILE_ID: ("0.00000075", "0.0000045", (200, "5.00")),
    OPENROUTER_GPT55_MODEL_PROFILE_ID: ("0.000005", "0.00003", (200, "4.95")),
}


def qualification_budget(profile: ModelProfile, stage: CampaignStage, *, remove_call_quota: bool = False) -> dict:
    """Bind only explicitly qualified pricing and ceilings to a model profile."""
    try:
        input_rate, output_rate, ceilings = _QUALIFICATION_PRICING[profile.profile_id]
    except KeyError:
        raise ValueError("the selected profile has no approved qualification budget") from None
    shared_journal = isinstance(ceilings, tuple)
    calls, usd = ceilings if shared_journal else ceilings[stage]
    if remove_call_quota:
        if profile.profile_id != NEMOTRON_ULTRA_MODEL_PROFILE_ID or stage != "full_authoring":
            raise ValueError("the unmetered-call allowance is limited to the free Nemotron authoring attempt")
        calls = None
    limits = {"max_calls": calls, "max_cost_usd": str(Decimal(usd)),
              "input_rate": str(Decimal(input_rate)), "output_rate": str(Decimal(output_rate)),
              "context_tokens": profile.context_window_tokens, "output_tokens": profile.max_output_tokens}
    # Original HY4 journal headers predate profile binding and keep their exact shape.
    if shared_journal:
        limits.update(profile_id=profile.profile_id, profile_digest=profile.profile_digest)
    if profile.provider == "openai":
        limits["endpoint"] = profile.base_url + "/chat/completions"
    return limits


def qualification_transport(profile: ModelProfile, stage: CampaignStage, journal: Path, *,
                            inference: bool = True, transport: httpx.AsyncBaseTransport | None = None,
                            request_directory: Path | None = None, remove_call_quota: bool = False):
    """Open the shared qualification meter with the profile's approved budget."""
    limits = qualification_budget(profile, stage, remove_call_quota=remove_call_quota)
    return BoundedModelTransport(journal=journal, inference=inference, transport=transport, require_campaign=True,
        request_directory=request_directory,
        **{key: Decimal(value) if key in {"max_cost_usd", "input_rate", "output_rate"} else value
           for key, value in limits.items()})


def validate_journal_budget(journal: Path, limits: dict, *, require_existing: bool = False) -> None:
    """Verify retained limits before any stage changes state or attempts inference."""
    if not journal.is_file():
        if require_existing:
            raise ValueError("qualification requires its original journal")
        return
    with journal.open(encoding="utf-8") as input_stream:
        fcntl.flock(input_stream, fcntl.LOCK_SH)
        rows = [json.loads(line) for line in input_stream if line.strip()]
        _validate_limits(rows, limits, admission=True)


def _choice_shape(request: httpx.Request, payload: dict) -> dict:
    """Describe missing offered fields without retaining generated values or text."""
    offered = {item["function"]["name"]: item["function"]["parameters"]
        for item in json.loads(request.content).get("tools", []) if item.get("type") == "function"}
    choices = payload.get("choices", [])
    if not choices:
        return {}
    choice = choices[0]
    reason = choice.get("finish_reason")
    result = {"finish_reason": reason if reason in {"stop", "tool_calls", "length", "content_filter"} else "other"}
    calls = choice.get("message", {}).get("tool_calls", [])
    result["native_tool_count"] = len(calls)
    result["native_tools"] = []
    for call in calls[:8]:
        function = call.get("function", {})
        name = function.get("name")
        schema = offered.get(name)
        if schema is None:
            result["offered_tool_names"] = sorted(offered)
            result["native_tools"].append({"name": "unoffered_tool"})
            continue
        record = {"name": name, "missing_required_fields": [], "invalid_object_fields": []}
        try:
            arguments = json.loads(function.get("arguments", ""))
        except (ValueError, TypeError):
            record["arguments_are_json"] = False
        else:
            record["arguments_are_json"] = True

            def inspect(shape, value, prefix="", depth=0):
                if depth > 6 or len(record["missing_required_fields"]) >= 32:
                    return
                properties = shape.get("properties", {})
                if shape.get("type") != "object":
                    return
                if not isinstance(value, dict):
                    record["invalid_object_fields"].append(prefix or "arguments")
                    return
                for field in shape.get("required", []):
                    if field in properties and field not in value:
                        record["missing_required_fields"].append(prefix + field)
                for field, child in properties.items():
                    if field in value:
                        inspect(child, value[field], prefix + field + ".", depth + 1)

            inspect(schema, arguments)
        result["native_tools"].append(record)
    return result


def _context_shape(request: httpx.Request) -> dict:
    """Retain context adequacy metadata without copying instructions, source or reasoning."""
    payload = json.loads(request.content)
    messages = [message for message in payload.get("messages", []) if isinstance(message, dict)]
    result = {**context_breakdown(payload), "request_bytes": len(request.content), "role": "unknown", "repository_excerpts": [],
              "native_tool_results": sum(message.get("role") == "tool" for message in messages)}
    for message in messages:
        if message.get("role") != "user" or not isinstance(message.get("content"), str):
            continue
        try:
            public = json.loads(message["content"])
        except ValueError:
            continue
        if not isinstance(public, dict):
            continue
        result["role"] = "engineering" if "build_contract" in public else "supervisor" if "specialist_returns" in public else "unknown"
        for observation in public.get("observations", []):
            summary = observation.get("summary", {})
            content = summary.get("content")
            if observation.get("tool_name") == "coding_read_repository_file" and isinstance(content, str):
                result["repository_excerpts"].append({"bytes": len(content.encode()), "sha256": sha256(content.encode()).hexdigest()})
    return result


def _call_limit_history(rows: list[dict]) -> list[int | None]:
    if not rows or rows[0].get("kind") != "limits":
        raise ValueError("the campaign must have original model limits")
    history = [rows[0]["max_calls"]]
    for row in rows[1:]:
        if row.get("kind") != "call_limit_amendment":
            continue
        if (set(row) != {"kind", "previous_max_calls", "max_calls", "approval_reference"}
            or row["previous_max_calls"] != history[-1]
            or history[-1] is None or type(row["max_calls"]) is not int or row["max_calls"] <= history[-1]
            or not _valid_approval_reference(row["approval_reference"])):
            raise ValueError("the campaign call-limit amendment is invalid")
        history.append(row["max_calls"])
    return history


def _valid_approval_reference(reference: object) -> bool:
    return (
        isinstance(reference, str) and 0 < len(reference) <= 500 and bool(reference.strip())
        and "\n" not in reference and "\r" not in reference
    )


def _validate_limits(rows: list[dict], limits: dict, *, admission: bool) -> None:
    history = _call_limit_history(rows)
    allowed_calls = (history[-1],) if admission else history
    if (limits["max_calls"] not in allowed_calls
            or rows[0] != {"kind": "limits", **limits, "max_calls": history[0]}):
        raise ValueError("the campaign's original model limits cannot be changed without an approved amendment")


def amend_model_campaign_call_limit(journal: Path, *, previous_max_calls: int, max_calls: int,
                                    approval_reference: str) -> None:
    """Append an operator-approved increase to an existing physical call ceiling."""
    if (type(previous_max_calls) is not int or type(max_calls) is not int or not 0 < previous_max_calls < max_calls
        or not _valid_approval_reference(approval_reference)):
        raise ValueError("an approved amendment requires an increased call limit and an approval reference")
    with journal.open("r+", encoding="utf-8") as output:
        fcntl.flock(output, fcntl.LOCK_EX)
        rows = [json.loads(line) for line in output if line.strip()]
        if rows and rows[0].get("profile_id") is not None:
            raise ValueError("the exact profile-bound qualification does not admit call-limit amendments")
        if _call_limit_history(rows)[-1] != previous_max_calls:
            raise ValueError("the amendment's previous call limit does not match the active campaign")
        output.seek(0, 2)
        output.write(json.dumps({"kind": "call_limit_amendment", "previous_max_calls": previous_max_calls,
                                "max_calls": max_calls, "approval_reference": approval_reference}, sort_keys=True) + "\n")
        output.flush()
        os.fsync(output.fileno())


class BoundedModelTransport(httpx.AsyncBaseTransport):
    """Meter a campaign, optionally retaining explicitly requested input-only evidence."""

    def __init__(self, *, journal: Path, max_calls: int | None, max_cost_usd: Decimal,
                 input_rate: Decimal, output_rate: Decimal, context_tokens: int, output_tokens: int,
                 transport: httpx.AsyncBaseTransport | None = None, inference: bool = True,
                 profile_id: str | None = None, profile_digest: str | None = None,
                 require_campaign: bool = False, endpoint: str | None = None,
                 request_directory: Path | None = None) -> None:
        """Bind fixed ceilings shared by every process reopening this campaign."""
        self.journal = journal
        self.request_directory = request_directory
        self.limits = {"max_calls": max_calls, "max_cost_usd": str(max_cost_usd),
            "input_rate": str(input_rate), "output_rate": str(output_rate),
            "context_tokens": context_tokens, "output_tokens": output_tokens}
        if profile_id is not None:
            self.limits.update(profile_id=profile_id, profile_digest=profile_digest)
        if endpoint is not None:
            if endpoint != "https://api.openai.com/v1/chat/completions":
                raise ValueError("unsupported direct qualification endpoint")
            self.limits["endpoint"] = endpoint
        self.endpoint = endpoint or "https://openrouter.ai/api/v1/chat/completions"
        if min(context_tokens, output_tokens) <= 0 or (max_calls is not None and max_calls <= 0):
            raise ValueError("campaign call and token limits must be positive")
        if max_calls is None and not (require_campaign and profile_id == NEMOTRON_ULTRA_MODEL_PROFILE_ID
                                      and max_cost_usd == input_rate == output_rate == 0):
            raise ValueError("removing the call quota requires a declared free Nemotron campaign")
        prices = (max_cost_usd, input_rate, output_rate)
        if any(not value.is_finite() or value < 0 for value in prices):
            raise ValueError("campaign spending limit and prices must be finite and nonnegative")
        self.reserve = input_rate * context_tokens + output_rate * output_tokens
        self.transport = transport or httpx.AsyncHTTPTransport(retries=0)
        self.inference = inference
        # The primitive meter can be tested alone; every qualification entrypoint
        # enables the campaign policy. A declared journal enforces it regardless.
        self.require_campaign = require_campaign
        journal.parent.mkdir(parents=True, exist_ok=True)

    def _append(self, row: dict, *, admission: bool = False) -> float | None:
        remaining_seconds = None
        with self.journal.open("a+", encoding="utf-8") as output:
            fcntl.flock(output, fcntl.LOCK_EX)
            output.seek(0)
            rows = [json.loads(line) for line in output if line.strip()]
            if not rows:
                output.write(json.dumps({"kind": "limits", **self.limits}) + "\n")
            else:
                # A caller from before an amendment may settle its in-flight
                # request, but new dispatch requires the active call ceiling.
                _validate_limits(rows, self.limits, admission=admission)
            if admission:
                if self.require_campaign or any(item["kind"] == "campaign_plan" for item in rows):
                    row["attempt"], remaining_seconds = validate_campaign_dispatch(rows, input_bound=row["input_bound"],
                        output_bound=row["output_bound"], reserved_usd=Decimal(row["reserved_usd"]), now=time())
                started = [item for item in rows if item["kind"] == "dispatch"]
                completed = {item["request_id"]: item for item in rows if item["kind"] == "response"}
                charged = sum((Decimal(completed[item["request_id"]]["charged_usd"])
                    if item["request_id"] in completed else Decimal(item["reserved_usd"]) for item in started), Decimal(0))
                call_limit = self.limits["max_calls"]
                if (call_limit is not None and len(started) >= call_limit) or charged + Decimal(row["reserved_usd"]) > Decimal(self.limits["max_cost_usd"]):
                    raise RuntimeError("The declared model campaign call or spending ceiling is exhausted.")
            output.seek(0, 2)
            output.write(json.dumps(row, sort_keys=True) + "\n")
            output.flush()
            os.fsync(output.fileno())
        return remaining_seconds

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """Reserve before physical dispatch; record only bounded usage and timing."""
        if not self.inference:
            raise RuntimeError("Terminal reopening must not attempt model inference.")
        if request.method != "POST" or str(request.url) != self.endpoint:
            raise RuntimeError("The model campaign permits only its declared inference endpoint.")
        request_id = uuid4().hex
        # Wire bytes overestimate ordinary text tokens. Keep framing headroom
        # rather than assuming the profile window constrains a provider prompt.
        input_bound = wire_input_bound(request.content)
        body = json.loads(request.content)
        output_limit = body.get("max_completion_tokens", body.get("max_tokens"))
        if type(output_limit) is not int or not 0 < output_limit <= self.limits["output_tokens"]:
            raise ValueError("The campaign request must enforce its admitted output token ceiling.")
        reserved = Decimal(self.limits["input_rate"]) * input_bound + Decimal(self.limits["output_rate"]) * output_limit
        remaining_seconds = self._append({"kind": "dispatch", "request_id": request_id,
                      "reserved_usd": str(reserved), "input_bound": input_bound, "output_bound": output_limit,
                      "context_shape": _context_shape(request)}, admission=True)
        started = perf_counter()
        try:
            if self.request_directory is not None:
                # Only the provider input body: never headers, credentials or responses.
                self.request_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
                snapshot = self.request_directory / (request_id + ".json")
                descriptor = os.open(snapshot, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(descriptor, "wb") as output:
                    output.write(request.content)
                self._append({"kind": "request_snapshot", "request_id": request_id,
                              "sha256": sha256(request.content).hexdigest(), "file": snapshot.name})
            with anyio.fail_after(remaining_seconds) if remaining_seconds is not None else nullcontext():
                response = await self.transport.handle_async_request(request)
                await response.aread()
        except Exception:
            self._append({"kind": "failure", "request_id": request_id,
                          "duration_ms": round((perf_counter() - started) * 1000)})
            raise
        row = {"kind": "response", "request_id": request_id, "status_code": response.status_code,
               "duration_ms": round((perf_counter() - started) * 1000), "charged_usd": str(reserved)}
        try:
            payload = response.json()
            if not response.is_success:
                error = payload.get("error", {})
                known_codes = {"insufficient_quota", "rate_limit_exceeded", "model_not_found",
                               "invalid_api_key", "invalid_request_error", "context_length_exceeded"}
                code = error.get("code") if isinstance(error, dict) else None
                row["provider_error_code"] = code if isinstance(code, str) and code in known_codes else "unclassified"
                retry_after = response.headers.get("retry-after", "")
                if retry_after.isdecimal() and 0 <= int(retry_after) <= 3600:
                    row["retry_after_seconds"] = int(retry_after)
            row.update(_choice_shape(request, payload))
            usage = payload.get("usage", {})
            input_tokens, output_tokens = usage.get("prompt_tokens"), usage.get("completion_tokens")
            if type(input_tokens) is int and type(output_tokens) is int and min(input_tokens, output_tokens) >= 0:
                estimated = input_tokens * Decimal(self.limits["input_rate"]) + output_tokens * Decimal(self.limits["output_rate"])
                reported = Decimal(str(usage["cost"])) if usage.get("cost") is not None else None
                if reported is not None and (not reported.is_finite() or reported < 0):
                    raise ValueError("invalid public cost")
                row.update(input_tokens=input_tokens, output_tokens=output_tokens,
                    reported_cost_usd=str(reported) if reported is not None else None,
                    charged_usd=str(max(estimated, reported or Decimal(0))))
                details = usage.get("completion_tokens_details") or {}
                reasoning = details.get("reasoning_tokens")
                if type(reasoning) is int and 0 <= reasoning <= output_tokens:
                    row["reasoning_tokens"] = reasoning
        except (ValueError, TypeError, AttributeError, ArithmeticError):
            pass
        self._append(row)
        return response

    async def aclose(self) -> None:
        """Release the owned HTTP transport after the qualification stage."""
        await self.transport.aclose()
