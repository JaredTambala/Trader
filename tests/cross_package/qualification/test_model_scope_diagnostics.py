"""Qualification diagnostics at the model/tool scope boundary.

Subject: Bounded public comparisons for failed scope proposals.
Level: Unit.
Collaborators: Real scope contracts; synthetic arguments; no model or database.
Guarantees: Mismatches remain visible without copying arbitrary tool content.
Non-goals: Tool authorization, model behavior or successful Data qualification.
"""

import json

from trader_agents import composite_data_scope_from_session
from tests.cross_package.qualification.support.local_data_loop import data_session
from tests.cross_package.qualification.support.model_scope_diagnostics import (
    scope_comparisons,
)


def test_scope_diagnostics_distinguish_aliases_and_equivalent_instants():
    """A changed timeframe is visible while an equivalent UTC boundary matches."""
    scope = composite_data_scope_from_session(
        data_session(profile_id="test", revision="a" * 64)
    )
    item = scope.items[0]
    fields = scope_comparisons(
        {
            "symbols": [item.symbols[0], "OUTSIDE"],
            "asset_class": item.asset_class,
            "timeframe": "1h",
            "start": item.start.replace("Z", "+00:00"),
            "end": item.end,
        },
        scope,
    )[0]["fields"]
    assert fields["timeframe"] == {
        "present": True,
        "matches": False,
        "proposed": "1h",
        "approved": "1Hour",
    }
    assert fields["start"]["matches"] is True
    assert fields["symbols"] == {
        "present": True,
        "outside_count": 1,
        "missing_count": 1,
    }


def test_scope_diagnostics_do_not_retain_unrecognized_values_or_payloads():
    """Arbitrary argument values, symbol names and unrelated payloads stay absent."""
    scope = composite_data_scope_from_session(
        data_session(profile_id="test", revision="a" * 64)
    )
    secret = "opaque-user-content"
    result = scope_comparisons(
        {
            "symbols": [secret],
            "timeframe": secret,
            "asset_class": secret,
            "start": secret,
            "end": {"nested": secret},
            "api_key": secret,
        },
        scope,
    )
    serialized = json.dumps(result)
    assert secret not in serialized
    assert "api_key" not in serialized
    assert result[0]["fields"]["symbols"]["outside_count"] == 1
    assert all(
        result[0]["fields"][key]["proposed"] == "unrecognized_value"
        for key in ("timeframe", "asset_class", "start", "end")
    )
