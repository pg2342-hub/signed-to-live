"""Run the autopilot against a real HubSpot account.

    python scripts/autopilot.py ping            # read-only check that the token works
    python scripts/autopilot.py seed            # mark the 50 test agencies as won deals (once)
    python scripts/autopilot.py run --pass N    # open a rollout for every won deal, then the weekly adoption check

Every pass writes runs/hubspot_pass<N>.json: what it read, what it wrote, and how many API calls it took.
Run it twice and the second pass should write nothing. Needs HUBSPOT_TOKEN.
"""

import argparse
import collections
import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stl import drafts, hubspot, runner, sample  # noqa: E402

FINAL_RUN = "runs/drafts_final.json"


def recorded_drafts():
    """The drafts the run posts: the final recorded Claude run, checked again here in code."""
    path = Path(FINAL_RUN)
    return json.loads(path.read_text()) if path.exists() else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["ping", "seed", "run", "reset"])
    ap.add_argument("--pass", dest="n", default="1")
    a = ap.parse_args()
    http = hubspot.Http(os.environ["HUBSPOT_TOKEN"])
    hub = hubspot.Hub(http)
    if a.cmd == "ping":
        r = http("GET", "/crm/v3/objects/deals", params={"limit": 1})
        print("token ok; deals visible:", len(r.get("results", [])))
        return
    if a.cmd == "reset":
        hub.reset()
        print("archived:", dict(collections.Counter(w["write"] for w in hub.log)))
        return
    plans = {p["ccn"]: p for p in sample.load_sample()}
    if a.cmd == "seed":
        made = sum(hub.seed_deal(p, drafts.pretty(p["name"]))[1] for p in plans.values())
        print(f"seeded {made} new test deals ({len(plans) - made} already there)")
        return
    rec = recorded_drafts()
    started = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    res = runner.run_pass(hub, plans, rec)
    writes = collections.Counter(w["write"] for w in hub.log)
    out = {
        "pass": int(a.n),
        "started": started,
        **res,
        "writes": dict(sorted(writes.items())),
        "write_total": sum(writes.values()),
        "api_calls": http.calls,
    }
    Path(f"runs/hubspot_pass{a.n}.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
