"""The autopilot's hands in HubSpot: CRM v3 objects and v4 associations, through a private app token.

Every write is logged, and every pass checks what already exists first, so running it twice writes nothing new.
"""

import datetime as dt
import re
import time

BASE = "https://api.hubapi.com"
PIPELINE = "Implementation"
STAGES = ["Kickoff", "EMR access", "Training", "Live", "At risk", "Adoption confirmed"]
CCN_RE = re.compile(r"\(CCN (\d{6})\)\s*$")


class Http:
    """Thin requests wrapper with the token, a pace under HubSpot's burst limit, and retry on 429."""

    def __init__(self, token, session=None):
        import requests

        self.s = session or requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        self.calls = 0

    def __call__(self, method, path, json=None, params=None):
        for attempt in range(5):
            r = self.s.request(method, BASE + path, json=json, params=params, timeout=30)
            self.calls += 1
            time.sleep(0.12)
            if r.status_code == 429:
                time.sleep(2 + attempt * 2)
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
            return r.json() if r.text else {}
        raise RuntimeError(f"{method} {path}: still rate limited")


def ms(d):
    """HubSpot wants dates as epoch milliseconds; tasks are due 17:00 UTC (morning Pacific) on the day."""
    t = dt.datetime.combine(dt.date.fromisoformat(d), dt.time(17, 0), tzinfo=dt.timezone.utc)
    return str(int(t.timestamp() * 1000))


