"""Predeclare qualification attempts and stop decisions in the existing HTTP journal.

This is operator-owned qualification evidence, not Trader product state. Physical
calls and settlements remain owned by model_budget; no second spend ledger exists.
"""

from __future__ import annotations

from collections import Counter
from decimal import Decimal
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
from time import time
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Text = Annotated[str, Field(min_length=1, max_length=1000, pattern=r"\S")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class CampaignPlan(BaseModel):
    """Freeze the claim, evidence and aggregate allowances before paid execution.

    Limits include earlier requests in the same physical journal. Named attempts
    cannot be replaced by new labels. Provider retries are disabled in the native
    client; implementation repairs require explicit remaining repair allowance.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)
    deliverable: Text
    inputs: dict[Text, Digest] = Field(min_length=1)
    oracle_sha256: Digest
    authorization: Text
    rationale: Text
    permitted_repairs: Text
    attempts: tuple[Text, ...] = Field(min_length=1, max_length=20)
    max_calls: int | None = Field(gt=0, strict=True)
    max_cost_usd: Decimal = Field(ge=0, allow_inf_nan=False)
    max_tokens: int | None = Field(gt=0, strict=True)
    max_seconds: int = Field(gt=0, strict=True)
    attempt_max_calls: int | None = Field(gt=0, strict=True)
    attempt_max_cost_usd: Decimal = Field(ge=0, allow_inf_nan=False)
    attempt_max_tokens: int | None = Field(gt=0, strict=True)
    attempt_max_seconds: int = Field(gt=0, strict=True)
    max_repairs: int = Field(ge=0, strict=True)
    repeated_failure_limit: int = Field(gt=0, strict=True)
    provider_retries: Literal[0] = 0

    @model_validator(mode="after")
    def unique_attempts(self):
        """Disallow labels which could reopen the same attempt as a new trial."""
        if len(set(self.attempts)) != len(self.attempts):
            raise ValueError("attempt names must be unique")
        quotas = (self.max_calls, self.max_tokens, self.attempt_max_calls, self.attempt_max_tokens)
        if None in quotas and not (all(quota is None for quota in quotas)
                and len(self.attempts) == 1 and self.max_repairs == 0
                and self.max_cost_usd == self.attempt_max_cost_usd == 0):
            raise ValueError("removing aggregate quotas requires one free attempt without candidate repairs")
        return self


class AttemptResult(BaseModel):
    """Record the operator's independent verdict, never the candidate's self-rating."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    attempt: Text
    verdict: Literal["pass", "fail", "inconclusive"]
    classification: Literal["numerical", "semantics", "infrastructure", "insufficient_evidence"] | None = None
    failure_signature: Text | None = None
    unresolved_claim: Text | None = None
    evidence: dict[Text, Digest] = Field(min_length=1)
    reviewer: Text
    repairs: int = Field(ge=0, strict=True)

    @model_validator(mode="after")
    def consistent_verdict(self):
        """Keep absent evidence distinct from a demonstrated incorrect result."""
        if self.verdict == "pass":
            if any((self.classification, self.failure_signature, self.unresolved_claim)):
                raise ValueError("a passed claim cannot retain an unresolved failure")
        elif not all((self.classification, self.failure_signature, self.unresolved_claim)):
            raise ValueError("failed or inconclusive attempts require classification, signature and open claim")
        elif (self.verdict == "fail") != (self.classification in {"numerical", "semantics"}):
            raise ValueError("infrastructure or insufficient evidence is inconclusive, not numerical failure")
        return self


def _rows(stream) -> list[dict]:
    stream.seek(0)
    return [json.loads(line) for line in stream if line.strip()]


def _append(stream, row: dict) -> None:
    stream.seek(0, 2)
    stream.write(json.dumps(row, sort_keys=True) + "\n")
    stream.flush()
    os.fsync(stream.fileno())


def _plan(rows: list[dict]) -> tuple[CampaignPlan, float]:
    declarations = [row for row in rows if row["kind"] == "campaign_plan"]
    if len(declarations) != 1:
        raise ValueError("paid qualification requires exactly one frozen campaign plan")
    return CampaignPlan.model_validate(declarations[0]["plan"]), declarations[0]["started_at"]


def _verify_files(files: dict[str, str]) -> None:
    for name, digest in files.items():
        path = Path(name)
        if not path.is_absolute() or not path.is_file() or sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("campaign input or review evidence differs from its frozen digest: " + name)


def declare_campaign(journal: Path, plan: CampaignPlan) -> None:
    """Append one immutable declaration without resetting existing calls or spending.

    The journal must already have its approved physical limits. The operator must
    supply a real authorization reference; this function does not grant authority.
    """
    _verify_files(plan.inputs)
    if plan.oracle_sha256 not in plan.inputs.values():
        raise ValueError("the protected oracle must be one of the frozen inputs")
    with journal.open("r+", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        rows = _rows(stream)
        if not rows or rows[0]["kind"] != "limits":
            raise ValueError("declare the approved physical limits first")
        if any(row["kind"] == "campaign_plan" for row in rows):
            raise ValueError("a new label cannot replace the campaign plan or its budget")
        limits = rows[0]
        physical_calls = limits["max_calls"]
        if ((physical_calls is not None and (plan.max_calls is None or plan.max_calls > physical_calls))
                or plan.max_cost_usd > Decimal(limits["max_cost_usd"])):
            raise ValueError("campaign controls cannot increase the approved physical limits")
        _append(stream, {"kind": "campaign_plan", "plan": plan.model_dump(mode="json"), "started_at": time()})


def campaign_usage(rows: list[dict]) -> dict:
    """Project all physical dispatches, including failures and unknown settlements."""
    limits = rows[0]
    dispatched = [row for row in rows if row["kind"] == "dispatch"]
    settled = {row["request_id"]: row for row in rows if row["kind"] == "response"}
    cost, tokens, unknown = Decimal(0), 0, 0
    for row in dispatched:
        response = settled.get(row["request_id"], {})
        cost += Decimal(response.get("charged_usd", row["reserved_usd"]))
        if "input_tokens" in response and "output_tokens" in response:
            tokens += response["input_tokens"] + response["output_tokens"]
        else:
            unknown += 1
            output_bound = row.get("output_bound", limits["output_tokens"])
            input_bound = row.get("input_bound")
            if input_bound is None:
                input_rate = Decimal(limits["input_rate"])
                if input_rate <= 0:
                    raise ValueError("a free request requires its retained input token bound")
                input_bound = int((Decimal(row["reserved_usd"]) - Decimal(limits["output_rate"]) * output_bound) / input_rate)
            tokens += input_bound + output_bound
    return {"calls": len(dispatched), "charged_usd": str(cost), "tokens_or_reserved": tokens,
            "unmeasured_usage_calls": unknown,
            "provider_duration_ms": sum(row.get("duration_ms", 0) for row in rows
                                        if row["kind"] in {"response", "failure"})}


def _check_stops(rows: list[dict], now: float) -> CampaignPlan:
    plan, started = _plan(rows)
    if now - started >= plan.max_seconds:
        raise RuntimeError("campaign time limit exhausted")
    results = [AttemptResult.model_validate(row["result"]) for row in rows if row["kind"] == "attempt_result"]
    failures = Counter(result.failure_signature for result in results if result.failure_signature)
    if failures and max(failures.values()) >= plan.repeated_failure_limit:
        raise RuntimeError("campaign repeated-failure stop reached")
    if any(result.classification == "infrastructure" for result in results):
        raise RuntimeError("campaign infrastructure failure requires review before further inference")
    if sum(result.repairs for result in results) > plan.max_repairs:
        raise RuntimeError("campaign repair allowance exceeded")
    return plan


def _active_attempt(rows: list[dict]) -> str | None:
    completed = {row["result"]["attempt"] for row in rows if row["kind"] == "attempt_result"}
    active = [row["attempt"] for row in rows if row["kind"] == "attempt_start" and row["attempt"] not in completed]
    if len(active) > 1:
        raise ValueError("campaign allows only one active attempt")
    return active[0] if active else None


def start_attempt(journal: Path, attempt: str) -> None:
    """Start a declared attempt once; process recreation uses the same active entry."""
    with journal.open("r+", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        rows = _rows(stream)
        plan = _check_stops(rows, time())
        _verify_files(plan.inputs)
        if attempt not in plan.attempts:
            raise ValueError("attempt was not predeclared")
        if _active_attempt(rows) or any(row.get("attempt") == attempt for row in rows if row["kind"] == "attempt_start"):
            raise ValueError("finish or recover the existing attempt; labels cannot reset it")
        _append(stream, {"kind": "attempt_start", "attempt": attempt, "started_at": time()})


def validate_campaign_dispatch(rows: list[dict], *, input_bound: int, output_bound: int,
                               reserved_usd: Decimal, now: float) -> tuple[str, float]:
    """Refuse dispatch under a missing, expired, changed or exhausted campaign."""
    plan = _check_stops(rows, now)
    _verify_files(plan.inputs)
    active = _active_attempt(rows)
    if active is None:
        raise RuntimeError("paid qualification requires an active predeclared attempt")
    if any(row.get("kind") == "attempt_dispatch_closed" and row.get("attempt") == active for row in rows):
        raise RuntimeError("the first outcome closed physical dispatch for this attempt")
    usage = campaign_usage(rows)
    arm_rows = [rows[0], *(row for row in rows if row.get("attempt") == active)]
    request_ids = {row["request_id"] for row in arm_rows if row["kind"] == "dispatch"}
    arm_rows.extend(row for row in rows if row["kind"] in {"response", "failure"} and row["request_id"] in request_ids)
    arm_usage = campaign_usage(arm_rows)
    arm_start = next(row["started_at"] for row in rows if row["kind"] == "attempt_start" and row["attempt"] == active)
    if now - arm_start >= plan.attempt_max_seconds:
        raise RuntimeError("campaign attempt time limit exhausted")
    if ((plan.attempt_max_calls is not None and arm_usage["calls"] + 1 > plan.attempt_max_calls)
            or (plan.attempt_max_tokens is not None and arm_usage["tokens_or_reserved"] + input_bound + output_bound > plan.attempt_max_tokens)
            or Decimal(arm_usage["charged_usd"]) + reserved_usd > plan.attempt_max_cost_usd):
        raise RuntimeError("campaign aggregate allowance for this attempt exhausted")
    responses = {row["request_id"]: row for row in rows if row["kind"] == "response"}
    for row in rows:
        if row["kind"] == "dispatch" and row.get("attempt") == active:
            response = responses.get(row["request_id"])
            if response is None or response["status_code"] >= 400:
                raise RuntimeError("an unsettled or failed physical request requires review; do not retry")
    if ((plan.max_calls is not None and usage["calls"] + 1 > plan.max_calls)
            or (plan.max_tokens is not None and usage["tokens_or_reserved"] + input_bound + output_bound > plan.max_tokens)
            or Decimal(usage["charged_usd"]) + reserved_usd > plan.max_cost_usd):
        raise RuntimeError("campaign aggregate call, token or spending allowance exhausted")
    _, started = _plan(rows)
    return active, min(started + plan.max_seconds, arm_start + plan.attempt_max_seconds) - now


def close_attempt_dispatch(journal: Path, attempt: str) -> None:
    """Stop all model dispatch after one outcome while leaving independent review available."""
    with journal.open("r+", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        rows = _rows(stream)
        if _active_attempt(rows) != attempt:
            raise ValueError("only the active attempt can close its physical dispatch")
        _append(stream, {"kind": "attempt_dispatch_closed", "attempt": attempt, "ended_at": time()})


def record_attempt_result(journal: Path, result: AttemptResult) -> None:
    """Append a reviewed terminal verdict, including failures after a stop deadline."""
    _verify_files(result.evidence)
    with journal.open("r+", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        rows = _rows(stream)
        if result.attempt != _active_attempt(rows):
            raise ValueError("result must settle the exact active attempt once")
        repairs = sum(row["kind"] == "repair_start" and row["attempt"] == result.attempt for row in rows)
        if result.repairs > repairs:
            raise ValueError("reported repairs cannot exceed preauthorized journal entries")
        # Settling remains possible after the allowance expires; do not erase a failure.
        _append(stream, {"kind": "attempt_result", "result": result.model_dump(mode="json"), "ended_at": time()})


def authorize_repair(journal: Path, *, reason: str) -> None:
    """Reserve an explicit repair before rerunning; no model or process grants itself more."""
    if not reason.strip() or len(reason) > 1000:
        raise ValueError("a bounded repair rationale is required")
    with journal.open("r+", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        rows = _rows(stream)
        plan = _check_stops(rows, time())
        active = _active_attempt(rows)
        if active is None or sum(row["kind"] == "repair_start" for row in rows) >= plan.max_repairs:
            raise RuntimeError("campaign repair allowance exhausted or no active attempt")
        _append(stream, {"kind": "repair_start", "attempt": active, "reason": reason, "started_at": time()})


def authoring_attempt_limit(journal: Path) -> int:
    """Translate reserved repairs into the existing human authoring-grant limit."""
    with journal.open(encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_SH)
        rows = _rows(stream)
    _check_stops(rows, time())
    active = _active_attempt(rows)
    if active is None:
        raise RuntimeError("authoring requires an active declared attempt")
    return 1 + sum(row["kind"] == "repair_start" and row["attempt"] == active for row in rows)


def bind_authoring_grant(journal: Path, working: dict) -> None:
    """Bind one exact existing human grant per attempt before Engineering dispatch.

    Trader's normal reservation service enforces candidate counts. This check
    prevents the qualification operator from supplying a larger grant or cycling
    through fresh grants under the same campaign attempt.
    """
    with journal.open("r+", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        rows = _rows(stream)
        _check_stops(rows, time())
        active = _active_attempt(rows)
        receipts = [receipt for receipt in working["receipts"]
                    if receipt["receipt_id"] == working["authorization_receipt_id"]]
        allowed = 1 + sum(row["kind"] == "repair_start" and row["attempt"] == active for row in rows)
        if active is None or len(receipts) != 1 or receipts[0]["command"]["budget"]["max_attempts"] > allowed:
            raise ValueError("human authoring grant exceeds the campaign's reserved repair allowance")
        bound = {"kind": "authoring_grant", "attempt": active, "working_id": working["working_id"],
                 "receipt_id": working["authorization_receipt_id"],
                 "max_attempts": receipts[0]["command"]["budget"]["max_attempts"]}
        previous = [row for row in rows if row["kind"] == "authoring_grant" and row["attempt"] == active]
        if previous and previous != [bound]:
            raise ValueError("campaign attempt cannot replace its exact human authoring grant")
        if not previous:
            _append(stream, bound)


def campaign_report(journal: Path) -> dict:
    """Report all spend against independently reviewed deliveries; expose missing cost data."""
    with journal.open(encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_SH)
        rows = _rows(stream)
    plan, started = _plan(rows)
    results = [row["result"] for row in rows if row["kind"] == "attempt_result"]
    passed = sum(result["verdict"] == "pass" for result in results)
    usage = campaign_usage(rows)
    attempts = [row["attempt"] for row in rows if row["kind"] == "attempt_start"]
    return {"deliverable": plan.deliverable, "attempts": attempts, "results": results,
            "active_attempt": _active_attempt(rows), "independently_correct_deliveries": passed,
            "physical_usage_including_prior_attempts": usage,
            "prior_unclassified_calls": sum(row["kind"] == "dispatch" and "attempt" not in row for row in rows),
            "provider_cost_per_correct_delivery_usd": str(Decimal(usage["charged_usd"]) / passed) if passed else None,
            "repairs": sum(result["repairs"] for result in results), "elapsed_seconds": max(0, time() - started),
            "reserved_repairs": sum(row["kind"] == "repair_start" for row in rows),
            "compute_cost_usd": None, "coding_agent_usage": "unmeasured",
            "total_cost_usd": None, "cost_limitation": "Provider accounting is not total execution cost."}
