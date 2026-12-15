"""The page computes plans in the browser. This runs docs/plan.js under Node on every agency and compares it to Python."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from stl import cms, config as C, plan, sample
from scripts.assemble import compact

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def test_js_matches_python_on_every_agency(tmp_path):
    agencies = cms.load("data/agencies_cms.csv")
    rows = tmp_path / "rows.json"
    rows.write_text(json.dumps(compact(agencies)))
    cfg = {k: getattr(C, k) for k in dir(C) if k.isupper()}
    js = f"""
const P = require({json.dumps(str(Path('docs/plan.js').resolve()))});
const rows = require({json.dumps(str(rows))});
const C = {json.dumps(cfg)};
process.stdout.write(JSON.stringify(rows.map(r => P.build(P.agency(r), {json.dumps(sample.SIGNED.isoformat())}, C))));
"""
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True, cwd=tmp_path).stdout
    got = json.loads(out)
    want = [plan.build(a, sample.SIGNED) for a in agencies]
    assert len(got) == len(want)
    for g, w in zip(got, want):
        assert g == json.loads(json.dumps(w)), w["ccn"]
