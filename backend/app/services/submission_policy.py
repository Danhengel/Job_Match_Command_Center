import hashlib
import json
from urllib.parse import urlsplit
import ipaddress

def digest(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()

def safe_employer_link(url):
    # Browser navigation only, never server fetch. Refuse credentials,
    # non-HTTPS, local addresses, IP literals and unusual ports.
    try:
        p=urlsplit(url or "")
        host=(p.hostname or "").lower().rstrip(".")
        if p.scheme != "https" or not host or p.username or p.password or p.port not in (None,443):
            return False
        if "." not in host or host.endswith((".local",".internal",".localhost",".test",".invalid")):
            return False
        try:
            ipaddress.ip_address(host)
            return False
        except ValueError:
            pass
        return not any(ord(c)<33 or c=="\\" for c in url)
    except (ValueError, TypeError):
        return False

def review_blocker(*, status, active, freshness, floor, salary, approved, url):
    if status != "wishlist": return "Application is already tracked beyond the review stage"
    if not active or freshness in {"closed","stale","expired","invalid_url"}: return "Opening is closed or stale"
    if not floor or salary < floor: return "Confirmed base salary must meet the configured floor"
    if not approved: return "Review and confirm the resume, job location, live opening, and salary first"
    if not safe_employer_link(url): return "A valid HTTPS employer link is required"
    return ""
