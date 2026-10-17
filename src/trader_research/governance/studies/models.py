"""Explicit prospective study choices; no inferred scientific defaults."""

from typing import Annotated, Literal
import math

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class StudyChoice(BaseModel):
    """Reject unknown fields and preserve a frozen typed choice at the public boundary."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class StudyPeriod(StudyChoice):
    """Explicit inclusive timezone-aware execution limits for one chronological partition."""

    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def ordered(self):
        """Reject reversed or empty chronological partitions."""
        if self.start >= self.end:
            raise ValueError("Study period start must precede end")
        return self


class StudyVariant(StudyChoice):
    """A named hypothesis/estimator bound to exact admitted strategy and risk specifications."""

    name: Text
    source_reference: Text
    source_equation: Text
    estimator_identity: Text
    changed_component: Text
    strategy_validation_ref: Text
    risk_validation_ref: Text


class StudyDesign(StudyChoice):
    """Complete editable study configuration before immutable retention.

    Fractions describe the researcher's proposed split, not inferred optimality
    or a claim that calendar durations contain those proportions of observations.
    Explicit dates govern execution; cohort quality is checked when binding runs.
    """

    question: Text
    primary: StudyVariant
    alternatives: tuple[StudyVariant, ...] = Field(max_length=2)
    development: StudyPeriod
    validation: StudyPeriod
    final_evaluation: StudyPeriod
    proposed_split_fractions: tuple[float, float, float]
    split_rationale: Text
    symbols: tuple[Text, ...] = Field(min_length=1)
    timeframe: Literal["1Min", "1Hour"]
    null_hypothesis: Text
    main_statistic: Text
    decision_rule: Text
    execution_horizon: Text
    execution_convention: Literal["full_minute_delay", "intervening_hour_delay", "optimistic_next_open"]
    delay_intervals: int = Field(strict=True, ge=0)
    commission_per_order: float = Field(ge=0, allow_inf_nan=False)
    slippage_bps: float = Field(ge=0, allow_inf_nan=False)
    initial_cash: float = Field(gt=0, allow_inf_nan=False)
    fixed_components: dict[Text, Text] = Field(min_length=1)
    comparison_kind: Literal["signal", "allocation", "cost_timing", "combined_system"]
    comparison_budget: int = Field(strict=True, ge=1, le=3)
    amendment_policy: Text

    @model_validator(mode="after")
    def coherent(self):
        """Reject overlapping dates, undeclared comparisons and unsupported timing."""
        from trader.backtest.execution import RecordedOpenPolicy
        RecordedOpenPolicy(self.execution_convention, self.delay_intervals)
        if not self.development.end < self.validation.start or not self.validation.end < self.final_evaluation.start:
            raise ValueError("Study partitions must be chronological and non-overlapping")
        fractions = self.proposed_split_fractions
        if any(not math.isfinite(v) or not 0 < v < 1 for v in fractions) or not math.isclose(sum(fractions), 1):
            raise ValueError("Proposed split fractions must be positive and sum to one")
        variants = (self.primary, *self.alternatives)
        if len({v.name for v in variants}) != len(variants) or self.comparison_budget != len(variants):
            raise ValueError("Comparison budget must match distinct primary and alternative names")
        if len(set(self.symbols)) != len(self.symbols) or any(s != s.upper() for s in self.symbols):
            raise ValueError("Study symbols must be unique uppercase identities")
        return self


class StudyBinding(StudyChoice):
    """Select one frozen comparison and date partition for a canonical run."""

    protocol_id: Text
    variant: Text
    partition: Literal["development", "validation", "final_evaluation"]
