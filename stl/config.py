"""Every number the sizing uses, with where it comes from. Change one here and the plans, tests and page follow."""

# CMS Care Compare, Home Health Care Agencies (October 2026 file).
CMS_FILE = "https://data.cms.gov/provider-data/sites/default/files/resources/92900270a41131976715718c15738673_1791237945/HH_Provider_Oct2026.csv"

# CMS "Measure Date Range" file: the episode count behind the Medicare spending measure covers
# 2023-01-01 to 2024-12-31, so it is two years of Medicare fee-for-service episodes.
EPISODE_YEARS = 2

# National rates from the CMS "Home Health Care - National Data" file (October 2026).
NATIONAL_TIMELY_START = 96.59  # % of admissions where care began on time
NATIONAL_INFO_TO_PROVIDER = 81.90  # % transfer of health information to the next provider
NATIONAL_MEDIAN_STARS = 3.0

# MedPAC, March 2026 report, chapter 8, table 8-4 (2024 data): in-person visits per 30-day period.
VISITS_PER_PERIOD = 8.4
NURSING_VISITS_PER_PERIOD = 4.1
THERAPY_VISITS_PER_PERIOD = 3.8  # PT, OT and speech together
# MedPAC table 8-2: 30-day periods per home health user.
PERIODS_PER_USER = 3.1

# Assumptions, not sourced. The page lets a visitor change the first two.
BEYOND_FFS = 2.0  # total patients for every Medicare fee-for-service patient (Medicare Advantage and other payers)
VISITS_PER_CLINICIAN_WEEK = 25  # in-person visits one full-time clinician makes in a week
TRAINING_GROUP = 10  # clinicians per live training session
SESSIONS_PER_DAY = 2  # live sessions the implementation team runs on a training day

# Calendar, in business days after the contract is signed.
KICKOFF_DAY = 2
ACCESS_DUE_DAY = 5  # EMR access granted and clinician roster in hand
FIRST_TRAINING_DAY = 6
TARGET_LIVE_DAY = 10  # 14 calendar days
ADOPTION_CHECK_DAY = 30
VALUE_REVIEW_DAY = 45

# Adoption check, run each week after go-live.
STALL_SHARE = 0.60  # a discipline is stalled when under 60% of its clinicians charted that week
WEEKS_TRACKED = 4
