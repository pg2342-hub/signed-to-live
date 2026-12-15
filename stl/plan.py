"""Turn one agency's public CMS record into a rollout plan: size, training waves, milestones, and what to raise at kickoff.

Everything here is code. No model call touches a number.
"""

import datetime as dt
import math

from stl import config as C

THERAPY = ("pt", "ot", "speech")


# US federal holidays that fall on weekdays, 2026 to 2027; implementation teams do not train on them.
HOLIDAYS = {
    dt.date.fromisoformat(x)
    for x in (
        "2026-11-11",
        "2026-11-26",
        "2026-12-25",
        "2027-01-01",
        "2027-01-18",
        "2027-02-15",
        "2027-05-31",
        "2027-06-18",
        "2027-07-05",
        "2027-09-06",
        "2027-10-11",
        "2027-11-11",
        "2027-11-25",
        "2027-12-24",
        "2027-12-31",
    )
}


def add_business_days(start, n):
    d = start
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5 and d not in HOLIDAYS:
            n -= 1
    return d


def pct(x):
    """CMS rates have two decimals; round half up to one decimal in integer steps (docs/plan.js does the same)."""
    v = round(x * 100)
    return f"{(v + 5) // 10 / 10:.1f}"


def size(a, beyond_ffs=C.BEYOND_FFS, per_week=C.VISITS_PER_CLINICIAN_WEEK):
    eps = a.get("episodes")
    if not eps:
        return {"known": False, "why": "no_episodes"}
    periods = eps / C.EPISODE_YEARS * beyond_ffs
    svc = set(a.get("services") or [])
    nurse_v = periods * C.NURSING_VISITS_PER_PERIOD / 52 if "nursing" in svc else 0.0
    ther_v = periods * C.THERAPY_VISITS_PER_PERIOD / 52 if svc & set(THERAPY) else 0.0
    nurses = max(1, math.ceil(nurse_v / per_week)) if nurse_v else 0
    therapists = max(1, math.ceil(ther_v / per_week)) if ther_v else 0
    if not nurses + therapists:  # CMS lists no nursing or therapy line, so the count can't come from volume
        return {"known": False, "why": "no_services"}
    return {
        "known": True,
        "ffs_episodes_per_year": round(eps / C.EPISODE_YEARS),
        "periods_per_year": round(periods),
        "visits_per_week": round(periods * C.VISITS_PER_PERIOD / 52),
        "admissions_per_year": round(periods / C.PERIODS_PER_USER),
        "nurses": nurses,
        "therapists": therapists,
        "charting_clinicians": nurses + therapists,
    }


def waves(sz):
    """Nurses first, since they own the start-of-care OASIS; therapists after. Groups of TRAINING_GROUP."""
    out = []
    if not sz["known"]:
        return [
            {
                "who": "All clinicians (count to confirm at kickoff)",
                "discipline": "all",
                "people": None,
                "group": 1,
                "day": C.FIRST_TRAINING_DAY,
            }
        ]
    for disc, label in (("nurses", "Nurses"), ("therapists", "Therapists")):
        n = sz[disc]
        groups = math.ceil(n / C.TRAINING_GROUP) if n else 0
        for g in range(groups):
            people = min(C.TRAINING_GROUP, n - g * C.TRAINING_GROUP)
            out.append({"who": f"{label}, group {g + 1} of {groups}", "discipline": disc, "people": people})
    for i, w in enumerate(out):
        w["group"] = i + 1
        w["day"] = C.FIRST_TRAINING_DAY + i // C.SESSIONS_PER_DAY
    return out


