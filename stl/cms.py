"""Read the CMS Care Compare home health file into small agency records."""

import csv
from pathlib import Path

COLS = {
    "ccn": "CMS Certification Number (CCN)",
    "name": "Provider Name",
    "city": "City/Town",
    "state": "State",
    "zip": "ZIP Code",
    "phone": "Telephone Number",
    "ownership": "Type of Ownership",
    "certified": "Certification Date",
    "stars": "Quality of patient care star rating",
    "timely": "How often the home health team began their patients' care in a timely manner",
    "info_provider": "Transfer of Health Information to the Provider",
    "episodes": "No. of episodes to calc how much Medicare spends per episode of care at agency, compared to spending at all agencies (national)",
}
SERVICES = {
    "nursing": "Offers Nursing Care Services",
    "pt": "Offers Physical Therapy Services",
    "ot": "Offers Occupational Therapy Services",
    "speech": "Offers Speech Pathology Services",
    "social": "Offers Medical Social Services",
    "aide": "Offers Home Health Aide Services",
}


def _num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def _year(d):
    try:
        return int(d[-4:])
    except (TypeError, ValueError):
        return None


def record(row):
    r = {k: (row.get(v) or "").strip() for k, v in COLS.items()}
    for k in ("stars", "timely", "info_provider", "episodes"):
        r[k] = _num(r[k])
    r["certified"] = _year(r["certified"])
    r["ownership"] = r["ownership"] if r["ownership"] not in ("", "-") else None
    r["services"] = [k for k, v in SERVICES.items() if row.get(v) == "Yes"]
    return r


def load(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return [record(row) for row in csv.DictReader(f)]


TRIM = list(COLS.values()) + list(SERVICES.values())


def trim(src, dst):
    """Keep only the columns the build reads, so the repo carries a 2 MB file instead of 12 MB."""
    with Path(src).open(encoding="utf-8-sig", newline="") as f, Path(dst).open("w", encoding="utf-8", newline="") as g:
        rd = csv.DictReader(f)
        w = csv.DictWriter(g, fieldnames=TRIM, extrasaction="ignore")
        w.writeheader()
        for row in rd:
            w.writerow(row)