class Hub:
    def __init__(self, http):
        self.h = http
        self.log = []

    def _w(self, kind, obj, **extra):
        self.log.append({"write": kind, **extra})
        return obj

    # ---- pipeline ----
    def pipeline(self):
        """The Implementation ticket pipeline: (pipeline id, {stage label: stage id}). Created on first run."""
        for p in self.h("GET", "/crm/v3/pipelines/tickets")["results"]:
            if p["label"] == PIPELINE:
                return p["id"], {s["label"]: s["id"] for s in p["stages"]}
        body = {
            "label": PIPELINE,
            "displayOrder": 1,
            "stages": [
                {"label": s, "displayOrder": i, "metadata": {"ticketState": "CLOSED" if s == STAGES[-1] else "OPEN"}}
                for i, s in enumerate(STAGES)
            ],
        }
        p = self._w("pipeline", self.h("POST", "/crm/v3/pipelines/tickets", json=body))
        return p["id"], {s["label"]: s["id"] for s in p["stages"]}

    # ---- search helpers ----
    def search(self, obj, filters, props, limit=100):
        out, after = [], None
        while True:
            body = {"filterGroups": [{"filters": filters}], "properties": props, "limit": limit}
            if after:
                body["after"] = after
            r = self.h("POST", f"/crm/v3/objects/{obj}/search", json=body)
            out += r.get("results", [])
            after = (r.get("paging") or {}).get("next", {}).get("after")
            if not after:
                return out

    def assoc_ids(self, frm, fid, to):
        r = self.h("GET", f"/crm/v4/objects/{frm}/{fid}/associations/{to}")
        return [str(x["toObjectId"]) for x in r.get("results", [])]

    def link(self, frm, fid, to, tid):
        self.h("PUT", f"/crm/v4/objects/{frm}/{fid}/associations/default/{to}/{tid}")
        self.log.append({"write": "association", "from": frm, "to": to})

    def create(self, obj, props):
        r = self.h("POST", f"/crm/v3/objects/{obj}", json={"properties": props})
        return self._w(obj, r, id=r["id"])

    # ---- the three passes ----
    def seed_deal(self, plan, name):
        dealname = f"{name} (CCN {plan['ccn']})"
        found = self.search("deals", [{"propertyName": "dealname", "operator": "EQ", "value": dealname}], ["dealname"])
        if found:
            return found[0]["id"], False
        d = self.create(
            "deals",
            {
                "dealname": dealname,
                "pipeline": "default",
                "dealstage": "closedwon",
                "closedate": ms(plan["signed"]),
                "description": "Test deal in a sandbox HubSpot account. The agency is a public CMS Care Compare listing, not a customer.",
            },
        )
        return d["id"], True

    def won_deals(self):
        return self.search(
            "deals", [{"propertyName": "dealstage", "operator": "EQ", "value": "closedwon"}], ["dealname", "closedate"]
        )

    def open_rollout(self, deal_id, plan, name, stages, pipeline_id, kickoff):
        """Signed deal -> company, Implementation ticket, a task per milestone, and the kickoff draft as a note."""
        if self.assoc_ids("deals", deal_id, "tickets"):
            return None
        co = self.create(
            "companies",
            {"name": name, "city": plan["city"].title(), "state": plan["state"], "phone": plan.get("phone") or ""},
        )
        self.link("deals", deal_id, "companies", co["id"])
        sz = plan["size"]
        lines = [f"Go-live {plan['live_date']} (business day {plan['live_day']})."]
        if sz["known"]:
            lines.append(f"About {sz['nurses']} nurses and {sz['therapists']} therapists chart (full-time equivalent).")
        lines += [f"Raise at kickoff: {f['text']}" for f in plan["flags"]]
        t = self.create(
            "tickets",
            {
                "subject": f"Implementation: {name}",
                "content": "\n".join(lines),
                "hs_pipeline": pipeline_id,
                "hs_pipeline_stage": stages["Kickoff"],
                "hs_ticket_priority": "HIGH" if plan["flags"] else "MEDIUM",
            },
        )
        self.link("tickets", t["id"], "deals", deal_id)
        self.link("tickets", t["id"], "companies", co["id"])
        for m in plan["milestones"]:
            task = self.create(
                "tasks",
                {
                    "hs_task_subject": f"{m['title']} ({name})",
                    "hs_task_body": f"Business day {m['day']} after signature.",
                    "hs_timestamp": ms(m["date"]),
                    "hs_task_status": "NOT_STARTED",
                    "hs_task_priority": "HIGH" if m["key"] in ("kickoff", "access", "live") else "MEDIUM",
                    "hs_task_type": "TODO",
                },
            )
            self.link("tasks", task["id"], "tickets", t["id"])
        self._note_or_task(t["id"], plan["signed"], "Kickoff email draft", kickoff)
        return t["id"]

    def _note_or_task(self, ticket_id, date, title, draft):
        """A draft that passed every check goes on the ticket as a note to send. One that failed becomes a task."""
        if draft and not draft["problems"]:
            body = f"{title}, ready for a person to review and send.\n\nSubject: {draft['subject']}\n\n{draft['body']}"
            n = self.create("notes", {"hs_note_body": body, "hs_timestamp": ms(date)})
            self.link("notes", n["id"], "tickets", ticket_id)
        else:
            why = "; ".join(draft["problems"]) if draft else "no draft"
            task = self.create(
                "tasks",
                {
                    "hs_task_subject": f"Write the {title.lower()} by hand",
                    "hs_task_body": f"The automatic draft was held: {why}",
                    "hs_timestamp": ms(date),
                    "hs_task_status": "NOT_STARTED",
                    "hs_task_priority": "HIGH",
                    "hs_task_type": "TODO",
                },
            )
            self.link("tasks", task["id"], "tickets", ticket_id)

    def weekly(self, ticket_id, stage_now, stages, stall, check_date, nudge):
        """After go-live, each week: Live if every discipline charts, At risk with a nudge if one stalls.

        A ticket already in the right stage is left alone, so the same week run twice writes nothing; a Live
        ticket whose charting drops moves to At risk the week it does.
        """
        want = "At risk" if stall["stalled"] else "Live"
        if stage_now in (stages[want], stages["Adoption confirmed"]):
            return False
        self.h(
            "PATCH", f"/crm/v3/objects/tickets/{ticket_id}", json={"properties": {"hs_pipeline_stage": stages[want]}}
        )
        self.log.append({"write": "ticket_stage", "to": want})
        if stall["stalled"]:
            self._note_or_task(ticket_id, check_date, "Adoption note draft", nudge)
        return True

    def archive(self, obj, oid):
        """HubSpot's DELETE archives: the record goes to the recycle bin and can be restored for 90 days."""
        self.h("DELETE", f"/crm/v3/objects/{obj}/{oid}")
        self.log.append({"write": f"archive_{obj}"})

    def reset(self):
        """Archive the test deals and every rollout this build opened, so the test can start over."""
        pid, _ = self.pipeline()
        for t in self.rollout_tickets(pid):
            for obj in ("tasks", "notes", "companies"):
                for oid in self.assoc_ids("tickets", t["id"], obj):
                    self.archive(obj, oid)
            self.archive("tickets", t["id"])
        for d in self.won_deals():
            if CCN_RE.search(d["properties"].get("dealname") or ""):
                self.archive("deals", d["id"])

    def rollout_tickets(self, pipeline_id):
        return self.search(
            "tickets",
            [{"propertyName": "hs_pipeline", "operator": "EQ", "value": pipeline_id}],
            ["subject", "hs_pipeline_stage"],
        )
