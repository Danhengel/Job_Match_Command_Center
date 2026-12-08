"""Read-only public Workday career-site connector for catalogued employers.

The tenant and site must be in the checked-in employer catalog. Requests stay
on that tenant's HTTPS CXS endpoint, never follow redirects or use credentials.
Search pagination is bounded per query to respect provider limits; report a
partial result as a provider failure rather than silently truncating.
"""
import re
from urllib.parse import quote
import requests
from bs4 import BeautifulSoup
from app.services.job_sources import employer_catalog, stable_key, cached

SEARCH_TERMS = ("commercial lending", "loan operations", "loan administration",
                "construction finance", "commercial real estate", "credit risk",
                "portfolio management", "banking transformation", "asset management")
PAGE_SIZE = 20
MAX_OFFSET = 1000
MAX_BYTES = 4_000_000
HOST_PATTERN = re.compile(r"([a-z0-9-]+)\.wd[0-9]+\.myworkdayjobs\.com")
SITE_PATTERN = re.compile(r"[A-Za-z0-9_-]+")
PATH_PATTERN = re.compile(r"/job/[A-Za-z0-9_./%~+-]+")
FINANCE_TITLE = re.compile(r"\b(loan|lending|credit|banking|portfolio|mortgage|real estate|construction|asset|risk|finance|financial|underwriting|servicing|workout|funding|transformation)\b", re.I)
SENIOR_TITLE = re.compile(r"\b(manager|director|head|chief|president|vp|avp|lead|principal|senior|sr)\b", re.I)

def _board(board):
    entry = next((item for item in employer_catalog().get("workday", []) if item.get("board") == board), None)
    if not entry:
        raise ValueError("Workday board must be in employer catalog")
    host, sep, site = board.partition("/")
    match = HOST_PATTERN.fullmatch(host)
    if not sep or not match or not SITE_PATTERN.fullmatch(site):
        raise ValueError("Invalid catalog Workday board")
    return entry["name"], host, match.group(1), site

def _json(session, method, url, payload=None):
    with session.request(method, url, json=payload, timeout=(8, 20),
                         allow_redirects=False, stream=True,
                         headers={"Accept":"application/json","User-Agent":"CareerNavIQ/1.0"}) as response:
        if 300 <= response.status_code < 400:
            raise ValueError("Workday redirect was not followed")
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise ValueError("Workday response exceeds safe size")
        import json
        result = json.loads(data)
        if not isinstance(result, dict):
            raise ValueError("Unexpected Workday response")
        return result

def _valid_path(path):
    return isinstance(path,str) and PATH_PATTERN.fullmatch(path) and not any(p in (".","..") for p in path.split("/")) and not re.search(r"%2e|%2f|%5c", path, re.I)

def workday(board):
    company, host, tenant, site = _board(board)
    def load():
        root = f"https://{host}/wday/cxs/{tenant}/{site}"
        postings = {}
        successful_queries = 0
        with requests.Session() as session:
            session.trust_env = False
            for query in SEARCH_TERMS:
                offset = 0
                while offset < MAX_OFFSET:
                    data = _json(session, "POST", root+"/jobs",
                                 {"appliedFacets": {}, "limit": PAGE_SIZE, "offset": offset, "searchText": query})
                    jobs = data.get("jobPostings", [])
                    if not isinstance(jobs,list):
                        raise ValueError("Unexpected Workday postings")
                    successful_queries += 1
                    for item in jobs:
                        path = item.get("externalPath","")
                        title = item.get("title","")
                        if _valid_path(path) and FINANCE_TITLE.search(title) and SENIOR_TITLE.search(title):
                            postings[path] = item
                    offset += len(jobs)
                    if not jobs or len(jobs) < PAGE_SIZE or offset >= int(data.get("total") or 0):
                        break
                else:
                    # Workday search window is finite. Return an explicit failure
                    # rather than reporting exhaustive coverage when exceeded.
                    raise ValueError("Workday query exceeded supported pagination window")
            rows=[]
            for path,item in postings.items():
                data = _json(session, "GET", root + path)
                info = data.get("jobPostingInfo",{})
                if not isinstance(info,dict) or not info.get("jobDescription"):
                    continue
                location = str(info.get("location") or item.get("locationsText") or "")
                extra = info.get("additionalLocations") or []
                if isinstance(extra,list):
                    location = "; ".join(dict.fromkeys([location,*(str(v) for v in extra if isinstance(v,str))])).strip("; ")
                description = BeautifulSoup(str(info.get("jobDescription","")), "html.parser").get_text(" ",strip=True)
                remote = bool(re.search(r"\bremote\b", location,re.I))
                title = str(info.get("title") or item.get("title") or "")
                url = f"https://{host}/en-US/{site}{path}"
                rows.append({"provider_key":stable_key("Workday",company,title,url),
                    "title":title,"company":company,"location":location,"description":description,
                    "url":url,"source":"Workday","posted_at":str(info.get("startDate") or item.get("postedOn") or ""),
                    "salary":"","employment_type":str(info.get("timeType") or ""),"remote":remote})
            return rows
    return cached("jobs:workday:v1:"+board,load,43200)