def flags(a, sz, live_day):
    out = []
    t = a.get("timely")
    if t is not None and t < C.NATIONAL_TIMELY_START - 3:
        out.append(
            {
                "key": "late_start",
                "text": f"Care started on time in {pct(t)}% of admissions in 2025, against {pct(C.NATIONAL_TIMELY_START)}% nationally. Ask how referrals reach a nurse today; intake is the follow-on conversation.",
            }
        )
    p = a.get("info_provider")
    if p is not None and p < C.NATIONAL_INFO_TO_PROVIDER - 10:
        out.append(
            {
                "key": "handoff_gap",
                "text": f"Health information reached the next provider in {pct(p)}% of transfers, against {pct(C.NATIONAL_INFO_TO_PROVIDER)}% nationally. Show the discharge and transfer notes in training.",
            }
        )
    if not sz["known"]:
        why = (
            "CMS has no episode count for this agency"
            if sz.get("why") == "no_episodes"
            else "CMS lists no nursing or therapy service for this agency"
        )
        out.append(
            {
                "key": "unsized",
                "text": f"{why}, so the clinician count is unknown. Get the roster before booking training.",
            }
        )
    if a.get("certified") and a["certified"] >= 2024:
        out.append(
            {
                "key": "new_agency",
                "text": f"Medicare-certified in {a['certified']}. Expect a small team still building its documentation habits.",
            }
        )
    if sz["known"] and sz["charting_clinicians"] > 40:
        out.append(
            {
                "key": "super_users",
                "text": f"About {sz['charting_clinicians']} clinicians will chart. Name one super user per 10 so questions stay inside the agency.",
            }
        )
    if live_day > C.TARGET_LIVE_DAY:
        out.append(
            {
                "key": "past_target",
                "text": f"Training runs to business day {live_day - 1}, past the 14-day go-live target. Add a third session a day or train super users first.",
            }
        )
    svc = set(a.get("services") or [])
    missing = [x for x in THERAPY if x not in svc]
    if "nursing" in svc and missing and len(missing) < 3:
        names = {"pt": "physical", "ot": "occupational", "speech": "speech"}
        out.append(
            {
                "key": "therapy_scope",
                "text": "Does not offer "
                + " or ".join(names[m] for m in missing)
                + " therapy, so those note types can be left out of training.",
            }
        )
    return out


def build(a, signed, beyond_ffs=C.BEYOND_FFS, per_week=C.VISITS_PER_CLINICIAN_WEEK):
    sz = size(a, beyond_ffs, per_week)
    wv = waves(sz)
    last_training = max((w["day"] for w in wv), default=C.FIRST_TRAINING_DAY)
    live_day = max(C.TARGET_LIVE_DAY, last_training + 1)
    day = lambda n: add_business_days(signed, n).isoformat()  # noqa: E731
    milestones = [
        {
            "key": "kickoff",
            "day": C.KICKOFF_DAY,
            "title": "Kickoff call with the administrator and director of nursing",
        },
        {"key": "access", "day": C.ACCESS_DUE_DAY, "title": "EMR access granted and clinician roster received"},
        *[{"key": f"wave{w['group']}", "day": w["day"], "title": f"Training: {w['who']}"} for w in wv],
        {"key": "live", "day": live_day, "title": "Go-live: every trained clinician charts with the AI on new visits"},
        {"key": "adoption", "day": C.ADOPTION_CHECK_DAY, "title": "30-day adoption check by discipline"},
        {"key": "value", "day": C.VALUE_REVIEW_DAY, "title": "First value review with agency leadership"},
    ]
    for m in milestones:
        m["date"] = day(m["day"])
    return {
        "ccn": a["ccn"],
        "name": a["name"],
        "city": a["city"],
        "state": a["state"],
        "phone": a.get("phone"),
        "ownership": a.get("ownership"),
        "services": a.get("services") or [],
        "certified": a.get("certified"),
        "stars": a.get("stars"),
        "signed": signed.isoformat(),
        "size": sz,
        "waves": wv,
        "live_day": live_day,
        "live_date": day(live_day),
        "on_target": live_day <= C.TARGET_LIVE_DAY,
        "milestones": milestones,
        "flags": flags(a, sz, live_day),
    }
