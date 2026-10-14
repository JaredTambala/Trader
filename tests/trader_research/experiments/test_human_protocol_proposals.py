"""Human exploratory protocol budget and scope policy.

Subject: Explicit human execution assumptions and single-symbol budget meaning.
Level: Deterministic domain contract.
Collaborators: Actual immutable assumptions and scope policy; no adapters.
Guarantees: Unsupported multi-symbol cycle/bar mapping, nonfinite costs and coerced
integer budgets cannot become a prospective human protocol.
Non-goals: Candidate lineage, PostgreSQL persistence, approval or execution.
"""

import pytest

from trader_research.experiments.human_proposals import HumanProtocolAssumptions, _require_single_symbol_baseline


@pytest.mark.parametrize("requirements", [[], [{"symbols": ["AAA", "BBB"]}], [{"symbols": ["AAA"]}, {"symbols": ["BBB"]}]])
def test_human_baseline_rejects_ambiguous_symbol_and_cycle_scope(requirements):
    """A one-run approval cannot silently become an ambiguous multi-symbol bar budget."""
    with pytest.raises(ValueError, match="single-symbol"):
        _require_single_symbol_baseline({"data_requirements": requirements})
    _require_single_symbol_baseline({"data_requirements": [{"symbols": ["AAA"]}]})


@pytest.mark.parametrize("change", [{"initial_cash": float("nan")}, {"slippage_bps": float("inf")},
                                   {"max_bars": True}, {"max_runs": True}, {"deterministic_seed": 1.5}])
def test_human_assumptions_reject_ambiguous_or_nonfinite_execution_choices(change):
    """Explicit numerical assumptions reject nonfinite money and bool/fractional integer coercion."""
    values = {"initial_cash": 1000, "currency": "USD", "commission_per_order": 0, "slippage_bps": 0,
              "max_bars": 100, "deterministic_seed": 0, "max_runs": 1, "claim_scope": "exploratory_single_backtest"}
    with pytest.raises(ValueError):
        HumanProtocolAssumptions(**{**values, **change})
