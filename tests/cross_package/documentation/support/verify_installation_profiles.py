"""Build fresh wheel installations and exercise each declared integration profile.

This executable packaging verifier runs outside the repository import path. It
uses temporary environments and does not alter the developer's selected extras.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


BASE = '''
from datetime import datetime, timezone, timedelta
from pathlib import Path
import importlib.util
import trader, trader_standard, trader_research
from trader.backtest import BacktestRunner, BacktestSpec
from trader.config import build_config
from trader.event_store import NoOpEventStore
from trader_standard import NoOpStrategy, NoOpRiskManager
from trader_research.knowledge.extractors import extract_text
start = datetime(2026,1,1,tzinfo=timezone.utc)
result = BacktestRunner(build_config({}), BacktestSpec(start,start+timedelta(minutes=1),'1Min'),
    strategy=NoOpStrategy(),risk_manager=NoOpRiskManager(),event_store=NoOpEventStore(),
    initial_cash=1000).run()
assert result.total_runs == 0
Path('source.txt').write_text('Research text')
assert extract_text('source.txt').sections[0].text == 'Research text'
'''
PROBES = {
    'core': '''
for module in ('langgraph', 'pypdf', 'mcp', 'fastapi', 'reflex', 'plotly'):
    assert importlib.util.find_spec(module) is None, module
for package, extra in (('trader_agents','agents'),('trader_mcp','mcp'),('trader_console_api','console')):
    try:
        __import__(package)
    except ImportError as exc:
        assert 'trader['+extra+']' in str(exc)
    else:
        raise AssertionError(package+' unexpectedly available')
try:
    extract_text('missing.pdf')
except ImportError as exc:
    assert 'trader[knowledge]' in str(exc)
else:
    raise AssertionError('Missing PDF dependency was hidden')
''',
    'console': 'from trader_console_api import create_app\nfrom trader_console_api.openapi import render_openapi\nimport json\nassert json.loads(render_openapi())["openapi"]\n',
    'mcp': 'import trader_mcp.runtime.server\nfrom mcp.server.fastmcp import FastMCP\nassert FastMCP("installation-check")\n',
    'agents': '''
import trader_agents
from trader_research.experiments.implementations.bundles import NUMERICAL_PACKAGES, capture_python_environment
environment = capture_python_environment()
assert all(environment["distributions"][name] for name in NUMERICAL_PACKAGES)
assert len(environment["trader_code_digest"]) == 64
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.postgres import PostgresSaver
graph = StateGraph(dict)
graph.add_node('step', lambda state: state)
graph.add_edge(START,'step')
graph.add_edge('step',END)
assert graph.compile().invoke({'verified':True}) == {'verified':True}
''',
    'knowledge': '''
from pypdf import PdfWriter
writer = PdfWriter()
writer.add_blank_page(width=72,height=72)
writer.write('blank.pdf')
assert extract_text('blank.pdf').warnings
''',
    'optimization': 'import optuna\nimport trader_research.experiments\nassert optuna.create_study()\n',
    'ml': 'import mlflow.pyfunc\nfrom trader_mlflow import MLflowLocalPyfuncAdapter, MLflowPyfuncPredictor\n',
}


def verify_profiles(wheel: Path, profiles: list[str]) -> None:
    """Install the built wheel with isolated dependencies, then run feature probes."""
    environment = dict(os.environ)
    environment.pop('PYTHONPATH', None)
    for profile in profiles:
        with tempfile.TemporaryDirectory(prefix='trader-profile-') as temporary:
            root = Path(temporary)
            venv = root/'venv'
            subprocess.run(['uv', 'venv', '--python', sys.executable, str(venv)], check=True, env=environment)
            python = venv/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
            requirement = str(wheel.resolve()) + ('' if profile == 'core' else f'[{profile}]')
            subprocess.run(['uv', 'pip', 'install', '--python', str(python), requirement], check=True, env=environment)
            probes = ''.join(code for key, code in PROBES.items() if key != 'core') if profile == 'full' else PROBES[profile]
            subprocess.run([str(python), '-c', BASE+probes], cwd=root, check=True, env=environment)
            print(f'{profile}: passed', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheel', type=Path)
    parser.add_argument('--profiles', default=','.join([*PROBES, 'full']))
    args = parser.parse_args()
    verify_profiles(args.wheel, args.profiles.split(','))
