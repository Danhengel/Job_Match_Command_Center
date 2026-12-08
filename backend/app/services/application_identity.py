"""Conservative duplicate checks across discovery providers; no network access."""
from urllib.parse import urlsplit, parse_qsl, urlencode
from app.services.job_quality import normalize_company, normalize_title, normalize_location
from app.services.submission_policy import safe_employer_link
from app.services.ats_application import greenhouse_target

_TRACKING = {"source", "ref", "referrer", "fbclid", "gclid", "gh_src", "lever-source"}

def canonical_job_url(url):
    if not safe_employer_link(url):
        return None
    p = urlsplit(url)
    target = greenhouse_target(url)
    if target:
        return ("greenhouse", target[0].lower(), target[1])
    query = tuple(sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                         if not k.lower().startswith("utm_") and k.lower() not in _TRACKING))
    return ("url", p.hostname.lower().rstrip("."), p.path.rstrip("/") or "/", query, p.fragment)

def _identity(job):
    return (normalize_company(job.company), normalize_title(job.title),
            normalize_location(job.location))

def duplicate_reason(job, other):
    """Only block exact listing matches; uncertain cross-source matches need review."""
    a, b = canonical_job_url(job.url), canonical_job_url(other.url)
    if a and b and a == b and a[0] == "greenhouse":
        return "Same employer requisition is already approved or tracked."
    left, right = _identity(job), _identity(other)
    if a and b and a == b and left[:2] == right[:2] and all(left[:2]):
        return "Same employer listing is already approved or tracked."
    if a and b and a[0] == b[0] == "greenhouse" and a != b:
        return ""
    if left == right and all(left[:2]) and left[2] != "unknown":
        return "Possible duplicate: same company, title and location; review the existing application before proceeding."
    return ""
