# Signed to live

When a home health agency signs, this opens its rollout in HubSpot without anyone retyping the contract. It reads the agency's public Medicare record, works out in code how many nurses and therapists need training and when, creates the implementation ticket with a task per milestone and a kickoff email draft, then checks weekly charting after go-live and moves a stalled rollout to At risk with a drafted nudge.

Page: https://pranavgudise.dev/signed-to-live/ (pick any of the 12,409 Medicare-certified agencies and see the rollout it would open)

## What it does

1. **Watch for signed deals.** Each pass reads every HubSpot deal marked Closed won. The deal carries the agency's CMS Certification Number. A deal that already has an implementation ticket is skipped, so running a pass again over finished rollouts writes nothing.
2. **Size it in code.** CMS Care Compare gives each agency's Medicare fee-for-service episodes over two years. MedPAC's visit mix per 30-day period (8.4 visits: 4.1 nursing, 3.8 therapy) and two assumptions you can change (all patients per Medicare fee-for-service patient, visits per clinician per week) give weekly visits, then nurses and therapists to train. Training runs in groups of 10, two sessions a day, nurses first, on business days with US holidays skipped. An agency with no episode count, or no nursing or therapy line in CMS, is left unsized and its ticket asks for the roster first. No model touches a number.
3. **Open the rollout.** It creates the company, an **Implementation** ticket on its own pipeline (Kickoff, EMR access, Training, Live, At risk, Adoption confirmed), and a dated task for each milestone: kickoff call, EMR access and roster, each training group, go-live, the 30-day adoption check and the 45-day value review. It also lists what to raise at kickoff, from the agency's own CMS measures against the national rate: late starts of care, weak handoffs to the next provider, new agencies, agencies big enough to need super users, and therapy lines the agency doesn't offer.
4. **Draft, check, then post.** Claude writes the kickoff email and, for a stalled discipline, the adoption nudge. Code then checks every draft: every date and number must come from the plan, any percentage must be in the input, the agency's own CMS figure must be raised, all asks must be in the body, it must stay under the word limit, and it can't contain a time-savings promise, revenue or ROI, an email address or a phone number, and must keep the role placeholders for the names. A draft that passes goes on the ticket as a note for a person to send. One that fails becomes a "write this by hand" task. Nothing is ever sent.
5. **Weekly check.** After go-live it reads weekly charting by discipline. A discipline under 60% two weeks running moves the ticket to At risk with the nudge; otherwise it moves to Live. A Live ticket moves to At risk the week its charting drops, and a ticket already in the right stage is left alone. In the test the four weeks after go-live are simulated, so one pass runs them all.

## Results

**Across all 12,409 agencies** (CMS Care Compare, October 2026 file): 8,541 have both an episode count and a nursing or therapy line, so they can be sized; the other 3,868 get a ticket that asks for the roster first. The median sized agency needs 4 clinicians trained. At the default settings, 8,518 of the 8,541 fit inside the 14-day go-live target; the other 23 need a third training session a day or super users trained first. 2,376 of 8,775 agencies with a timely-start score start care more than 3 points under the national rate, and 2,020 of 7,356 send health information to the next provider more than 10 points under it. Both become items to raise at kickoff.

**In a real HubSpot account.** 50 agencies, stratified by size across states, were marked as won test deals in a sandbox account, signed January 13, 2027.

| Pass | Won deals read | Rollouts opened | Writes | Moved to At risk |
|---|---|---|---|---|
| 1 | 50 | 50 | 1,152 (50 tickets, 368 tasks, 58 notes, 576 links, 50 companies, 50 stage moves) | 13 |
| 2 | 50 | 0 | 0 (103 read calls) | 0 |

The 13 At risk moves come from the invented weekly charting numbers. A first run of the same test, with a December signing date that put training on Christmas Eve, was archived to HubSpot's recycle bin and run again.

**Claude drafts** (claude-opus-5-5, Batches API): 63 drafts per run, 50 kickoff emails and 13 nudges.

| Run | Pass every check | Held for a person |
|---|---|---|
| 1 | 61 | 2 |
| 2 | 60 | 3 |
| 3 (posted to HubSpot) | 58 | 5 |

Every held draft left out one of the agency's own CMS figures that the kickoff call is meant to raise, most often the on-time start rate. The prompt and checks were tuned in earlier runs on these same 50 agencies, so the results are tuned on the agencies they report. The three final runs cost $1.80; every Claude run for this build, development included, cost $4.43.

## Data

- **Agencies:** CMS Care Compare, Home Health Care Agencies, October 2026 file (dataset 6jpm-sxkc). Episodes cover 2023 to 2024 (Medicare fee-for-service); quality measures cover 2025. `data/agencies_cms.csv` keeps only the columns used.
- **Visit mix:** MedPAC, March 2026 Report to the Congress, chapter 8.
- **Assumptions,** labeled as such on the page: all patients per Medicare fee-for-service patient (default 2.0) and visits per clinician per week (default 25).
- **Invented:** the weekly charting numbers. No vendor's usage data is public, so a seeded simulation stands in to exercise the adoption check.
- The 50 test deals sit in a sandbox HubSpot account. The agencies are public CMS listings, not customers of anyone.

## Run it yourself

Python 3.12. The plans, checks and page rebuild without keys:

```
pip install -r requirements.txt
python scripts/assemble.py
python scripts/build_page.py
python -m pytest -q tests
```

With keys:

```
ANTHROPIC_API_KEY=... python scripts/draft.py --runs 1     # drafts into runs/
HUBSPOT_TOKEN=... python scripts/autopilot.py ping           # read-only check
HUBSPOT_TOKEN=... python scripts/autopilot.py seed           # 50 test deals, once
HUBSPOT_TOKEN=... python scripts/autopilot.py run --pass 1
```

The HubSpot key is a service key with these scopes: `crm.objects.companies.read/write`, `crm.objects.deals.read/write`, `crm.objects.contacts.read/write`, `tickets`, and the task and note scopes. The same commands run as GitHub Actions (`draft.yml`, `autopilot.yml`).

## What it does not do

- The clinician count is an estimate from Medicare volume in full-time equivalents. Per-diem staff mean more people to train; the roster at kickoff replaces the estimate.
- It drafts emails for a person to send. It never sends anything.
- The weekly charting numbers are invented.
