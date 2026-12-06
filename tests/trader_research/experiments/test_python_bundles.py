"""Research source bundles through canonical registration, admission and execution.

Subject: Multi-module identity, numerical environment and private import state.
Level: Component and subprocess integration with real source compilation and NumPy.
Collaborators: In-memory canonical artifact store; a fresh Python interpreter.
Guarantees: Helper/environment drift rejects, full bundle identity round-trips,
modules do not leak across trials, and numerical code executes via admission.
Non-goals: OS sandboxing, model efficacy or dependency installation.
"""

import json
import os
import subprocess
import sys
from copy import deepcopy

import pytest

from trader.event_store import NoOpEventStore
from trader.portfolio import Portfolio
from trader_research.experiments.implementations import (
    PythonSourceBundle,
    capture_python_environment,
    register_strategy_implementation,
    validate_strategy_implementation,
    instantiate_strategy,
    ImplementationVersion,
    get_implementation,
)
from trader_research.foundation import InMemoryResearchArtifactStore
from tests.trader_research.experiments.test_decision_context import NOW

SOURCE = """from trader.strategies import StrategyOutput, Strategy
from helper import quantity
class Idea(Strategy):
    strategy_id = "bundle-idea"
    def __init__(self, seed):
        self.seed = seed
    def evaluate(self, context):
        return StrategyOutput(orders=[{"symbol": context.symbols[0], "side": "buy", "qty": quantity(self.seed), "order_type": "market"}])
def build_strategy(seeds):
    return Idea(seeds["fit"])
"""
HELPER = """import numpy as np
import pandas as pd
from scipy import linalg
calls = 0
def quantity(seed):
    global calls
    calls += 1
    rng = np.random.default_rng(seed)
    values = pd.Series([1.0, 2.0])
    return float(linalg.norm(values)) + float(rng.uniform()) + calls
"""


def _register(store=None):
    bundle = PythonSourceBundle(
        {"strategy": SOURCE, "helper": HELPER},
        "strategy",
        capture_python_environment(),
        {"fit": 7},
    )
    store = store if store is not None else InMemoryResearchArtifactStore()
    registered = register_strategy_implementation(
        name="bundle",
        version="1",
        source_code=SOURCE,
        factory_name="build_strategy",
        runtime_requirements={"python_bundle": bundle.to_dict()},
        artifact_store=store,
    )
    assert registered.ok, registered
    implementation = ImplementationVersion.from_dict(
        registered.data["implementation_version"]
    )
    validated = validate_strategy_implementation(
        implementation_version_id=implementation.implementation_version_id,
        artifact_store=store,
    )
    assert validated.ok, validated
    assert validated.data["implementation_validation_report"]["valid"], validated
    return store, implementation, bundle


def test_bundle_executes_scientific_helpers_and_resets_module_state():
    """A registered module bundle runs through admission and gets fresh helper state per trial."""
    _, implementation, _ = _register()
    results = []
    for trial in range(2):
        strategy = instantiate_strategy(
            implementation,
            symbols=["SPY"],
            asset_class="stocks",
            timeframe="1Min",
            parameters={},
        )
        results.append(
            strategy.generate_orders(
                run_id=str(trial),
                cycle_id="c",
                decision_ts=NOW,
                event_store=NoOpEventStore(),
                portfolio=Portfolio.empty(cash_balance=100),
            )
        )
    assert results[0] == results[1]
    assert results[0][0]["qty"] > 3
    assert not any(name.startswith("_trader_bundle_") for name in sys.modules)


def test_bundle_source_and_environment_changes_have_new_identity():
    """Changing helper source or the lock changes identity; tampering fails reconstruction."""
    _, _, bundle = _register()
    payload = bundle.to_dict()
    changed = deepcopy(payload)
    changed["sources"]["helper"] += "\n# revision\n"
    with pytest.raises(ValueError, match="identity"):
        PythonSourceBundle.from_dict(changed)
    revised = PythonSourceBundle(
        changed["sources"], "strategy", bundle.environment, bundle.seeds
    )
    assert revised.to_dict()["bundle_id"] != payload["bundle_id"]
    changed = deepcopy(payload)
    changed["environment"]["distributions"]["numpy"] = "0.0.0"
    unavailable = PythonSourceBundle(
        bundle.sources, "strategy", changed["environment"], bundle.seeds
    )
    assert unavailable.to_dict()["bundle_id"] != payload["bundle_id"]
    with pytest.raises(ValueError, match="environment unavailable or changed"):
        unavailable.verify_environment()


def test_catalogue_source_option_covers_helper_modules():
    """Default catalogue output cannot disclose source hidden inside runtime requirements."""
    store, implementation, _ = _register()
    bounded = get_implementation(store, implementation.implementation_version_id)
    full = get_implementation(
        store, implementation.implementation_version_id, include_source=True
    )
    assert (
        "sources"
        not in bounded.data["implementation"]["runtime_requirements"]["python_bundle"]
    )
    assert (
        full.data["implementation"]["runtime_requirements"]["python_bundle"]["sources"][
            "helper"
        ]
        == HELPER
    )


