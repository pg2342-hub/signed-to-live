import collections

from stl import drafts, hubspot, runner, sample, usage
from tests.fake_hubspot import FakeHttp


def _setup(n=12):
    plans = {p["ccn"]: p for p in sample.load_sample()[:n]}
    http = FakeHttp()
    hub = hubspot.Hub(http)
    for p in plans.values():
        hub.seed_deal(p, drafts.pretty(p["name"]))
    return http, hub, plans


def test_first_pass_opens_every_rollout_and_second_pass_writes_nothing():
    http, hub, plans = _setup()
    hub.log.clear()
    r1 = runner.run_pass(hub, plans, rec={})
    assert r1["rollouts_opened"] == len(plans)
    assert r1["tickets_moved"] == len(plans)
    hub.log.clear()
    r2 = runner.run_pass(hub, plans, rec={})
    assert r2["rollouts_opened"] == 0 and r2["tickets_moved"] == 0
    assert hub.log == []


def test_seed_is_idempotent():
    http, hub, plans = _setup(5)
    before = len(http.objects)
    for p in plans.values():
        assert hub.seed_deal(p, drafts.pretty(p["name"]))[1] is False
    assert len(http.objects) == before


def test_every_milestone_becomes_a_task_on_the_ticket():
    http, hub, plans = _setup(3)
    runner.run_pass(hub, plans, rec={})
    kinds = collections.Counter(t for (t, _) in http.objects)
    milestones = sum(len(p["milestones"]) for p in plans.values())
    held = sum(1 for p in plans.values()) + sum(1 for p in plans.values() if usage.check(p)["stalled"])
    # no recorded drafts here, so each kickoff and each nudge becomes a write-it-by-hand task
    assert kinds["tasks"] == milestones + held
    assert kinds["tickets"] == 3 and kinds["companies"] == 3


def test_stalled_rollouts_go_to_at_risk_with_a_note_when_the_draft_passes():
    http, hub, plans = _setup()
    stalled = [c for c, p in plans.items() if usage.check(p)["stalled"]]
    assert stalled, "sample slice should include a stalled rollout"
    c = stalled[0]
    p = plans[c]
    payload = drafts.nudge_input(p, usage.check(p))
    wk = payload["weekly_charting"]
    body = (
        f"Hi {payload['to']},\n\nSince {payload['agency']} went live on {payload['go_live']}, "
        f"{wk[-1]['charted']} of {wk[-1]['of']} {payload['discipline']} charted with the AI last week. "
        f"Could we hold a 15-minute huddle with the {payload['discipline']} this week? "
        "We could pair each person who has not started with a colleague who has.\n\n[Implementation lead]"
    )
    rec = {
        f"nudge-{c}": {
            "subject": "Charting check-in",
            "body": body,
            "asks": [
                {
                    "id": "huddle",
                    "sentence": f"Could we hold a 15-minute huddle with the {payload['discipline']} this week?",
                },
                {
                    "id": "pairing",
                    "sentence": "We could pair each person who has not started with a colleague who has.",
                },
            ],
        }
    }
    assert drafts.check("nudge", payload, rec[f"nudge-{c}"]) == []
    runner.run_pass(hub, plans, rec)
    pid, stages = hub.pipeline()
    at_risk = [
        i for (t, i), pr in http.objects.items() if t == "tickets" and pr["hs_pipeline_stage"] == stages["At risk"]
    ]
    assert len(at_risk) == len(stalled)
    notes = [pr for (t, _), pr in http.objects.items() if t == "notes"]
    assert any("Adoption note draft, ready" in n["hs_note_body"] for n in notes)


def test_live_ticket_moves_to_at_risk_when_charting_drops():
    from stl import hubspot

    http = FakeHttp()
    hub = hubspot.Hub(http)
    pid, stages = hub.pipeline()
    t = hub.create("tickets", {"hs_pipeline": pid, "hs_pipeline_stage": stages["Live"]})
    stall = {"stalled": [{"discipline": "nurses"}]}
    assert hub.weekly(t["id"], stages["Live"], stages, stall, "2027-02-10", None) is True
    assert hub.weekly(t["id"], stages["At risk"], stages, stall, "2027-02-10", None) is False
