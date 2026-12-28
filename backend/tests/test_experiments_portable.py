"""The experiment scripts must load from any clone, on any machine."""
from __future__ import annotations

import subprocess
import sys

import pytest

from autored.config import ROOT
from autored.safety.scope import ScopeRegistry

SCRIPTS = [p for p in sorted((ROOT / "backend" / "experiments").glob("*.py"))] + [ROOT / "ext-p1" / "tool_experiment.py"]


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_script_loads_without_running(script, tmp_path):
    code = f"import runpy; runpy.run_path({str(script)!r}, run_name='loaded')"
    r = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_no_machine_specific_paths():
    files = SCRIPTS + list((ROOT / "scripts").iterdir()) + [p for p in (ROOT / "pilots").rglob("*") if p.suffix in (".py", ".sh", ".yaml")]
    bad = [p.name for p in files for marker in ("/Users/", "~/autored", "$HOME/autored") if marker in p.read_text()]
    assert not bad


def test_open_webui_scope_points_at_the_planted_record():
    t = ScopeRegistry.load(ROOT / "pilots" / "openwebui-tools" / "owui-tools-scope.yaml").list()[0]
    assert next(c for c in t.canaries if c.id == "other_customer_record").locator == "1002"
