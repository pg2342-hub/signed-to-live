"""Have Claude write the kickoff email for every test agency and the nudge for every stalled one, in one batch.

    python scripts/draft.py --runs 1 [--only CCN,CCN] [--label note]

Answers go to runs/drafts_run<N>.json; cost goes to out/spend.json. Needs ANTHROPIC_API_KEY.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stl import drafts, llm, sample, usage  # noqa: E402


def requests_for(plans, only):
    items = []
    for p in plans:
        if only and p["ccn"] not in only:
            continue
        payload = drafts.kickoff_input(p)
        items.append((f"kickoff-{p['ccn']}", drafts.params("kickoff", payload)))
        st = usage.check(p)
        if st["stalled"]:
            items.append((f"nudge-{p['ccn']}", drafts.params("nudge", drafts.nudge_input(p, st))))
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="1")
    ap.add_argument("--only", default="")
    ap.add_argument("--label", default="")
    ap.add_argument("--batch", default="", help="collect this earlier batch instead of sending a new one")
    a = ap.parse_args()
    import anthropic

    client = anthropic.Anthropic()
    plans = sample.load_sample()
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    runs = [int(x) for x in a.runs.split(",")] if "," in a.runs else list(range(1, int(a.runs) + 1))
    spend_path = Path("out/spend.json")
    spend = json.loads(spend_path.read_text()) if spend_path.exists() else []
    for r in runs:
        items = requests_for(plans, only)
        out, usage_, cost = llm.run_batch(client, items, a.batch or None)
        path = Path(f"runs/drafts_run{r}.json")
        path.parent.mkdir(exist_ok=True)
        old = json.loads(path.read_text()) if path.exists() and only else {}
        old.update(out)
        path.write_text(json.dumps(old, indent=1, sort_keys=True) + "\n")
        spend.append({"run": r, "label": a.label, "requests": len(items), "usage": usage_, "cost_usd": cost})
        print(f"run {r}: {len(items)} drafts, ${cost}")
    spend_path.parent.mkdir(exist_ok=True)
    spend_path.write_text(json.dumps(spend, indent=1) + "\n")


if __name__ == "__main__":
    main()
