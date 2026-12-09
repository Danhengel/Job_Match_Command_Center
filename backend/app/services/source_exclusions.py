"""Owner preference: exclude LinkedIn-published opportunities, retain history."""
import re
from urllib.parse import urlsplit

def linkedin_opportunity(source="", url=""):
    if re.search(r"\blinkedin\b",str(source or "").lower()):
        return True
    try:
        host=(urlsplit(str(url or "")).hostname or "").lower().rstrip(".")
        return host=="linkedin.com" or host.endswith(".linkedin.com") or host=="lnkd.in" or host.endswith(".lnkd.in")
    except ValueError:
        return False

def linkedin_row(row):
    return linkedin_opportunity(row.get("source"),row.get("url"))
