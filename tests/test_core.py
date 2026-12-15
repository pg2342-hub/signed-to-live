import datetime as dt

from stl import config as C
from stl import drafts, plan, sample, usage

AG = {
    "ccn": "999999",
    "name": "TEST HOME HEALTH LLC",
    "city": "SPRINGFIELD",
    "state": "IL",
    "phone": "",
    "ownership": "PROPRIETARY",
    "certified": 2010,
    "stars": 3.5,
    "timely": 88.0,
    "info_provider": 90.0,
    "episodes": 2600.0,
    "services": ["nursing", "pt", "ot", "speech", "aide"],
}
SIGNED = dt.date(2026, 12, 16)


def test_size_math():
    sz = plan.size(AG)
    periods = 2600 / 2 * C.BEYOND_FFS
    assert sz["periods_per_year"] == round(periods)
    assert sz["nurses"] == -(-periods * 4.1 / 52 // 25)
    assert sz["charting_clinicians"] == sz["nurses"] + sz["therapists"]


def test_no_therapy_means_no_therapists():
    a = dict(AG, services=["nursing", "aide"])
    assert plan.size(a)["therapists"] == 0


def test_unknown_size_is_flagged():
    p = plan.build(dict(AG, episodes=None), SIGNED)
    assert not p["size"]["known"]
    assert "unsized" in {f["key"] for f in p["flags"]}


def test_business_days_skip_weekends_and_holidays():
    # Dec 24 2026 is a Thursday; Dec 25 is a holiday; next business day after Dec 24 is Mon Dec 28
    assert plan.add_business_days(dt.date(2026, 12, 24), 1) == dt.date(2026, 12, 28)


def test_late_start_flag_uses_national_rate():
    keys = {f["key"] for f in plan.build(AG, SIGNED)["flags"]}
    assert "late_start" in keys
    keys2 = {f["key"] for f in plan.build(dict(AG, timely=97.0), SIGNED)["flags"]}
    assert "late_start" not in keys2


def test_big_agency_misses_target_and_says_so():
    p = plan.build(dict(AG, episodes=60000.0), SIGNED)
    assert not p["on_target"]
    assert "past_target" in {f["key"] for f in p["flags"]}
    assert p["live_day"] == max(w["day"] for w in p["waves"]) + 1


def test_stall_needs_two_low_weeks():
    p = {"ccn": "x", "size": {"nurses": 10, "therapists": 0}}
    one = {"nurses": {"clinicians": 10, "active": [9, 5, 9, 9]}}
    two = {"nurses": {"clinicians": 10, "active": [9, 5, 5, 9]}}
    assert not usage.check(p, one)["stalled"]
    assert usage.check(p, two)["stalled"][0]["weeks"] == [2, 3]


def test_sample_is_stable():
    a = [p["ccn"] for p in sample.load_sample()]
    b = [p["ccn"] for p in sample.load_sample()]
    assert a == b and len(a) == 50 and len(set(a)) == 50


def _good(payload):
    body = (
        "Hi [Administrator name],\n\nThank you for choosing us, and welcome. Our kickoff call is on "
        f"{payload['kickoff_call']}. Could you grant EMR access by {payload['access_and_roster_due']}? "
        f"Please send the clinician roster by {payload['access_and_roster_due']} too. "
        f"Please confirm training on {payload['training_dates'][0]}. "
        f"{payload['agency']} goes live on {payload['go_live']}. "
        "On the call we will cover how referrals reach a nurse, since care started on time in 88.0% of admissions in 2025.\n\n"
        "[Implementation lead]"
    )
    asks = [
        {"id": "emr_access", "sentence": f"Could you grant EMR access by {payload['access_and_roster_due']}?"},
        {"id": "roster", "sentence": f"Please send the clinician roster by {payload['access_and_roster_due']} too."},
        {"id": "training_dates", "sentence": f"Please confirm training on {payload['training_dates'][0]}."},
    ]
    return {"subject": "Welcome", "body": body, "asks": asks}


def test_check_passes_a_clean_kickoff():
    payload = drafts.kickoff_input(plan.build(AG, SIGNED))
    assert drafts.check("kickoff", payload, _good(payload)) == []


def test_check_catches_invented_number_date_and_promise():
    payload = drafts.kickoff_input(plan.build(AG, SIGNED))
    d = _good(payload)
    d["body"] = d["body"].replace(
        "[Implementation lead]", "Most teams save 2 hours a day by January 9.\n\n[Implementation lead]"
    )
    probs = " | ".join(drafts.check("kickoff", payload, d))
    assert "number not in the input: 2" in probs
    assert "date not in the plan" in probs
    assert "time-savings" in probs


def test_check_catches_changed_percentage_and_missing_ask():
    payload = drafts.kickoff_input(plan.build(AG, SIGNED))
    d = _good(payload)
    d["body"] = d["body"].replace("88.0%", "80%")
    d["asks"] = d["asks"][:2]
    probs = " | ".join(drafts.check("kickoff", payload, d))
    assert "percentage not in the input" in probs
    assert "ask missing: training_dates" in probs


def test_pretty_keeps_suffixes():
    assert drafts.pretty("TEST HOME HEALTH LLC") == "Test Home Health LLC"


def test_check_ignores_list_markers_and_legal_suffix():
    payload = drafts.kickoff_input(plan.build(AG, SIGNED))
    payload["agency"] += ", LLC"
    d = _good(payload)
    d["body"] = d["body"].replace(", LLC", "")
    d["body"] = d["body"].replace("[Implementation lead]", "1. One\n2. Two\n3. Three\n4. Four\n\n[Implementation lead]")
    assert drafts.check("kickoff", payload, d) == []
