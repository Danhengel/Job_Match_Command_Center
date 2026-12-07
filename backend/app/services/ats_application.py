"""Read-only public ATS discovery. Never transmits applicant data."""
import re
from urllib.parse import urlsplit
import httpx
from bs4 import BeautifulSoup

HOSTS = {
 "Greenhouse": ("boards.greenhouse.io","job-boards.greenhouse.io","boards-api.greenhouse.io","job-boards.eu.greenhouse.io"),
 "Lever": ("jobs.lever.co","jobs.eu.lever.co"),
 "Ashby": ("jobs.ashbyhq.com",),
 "Workday": ("myworkdayjobs.com","workdayjobs.com"),
 "ADP": ("adp.com",),
 "iCIMS": ("icims.com",),
 "SmartRecruiters": ("smartrecruiters.com",),
 "Rippling": ("rippling.com",),
 "UKG": ("ukg.com","ultipro.com"),
 "Workable": ("workable.com",),
 "Dayforce": ("dayforcehcm.com",),
}

def provider_for(url):
    try:
        p=urlsplit(url or "")
        if p.scheme!="https" or p.username or p.password: return "Other"
        host=(p.hostname or "").lower()
        for name,hosts in HOSTS.items():
            if any(host==h or host.endswith("."+h) for h in hosts): return name
    except ValueError:
        pass
    return "Other"

def greenhouse_target(url):
    try:
        p=urlsplit(url or "")
        if p.scheme!="https" or p.username or p.password or p.port not in (None,443): return None
        if p.hostname not in ("boards.greenhouse.io","job-boards.greenhouse.io"): return None
        match=re.fullmatch(r"/([A-Za-z0-9_-]{1,100})/jobs/([0-9]{1,20})/?",p.path)
        return match.groups() if match else None
    except ValueError:
        return None

def clean_label(value):
    return BeautifulSoup(str(value or ""), "html.parser").get_text(" ",strip=True)[:500]

def parse_questions(data):
    result=[]
    raw=data.get("questions")
    if not isinstance(raw,list): return []
    for q in raw[:150]:
        if not isinstance(q,dict): continue
        fields=q.get("fields")
        if not isinstance(fields,list): fields=[]
        result.append({"label":clean_label(q.get("label")),"required":q.get("required") is True,
            "field_types":[str(f.get("type",""))[:50] for f in fields[:20] if isinstance(f,dict)],
            "options":[clean_label(v.get("label")) for f in fields[:20] if isinstance(f,dict) and isinstance(f.get("values"),list)
                       for v in f["values"][:100] if isinstance(v,dict)]})
    return result

def public_questions(url):
    target=greenhouse_target(url)
    if not target:
        return {"provider":provider_for(url),"state":"manual","questions":[]}
    board,job=target
    endpoint=f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job}"
    try:
        with httpx.Client(timeout=12,follow_redirects=False,trust_env=False) as client:
            with client.stream("GET",endpoint,params={"questions":"true"}) as response:
                response.raise_for_status()
                chunks=[]; size=0
                for chunk in response.iter_bytes():
                    size+=len(chunk)
                    if size>1500000: raise ValueError("Response too large")
                    chunks.append(chunk)
        import json
        data=json.loads(b"".join(chunks))
        if not isinstance(data,dict) or not isinstance(data.get("questions"),list):
            raise ValueError("Questions missing")
        return {"provider":"Greenhouse","state":"preview","questions":parse_questions(data)}
    except (httpx.HTTPError,ValueError,TypeError):
        return {"provider":"Greenhouse","state":"unavailable","questions":[]}
