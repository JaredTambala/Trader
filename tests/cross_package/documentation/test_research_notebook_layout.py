"""Repository discovery and structure of independent research notebooks.

Subject: Research notebook locations and their reader-facing index.
Level: Filesystem contract.
Collaborators: Real notebooks and Markdown; no database or kernel.
Guarantees: All studies exist outside package docs and are indexed and valid.
Non-goals: Calculation correctness, historical results or local saved-output policy.
"""
from pathlib import Path

import nbformat

ROOT = Path(__file__).resolve().parents[3]
NAMES = ("session_return", "continuation", "shock_response", "factor_residual", "allocation", "pairs", "cross_sectional_momentum", "fixed_forecast_allocation", "signal_decay")


def test_research_studies_are_indexed_outside_package_docs():
    """Discover every independent study at its canonical repository path."""
    directory = ROOT / "notebooks/research"
    index = (directory / "README.md").read_text()
    for name in NAMES:
        filename = f"{name}_research.ipynb"
        assert f"]({filename})" in index
        assert not (ROOT / "src/trader_research/docs" / filename).exists()
        nbformat.validate(nbformat.read(directory / filename, as_version=4))
