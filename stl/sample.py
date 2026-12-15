"""Pick the 50 test agencies the HubSpot run and the drafts use. Deterministic, so every run picks the same 50."""

import datetime as dt
import random

from stl import cms, plan

SIGNED = dt.date(2026, 12, 16)  # the test deals are all marked won on this date
N = 50
PER_STATE = 4


def eligible(a, p):
    sz = p["size"]
    return (
        sz["known"]
        and a["stars"] is not None
        and a["ownership"] in ("PROPRIETARY", "NON-PROFIT")
        and {"nursing", "pt"} <= set(a["services"])
        and sz["charting_clinicians"] >= 3
    )


def pick(agencies, n=N, seed=7):
    """Spread across size: sort the eligible agencies by clinician count, cut into n bands, take one per band."""
    rows = []
    for a in agencies:
        p = plan.build(a, SIGNED)
        if eligible(a, p):
            rows.append((p["size"]["charting_clinicians"], a["ccn"], a, p))
    rows.sort(key=lambda r: (r[0], r[1]))
    rnd = random.Random(seed)
    band = len(rows) / n
    out, per_state = [], {}
    for i in range(n):
        lo, hi = int(i * band), int((i + 1) * band)
        cands = rows[lo:hi]
        rnd.shuffle(cands)
        for c in cands:
            st = c[2]["state"]
            if per_state.get(st, 0) < PER_STATE:
                per_state[st] = per_state.get(st, 0) + 1
                out.append(c[3])
                break
    return out


def load_sample(path="data/agencies_cms.csv"):
    return pick(cms.load(path))
