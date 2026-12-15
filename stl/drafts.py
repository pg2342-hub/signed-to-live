"""Claude writes two emails a person sends: the kickoff email after a deal closes, and the adoption nudge when a
discipline stalls. Code decides what goes in them; code checks every draft before it reaches HubSpot.

A draft that fails a check is not posted as ready. HubSpot gets a task to rewrite it by hand instead.
"""

import datetime as dt
import re

MODEL = "claude-opus-5-5"
EFFORT = "medium"
MAX_WORDS = {"kickoff": 230, "nudge": 170}

SYSTEM = """You write short operational emails for the implementation team at a company that sells AI clinical
documentation software to home health agencies. A person on that team reviews and sends every email you write.

Rules for every email:
- Plain text, no markdown, no bullet symbols other than a simple numbered list if you need one.
- Address the reader by role placeholder exactly as given (for example "[Administrator name]") and sign as
  "[Implementation lead]". Never invent a person's name, phone number or email address.
- Use only the facts, dates and numbers in the input. Write every date as the month name and day, for example
  "December 17". Do not add any other number: no new percentages, no time savings, no counts that are not in the input.
- Never promise an outcome (time saved, revenue, quality scores). The email is about getting the rollout done.
- Name the agency at least once, spelled exactly as given in "agency" even if it looks misspelled (a legal suffix
  like LLC may be dropped).
- Warm, direct and brief. Clinicians and agency leaders are busy.

Return JSON that matches the schema. In "asks", copy the exact sentence from the body that makes each ask."""

KICKOFF_TASK = """Write the kickoff email to the agency's administrator, sent the day the contract is signed.
It must: thank them; give the kickoff call date; ask for EMR access and the clinician roster by the access date;
ask them to confirm the training dates listed; give the go-live date. Raise each item under "raise_at_kickoff" in one
plain sentence as something to cover on the call. Keep it under 200 words. Ask ids: emr_access, roster, training_dates."""

NUDGE_TASK = """Write a short note to the agency's director of nursing about charting with the AI in the weeks since
go-live. Use the weekly counts given for the stalled discipline (state them as "N of M"). Suggest a 15-minute huddle
with that discipline this week and pairing the clinicians who have not started with one who has. Under 150 words.
Ask ids: huddle, pairing."""

SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "body": {"type": "string"},
        "asks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "sentence": {"type": "string"}},
                "required": ["id", "sentence"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["subject", "body", "asks"],
    "additionalProperties": False,
}

ASKS = {"kickoff": ("emr_access", "roster", "training_dates"), "nudge": ("huddle", "pairing")}


KEEP_UPPER = {"LLC", "INC", "HH", "HHA", "PC", "LP", "LLP", "PLLC", "II", "III", "USA", "DBA"}


SMALL = {"OF", "AND", "THE", "AT", "IN", "FOR", "ON"}


def pretty(name):
    """CMS names are upper case; title-case them but keep suffixes like LLC."""
    words = []
    for i, w in enumerate(re.sub(r"\s*-\s*", "-", name).split()):
        core = w.strip(",.").upper()
        if core in KEEP_UPPER:
            words.append(w.upper())
        elif i and core in SMALL:
            words.append(w.lower())
        else:
            words.append("-".join(x.capitalize() for x in w.split("-")))
    return " ".join(words)


def _md(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.strftime('%B')} {d.day}"


def kickoff_input(p):
    m = {x["key"]: x for x in p["milestones"]}
    training = sorted({x["date"] for x in p["milestones"] if x["key"].startswith("wave")})
    return {
        "to": "[Administrator name]",
        "agency": pretty(p["name"]),
        "city_state": f"{pretty(p['city'])}, {p['state']}",
        "signed": _md(p["signed"]),
        "kickoff_call": _md(m["kickoff"]["date"]),
        "access_and_roster_due": _md(m["access"]["date"]),
        "training_dates": [_md(d) for d in training],
        "training_groups": [{"who": w["who"], "clinicians": w["people"]} for w in p["waves"]],
        "go_live": _md(p["live_date"]),
        "raise_at_kickoff": [f["text"] for f in p["flags"]],
    }


def nudge_input(p, stall):
    s = stall["stalled"][0]
    label = {"nurses": "nurses", "therapists": "therapists"}[s["discipline"]]
    return {
        "to": "[Director of nursing name]",
        "agency": pretty(p["name"]),
        "go_live": _md(p["live_date"]),
        "discipline": label,
        "weekly_charting": [{"week": i + 1, "charted": a, "of": s["clinicians"]} for i, a in enumerate(s["active"])],
    }


def prompt(kind, payload):
    import json

    task = KICKOFF_TASK if kind == "kickoff" else NUDGE_TASK
    return f"{task}\n\nInput:\n{json.dumps(payload, indent=1)}"


