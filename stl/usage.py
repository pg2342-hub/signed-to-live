"""Weekly charting activity after go-live. INVENTED: no vendor's usage data is public, so this is a seeded simulation.

It exists to exercise the weekly adoption check, not to estimate real adoption.
"""

import hashlib
import random

from stl import config as C


def _rng(ccn):
    return random.Random(int(hashlib.sha256(ccn.encode()).hexdigest()[:12], 16))


def weeks(p):
    """For each discipline with clinicians: how many charted with the AI in each of the first WEEKS_TRACKED weeks."""
    rnd = _rng(p["ccn"])
    out = {}
    for disc in ("nurses", "therapists"):
        n = p["size"].get(disc) or 0
        if not n:
            continue
        start = rnd.uniform(0.55, 0.98)
        drift = rnd.uniform(-0.08, 0.10)
        active = []
        for w in range(C.WEEKS_TRACKED):
            share = min(1.0, max(0.0, start + drift * w))
            active.append(round(share * n))
        out[disc] = {"clinicians": n, "active": active}
    return out


def check(p, wk=None):
    """A discipline is stalled when fewer than STALL_SHARE of its clinicians chart in two weeks running, from week 2 on."""
    wk = wk if wk is not None else weeks(p)
    stalled = []
    for disc, d in wk.items():
        low = [i >= 1 and a < C.STALL_SHARE * d["clinicians"] for i, a in enumerate(d["active"])]
        bad = [i + 1 for i in range(1, len(low)) if low[i] and (low[i - 1] or (i + 1 < len(low) and low[i + 1]))]
        if bad:
            stalled.append({"discipline": disc, "weeks": bad, **d})
    return {"weeks": wk, "stalled": stalled}
