"""Collect everything the page and the plan report: the national picture from CMS, the 50 test plans, every
recorded Claude run checked again in code, and the HubSpot pass logs. Writes out/results.json and docs/agencies.json.

No API key needed: it reads only files already in the repo.
"""

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stl import cms, config as C, drafts, plan, sample, usage  # noqa: E402

SVC = ["nursing", "pt", "ot", "speech", "social", "aide"]


def national(agencies):
    plans = [plan.build(a, sample.SIGNED) for a in agencies]
    sized = [p for p in plans if p["size"]["known"]]
    k = [p["size"]["charting_clinicians"] for p in sized]
    with_timely = [a for a in agencies if a["timely"] is not None]
    with_info = [a for a in agencies if a["info_provider"] is not None]
    flag = lambda key: sum(1 for p in plans if any(f["key"] == key for f in p["flags"]))  # noqa: E731
    bands = [(1, 4), (5, 9), (10, 19), (20, 39), (40, 10**6)]
    return {
        "agencies": len(agencies),
        "sized": len(sized),
        "median_charting_clinicians": statistics.median(k),
        "bands": [{"lo": lo, "hi": hi, "n": sum(lo <= x <= hi for x in k)} for lo, hi in bands],
        "on_target": sum(p["on_target"] for p in sized),
        "late_start": flag("late_start"),
        "with_timely": len(with_timely),
        "handoff_gap": flag("handoff_gap"),
        "with_info": len(with_info),
        "new_agency": flag("new_agency"),
        "unsized": flag("unsized"),
    }


def compact(agencies):
    """One short row per agency for the page's search, same fields the Python plan reads."""
    rows = []
    for a in agencies:
        rows.append(
            [
                a["ccn"],
                a["name"],
                a["city"],
                a["state"],
                a["phone"],
                (a["ownership"] or "")[:1],
                "".join("1" if s in a["services"] else "0" for s in SVC),
                a["certified"],
                a["stars"],
                a["timely"],
                a["info_provider"],
                a["episodes"],
            ]
        )
    return rows


def drafts_report(plans):
    runs = {}
    for path in sorted(Path("runs").glob("drafts_run*.json")):
        n = int(path.stem.replace("drafts_run", ""))
        rec = json.loads(path.read_text())
        rows = []
        for p in plans:
            k = rec.get(f"kickoff-{p['ccn']}")
            if k is not None:
                rows.append(
                    {
                        "ccn": p["ccn"],
                        "kind": "kickoff",
                        "problems": drafts.check("kickoff", drafts.kickoff_input(p), k),
                    }
                )
            st = usage.check(p)
            if st["stalled"] and f"nudge-{p['ccn']}" in rec:
                nd = rec[f"nudge-{p['ccn']}"]
                rows.append(
                    {"ccn": p["ccn"], "kind": "nudge", "problems": drafts.check("nudge", drafts.nudge_input(p, st), nd)}
                )
        runs[n] = {
            "drafts": len(rows),
            "passed": sum(not r["problems"] for r in rows),
            "held": [r for r in rows if r["problems"]],
        }
    return runs


def main():
    agencies = cms.load("data/agencies_cms.csv")
    plans = sample.pick(agencies)
    final = Path("runs/drafts_final.json")
    rec = json.loads(final.read_text()) if final.exists() else {}
    test = []
    for p in plans:
        st = usage.check(p)
        k = rec.get(f"kickoff-{p['ccn']}")
        nd = rec.get(f"nudge-{p['ccn']}") if st["stalled"] else None
        test.append(
            {
                "ccn": p["ccn"],
                "kickoff": {**k, "problems": drafts.check("kickoff", drafts.kickoff_input(p), k)} if k else None,
                "nudge": {**nd, "problems": drafts.check("nudge", drafts.nudge_input(p, st), nd)} if nd else None,
                "weeks": st["weeks"],
                "stalled": [s["discipline"] for s in st["stalled"]],
            }
        )
    passes = [json.loads(x.read_text()) for x in sorted(Path("runs").glob("hubspot_pass*.json"))]
    spend = json.loads(Path("out/spend.json").read_text()) if Path("out/spend.json").exists() else []
    out = {
        "signed": sample.SIGNED.isoformat(),
        "config": {k: getattr(C, k) for k in dir(C) if k.isupper()},
        "national": national(agencies),
        "test": test,
        "draft_runs": drafts_report(plans),
        "hubspot_passes": passes,
        "spend_usd": round(sum(s["cost_usd"] for s in spend), 2),
        "draft_requests": sum(s["requests"] for s in spend),
    }
    Path("out").mkdir(exist_ok=True)
    Path("out/results.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    Path("docs").mkdir(exist_ok=True)
    Path("docs/agencies.json").write_text(json.dumps(compact(agencies), separators=(",", ":")) + "\n")
    n = out["national"]
    print(
        f"{n['agencies']} agencies, {n['sized']} sized; test {len(test)}; draft runs {sorted(out['draft_runs'])}; passes {len(passes)}"
    )


if __name__ == "__main__":
    main()