# ---------- checks ----------

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_RE = re.compile(rf"\b({MONTHS}|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?\s+(\d{{1,2}})(st|nd|rd|th)?\b")
NUM_RE = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)(?![\w])")
BANNED = [
    (re.compile(r"\bguarantee", re.I), "a guarantee"),
    (re.compile(r"\bsav(e|es|ed|ing)\b.{0,30}\b(hour|time|minute)", re.I), "a time-savings promise"),
    (re.compile(r"\b(hours?|time|minutes?)\b.{0,20}\bsav(e|es|ed|ing)\b", re.I), "a time-savings promise"),
    (re.compile(r"\bROI\b|\brevenue\b", re.I), "an outcome claim"),
    (re.compile(r"[\w.+-]+@[\w-]+\.\w+"), "an email address"),
    (re.compile(r"\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}"), "a phone number"),
]


LIST_RE = re.compile(r"(?m)^\s*\d{1,2}[.)]\s")
WEEK_RE = re.compile(r"\b[Ww]eek \d{1,2}\b")


def _strings(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)
    else:
        yield str(x)


def _core_name(s):
    """Lower case, no punctuation, no legal suffix: "New Horizon Home Care, LLC" matches "New Horizon Home Care"."""
    words = re.sub(r"[^\w\s]", " ", s).split()
    legal = (KEEP_UPPER - {"HH", "HHA", "II", "III", "USA"}) | {"LTD", "CORP", "CO", "PA", "PLLC", "LC"}
    return " ".join(w.lower() for w in words if w.upper() not in legal)


def _norm_month(m):
    m = m.rstrip(".")
    return m[:3].lower()


def check(kind, payload, draft):
    """Returns a list of problems. Empty means the draft can go to HubSpot as ready for a person to send."""
    if "error" in draft:
        return [f"no draft ({draft['error']})"]
    body, problems = draft.get("body", ""), []
    text = " ".join(_strings(payload))
    allowed_dates = {(_norm_month(mo), int(d)) for mo, d, _ in DATE_RE.findall(text)}
    used_dates = set()
    for mo, d, _ in DATE_RE.findall(body):
        key = (_norm_month(mo), int(d))
        used_dates.add(key)
        if key not in allowed_dates:
            problems.append(f"date not in the plan: {mo} {d}")
    # numbers outside dates must come from the input
    stripped = DATE_RE.sub(" ", body)
    stripped = LIST_RE.sub(" ", stripped)  # "1." list markers and "Week 2" labels are not facts
    stripped = WEEK_RE.sub(" ", stripped)
    allowed_nums = {n.replace(",", "") for n in NUM_RE.findall(DATE_RE.sub(" ", text))}
    allowed_nums |= {"15"} if kind == "nudge" else set()  # the 15-minute huddle the task asks for
    for n in NUM_RE.findall(stripped):
        if n.replace(",", "") not in allowed_nums:
            problems.append(f"number not in the input: {n}")
    for pct in re.findall(r"\d+(?:\.\d+)?\s?%", body):
        if not re.search(r"(?<![\d.])" + re.escape(pct.replace(" ", "")), text):
            problems.append(f"percentage not in the input: {pct}")
    for rx, what in BANNED:
        if rx.search(body):
            problems.append(f"contains {what}")
    if _core_name(payload["agency"]) not in _core_name(draft.get("subject", "") + " " + body):
        problems.append("agency name missing")
    if kind == "kickoff":
        for field in ("kickoff_call", "access_and_roster_due", "go_live"):
            mo, d = payload[field].split()
            if (_norm_month(mo), int(d)) not in used_dates:
                problems.append(f"missing the {field.replace('_', ' ')} date")
        for f in payload["raise_at_kickoff"]:
            nums = [n for n in NUM_RE.findall(f) if "." in n]
            if nums and not re.search(
                r"(?<![\d.])" + re.escape(nums[0]) + r"(?!\d)", body
            ):  # the agency's own figure must be raised as given
                problems.append(f"kickoff item not raised: {f[:40]}...")
    got = {a.get("id"): a.get("sentence", "") for a in draft.get("asks", [])}
    for ask in ASKS[kind]:
        s = got.get(ask, "").strip()
        if not s:
            problems.append(f"ask missing: {ask}")
        elif s not in body:
            problems.append(f"ask sentence not found in the body: {ask}")
    words = len(body.split())
    if words > MAX_WORDS[kind]:
        problems.append(f"too long: {words} words")
    for ph in ("[Implementation lead]", payload["to"]):
        if ph not in body:
            problems.append(f"placeholder missing: {ph}")
    return problems


def params(kind, payload):
    from stl import llm

    return llm.params(MODEL, EFFORT, SYSTEM, SCHEMA, prompt(kind, payload), max_tokens=4000)
