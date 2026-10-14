"""Exact candidate and explicit human assumptions for an unapproved experiment."""

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

from .data_scope_contracts import BacktestDataScopeHandoff


class HumanProtocolProposalRequest(BaseModel):
    """Bounded exploratory choices; candidate parameters and accepted question stay pinned."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    idempotency_key: str = Field(min_length=1, max_length=200, pattern=r"\S")
    candidate_payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    brief_payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    data_scope: BacktestDataScopeHandoff
    initial_cash: float = Field(gt=0, allow_inf_nan=False)
    currency: Literal["USD"]
    commission_per_order: float = Field(ge=0, allow_inf_nan=False)
    slippage_bps: float = Field(ge=0, allow_inf_nan=False)
    max_bars: int = Field(ge=1, le=1_000_000, strict=True)
    deterministic_seed: int = Field(ge=0, le=2**31-1, strict=True)
    max_runs: Literal[1]
    claim_scope: Literal["exploratory_single_backtest"]


class HumanProtocolProposalResponse(BaseModel):
    """Immutable unapproved proposal identity for the separate human review surface."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    candidate_id: str
    proposal_id: str
    objective_id: str
    proposal_sha256: str
    design_digest: str
    proposed_by: str
    status: Literal["proposed"] = "proposed"
    review_path: str
    idempotent_replay: bool
    limitations: tuple[str, ...] = (
        "One single-symbol exploratory baseline backtest; no independent confirmation, optimization or training/test split is claimed.",
        "The proposal is unapproved. Human protocol approval and job submission are separate commands.",
    )
