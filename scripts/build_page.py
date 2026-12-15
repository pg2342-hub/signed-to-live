"""Write docs/index.html from docs/template.html and out/results.json, then add the shared demo chrome."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stl import drafts, sample  # noqa: E402


def short(name, cap=28):
    """Cut a long agency name at a word boundary."""
    name = name.split(",")[0]
    if len(name) <= cap:
        return name
    return name[:cap].rsplit(" ", 1)[0].rstrip(",")


def examples(res):
    """Five test deals for the example buttons: a stalled one, a big one, a flagged one, a clean one, the smallest."""
    plans = {p["ccn"]: p for p in sample.load_sample()}
    test = {t["ccn"]: t for t in res["test"]}
    by_size = sorted(plans.values(), key=lambda p: p["size"]["charting_clinicians"])
    pick = []

    def add(p, why):
        if p and p["ccn"] not in [x["ccn"] for x in pick]:
            pick.append({"ccn": p["ccn"], "label": f"{short(drafts.pretty(p['name']))} ({why})"})

    add(by_size[-1], "largest")
    add(next((p for p in by_size[::-1] if test[p["ccn"]]["stalled"]), None), "stalled")
    add(next((p for p in by_size[::-1] if len(p["flags"]) >= 2), None), "flags")
    add(next((p for p in by_size[::-1] if not p["flags"] and not test[p["ccn"]]["stalled"]), None), "clean")
    add(by_size[0], "smallest")
    return pick


def main():
    res = json.loads(Path("out/results.json").read_text())
    page = Path("docs/template.html").read_text()
    page = page.replace("/*RESULTS*/null", json.dumps(res, separators=(",", ":")))
    page = page.replace("/*EXAMPLES*/[]", json.dumps(examples(res)))
    Path("docs/index.html").write_text(page)
    subprocess.run(
        [sys.executable, "scripts/demo_chrome.py", "docs/index.html", "--repo", "signed-to-live"], check=True
    )
    print("wrote docs/index.html")


if __name__ == "__main__":
    main()