def test_bundle_reopens_in_fresh_process(tmp_path):
    """Serialized canonical content executes with the same pinned installed environment."""
    _, implementation, _ = _register()
    path = tmp_path / "implementation.json"
    path.write_text(json.dumps(implementation.to_dict()))
    code = """import json, sys
from trader_research.experiments.implementations import ImplementationVersion, instantiate_strategy
item = ImplementationVersion.from_dict(json.load(open(sys.argv[1])))
strategy = instantiate_strategy(item, symbols=['SPY'], asset_class='stocks', timeframe='1Min', parameters={})
print(strategy.strategy_id)
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(path)],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": "src:."},
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "bundle-idea"


def test_unsafe_helper_is_checked_even_when_entry_module_is_safe():
    """Admission inspects every helper, including unused modules, before running code."""
    from dataclasses import replace
    from trader_research.experiments.implementations.runtime import (
        source_safety_blockers,
    )

    _, implementation, bundle = _register()
    changed = PythonSourceBundle(
        {**bundle.sources, "unsafe": "import socket\n"},
        "strategy",
        bundle.environment,
        bundle.seeds,
    )
    candidate = replace(
        implementation, runtime_requirements={"python_bundle": changed.to_dict()}
    )
    assert any(
        "unsafe: import is not allowed: socket" in error
        for error in source_safety_blockers(candidate)
    )


def test_entry_source_cannot_disagree_with_bundle():
    """The existing single-source digest cannot describe a different executed entry module."""
    from dataclasses import replace
    from trader_research.experiments.implementations.runtime import (
        source_safety_blockers,
    )

    _, implementation, _ = _register()
    assert source_safety_blockers(
        replace(implementation, source_code=SOURCE + "\n# mismatch")
    ) == ("Implementation source_code differs from bundle entry module",)


def test_risk_bundle_receives_declared_seeds_and_scientific_helpers():
    """Risk factories use the same immutable numerical bundle and admission services."""
    from trader_research.experiments.implementations import (
        register_risk_manager_implementation, validate_risk_manager_implementation, instantiate_risk_manager,
    )
    source = '''from trader_standard.risk import MaxOrdersPerRunRiskManager
from helper import limit
def build_risk(seeds):
    return MaxOrdersPerRunRiskManager(limit=limit(seeds["fit"]))
'''
    helper = '''import numpy as np
def limit(seed):
    return int(np.random.default_rng(seed).integers(1, 2))
'''
    bundle = PythonSourceBundle({'risk': source, 'helper': helper}, 'risk', capture_python_environment(), {'fit': 7})
    store = InMemoryResearchArtifactStore()
    registered = register_risk_manager_implementation(name='risk-bundle', version='1', source_code=source,
        factory_name='build_risk', runtime_requirements={'python_bundle': bundle.to_dict()}, artifact_store=store)
    assert registered.ok
    item = ImplementationVersion.from_dict(registered.data['implementation_version'])
    result = validate_risk_manager_implementation(implementation_version_id=item.implementation_version_id, artifact_store=store)
    assert result.ok, result.errors
    from trader.risk import RiskContext
    manager = instantiate_risk_manager(item, parameters={})
    approved, rejected = manager.evaluate(
        [{"symbol": "SPY", "qty": 1}, {"symbol": "QQQ", "qty": 1}],
        RiskContext(positions={}, open_orders=(), price_lookup={}, run_id="r", cycle_id="c", decision_ts=NOW),
    )
    assert len(approved) == len(rejected) == 1
    assert rejected[0]["rejection_reason"] == "max_orders_per_run"


def test_shared_logging_source_is_copied_and_pinned_without_unrelated_files(tmp_path, monkeypatch):
    """The standalone logging dependency belongs to the same copied and hashed source set."""
    from trader_research.experiments.implementations import bundles

    (tmp_path / "trader").mkdir()
    (tmp_path / "trader" / "__init__.py").write_text("# package")
    shared = tmp_path / "trader_logging.py"
    shared.write_text("# first")
    (tmp_path / ".env").write_text("PRIVATE")
    (tmp_path / "unrelated.py").write_text("PRIVATE")
    sources = bundles.runtime_python_sources(tmp_path)
    assert {str(p.relative_to(tmp_path)) for p in sources} == {"trader/__init__.py", "trader_logging.py"}
    before = bundles.capture_python_environment()["trader_code_digest"]
    original_read = bundles.Path.read_bytes
    def changed_logging(path):
        content = original_read(path)
        return content + b"\n# changed" if path.name == "trader_logging.py" else content
    monkeypatch.setattr(bundles.Path, "read_bytes", changed_logging)
    after = bundles.capture_python_environment()["trader_code_digest"]
    assert before != after


def test_exact_fraction_import_is_limited_to_the_named_signal_caller():
    """Allow one exact numeric type while denying other imports, aliases, callers and shadow modules."""
    from dataclasses import replace

    from trader_research.experiments.implementations.runtime import _source_safety_blockers
    from trader_research.foundation.signal_interfaces import NUMERICAL, NUMERICAL_VALIDATOR, SESSION

    impl = ImplementationVersion(
        implementation_version_id="example", implementation_kind="signal", name="price", version="1",
        source_code="", source_hash="", entrypoint={"runtime_contract": NUMERICAL}, parameter_schema={},
        runtime_requirements={"component": {"validator": NUMERICAL_VALIDATOR}})
    statement = "from fractions import Fraction"
    assert _source_safety_blockers(impl, statement) == ()
    for rejected in ("import fractions", "from fractions import *", "from fractions import decimal",
                     statement + " as F", statement + ", decimal", "from .fractions import Fraction",
                     "from fractions.helper import Fraction", statement + "\nimport os"):
        assert _source_safety_blockers(impl, rejected)
    assert _source_safety_blockers(impl, statement, frozenset({"fractions"}))
    for other in (replace(impl, implementation_kind="strategy"),
                  replace(impl, entrypoint={"runtime_contract": SESSION}),
                  replace(impl, runtime_requirements={})):
        assert _source_safety_blockers(other, statement)
