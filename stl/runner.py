"""One autopilot pass: open a rollout for every new won deal, then run the weekly adoption check."""

from stl import drafts, hubspot, usage


def checked(kind, payload, raw):
    if raw is None:
        return None
    return {**raw, "problems": drafts.check(kind, payload, raw)}


def run_pass(hub, plans, rec):
    pid, stages = hub.pipeline()
    deals = hub.won_deals()
    ccn_of_deal = {}
    todo = {}  # ticket id -> (ccn, stage now)
    for d in deals:
        m = hubspot.CCN_RE.search(d["properties"].get("dealname") or "")
        if not m or m.group(1) not in plans:
            continue
        ccn_of_deal[d["id"]] = m.group(1)
        p = plans[m.group(1)]
        k = checked("kickoff", drafts.kickoff_input(p), rec.get(f"kickoff-{p['ccn']}"))
        tid = hub.open_rollout(d["id"], p, drafts.pretty(p["name"]), stages, pid, k)
        if tid:
            todo[tid] = (p["ccn"], stages["Kickoff"])
    # tickets from earlier passes (search can lag a few seconds, so new ones come from the loop above)
    for t in hub.rollout_tickets(pid):
        if t["id"] in todo:
            continue
        deal_ids = hub.assoc_ids("tickets", t["id"], "deals")
        ccn = ccn_of_deal.get(deal_ids[0]) if deal_ids else None
        if ccn:
            todo[t["id"]] = (ccn, t["properties"].get("hs_pipeline_stage"))
    moved = 0
    for tid, (ccn, stage_now) in todo.items():
        p = plans[ccn]
        st = usage.check(p)
        nd = checked("nudge", drafts.nudge_input(p, st), rec.get(f"nudge-{ccn}")) if st["stalled"] else None
        check_day = next(x["date"] for x in p["milestones"] if x["key"] == "adoption")
        moved += hub.weekly(tid, stage_now, stages, st, check_day, nd)
    return {
        "won_deals_read": len(deals),
        "rollouts_opened": sum(1 for w in hub.log if w["write"] == "tickets"),
        "tickets_moved": moved,
    }
