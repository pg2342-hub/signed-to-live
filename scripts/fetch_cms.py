"""Download the CMS Care Compare home health file and keep the columns the build reads."""

import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stl import cms, config  # noqa: E402

raw = Path("/tmp/HH_Provider.csv")
urllib.request.urlretrieve(config.CMS_FILE, raw)
cms.trim(raw, "data/agencies_cms.csv")
print("wrote data/agencies_cms.csv")
