from __future__ import annotations

import hashlib
import logging
import os

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from app.services.source_exclusions import linkedin_opportunity, linkedin_row
from app.services.cache_service import get_json, set_json


TIMEOUT = 30
BASE_URL = "https://api.jobspipe.dev"
HEADERS = {
    "User-Agent": "CareerNavIQ/1.0 (+https://careernaviq.com)",
    "Accept": "application/json",
    "Content-Type": "application/json",
}
MAJOR_BOARD_SOURCES = {
    "indeed": "Indeed",
    "glassdoor": "Glassdoor",
    "ziprecruiter": "ZipRecruiter",
    "usajobs": "USAJOBS",
    "ycombinator": "Y Combinator Jobs",
}
# Query these large and specialist publishers as one source group so searches gain
# breadth without multiplying API usage by one request per board.
EXPANDED_BOARD_SOURCES = {
    "monster": "Monster",
    "careerbuilder": "CareerBuilder",
    "dice": "Dice",
    "simplyhired": "SimplyHired",
    "wellfound": "Wellfound",
    "builtin": "Built In",
    "themuse": "The Muse",
    "efinancialcareers": "eFinancialCareers",
    "governmentjobs": "GovernmentJobs",
    "jooble": "Jooble",
    "adzuna": "Adzuna",
    "careeronestop": "CareerOneStop / NLx",
    "flexjobs": "FlexJobs",
    "theladders": "Ladders",
    "idealist": "Idealist",
    "higheredjobs": "HigherEdJobs",
    "joinhandshake": "Handshake",
    "weworkremotely": "We Work Remotely",
    "remote-co": "Remote.co",
    "talent": "Talent.com",
    "careerjet": "Careerjet",
}
CORE_ATS_COVERAGE = [
    "Workday",
    "Greenhouse",
    "Lever",
    "Ashby",
    "SmartRecruiters",
    "iCIMS",
    "Workable",
    "BambooHR",
    "Paycom",
    "Paylocity",
    "SAP SuccessFactors",
    "Jobvite",
    "Taleo",
    "Oracle Recruiting Cloud",
    "Dayforce",
    "Cornerstone",
    "Rippling",
    "Teamtailor",
    "Personio",
    "Breezy HR",
    "JazzHR",
]
SPECIALTY_DISCOVERY_TARGETS = [
    "Monster",
    "CareerBuilder",
    "Dice",
    "SimplyHired",
    "Wellfound",
    "Built In",
    "The Muse",
    "eFinancialCareers",
    "GovernmentJobs",
    "Jooble",
    "Adzuna",
    "CareerOneStop / NLx",
    "FlexJobs",
    "Ladders",
    "Idealist",
    "HigherEdJobs",
    "Handshake",
    "We Work Remotely",
    "Remote.co",
    "Talent.com",
    "Careerjet",
]


def configured() -> bool:
    return bool(os.getenv("JOBSPIPE_API_KEY", "").strip())


def stable_key(source: str, company: str, title: str, url: str) -> str:
    return hashlib.sha256(
        f"JobsPipe|{source}|{company}|{title}|{url}".lower().encode()
    ).hexdigest()


def salary_text(minimum=None, maximum=None) -> str:
    if minimum in (None, "") and maximum in (None, ""):
        return ""

    def money(value):
        try:
            return f"${float(value):,.0f}"
        except (TypeError, ValueError):
            return str(value or "")

    if minimum not in (None, "") and maximum not in (None, ""):
        return f"{money(minimum)} - {money(maximum)} / year"
    return f"{money(minimum if minimum not in (None, '') else maximum)} / year"


def remote_only(location: str) -> bool | None:
    normalized = (location or "").strip().lower()
    if normalized in {"remote", "remote only", "fully remote"}:
        return True
    return None


def normalize_titles(query: str | list[str]) -> list[str]:
    values = [query] if isinstance(query, str) else list(query or [])
    return list(
        dict.fromkeys(
            str(value or "").strip()
            for value in values
            if str(value or "").strip()
        )
    )[:60]


def normalize_location(value) -> tuple[str, bool]:
    if isinstance(value, dict):
        text = ", ".join(
            str(value.get(key) or "").strip()
            for key in ("city", "region", "country")
            if str(value.get(key) or "").strip()
        )
        return text, bool(value.get("remote"))
    text = str(value or "").strip()
    return text, "remote" in text.lower()


def source_label(value: str) -> str:
    normalized = (value or "").strip().lower()
    if normalized in MAJOR_BOARD_SOURCES:
        return MAJOR_BOARD_SOURCES[normalized]
    if normalized in EXPANDED_BOARD_SOURCES:
        return EXPANDED_BOARD_SOURCES[normalized]
    if not normalized:
        return "JobsPipe"
    return normalized.replace("-", " ").replace("_", " ").title()


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
)
def post_json(payload: dict) -> dict:
    api_key = os.getenv("JOBSPIPE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("JobsPipe requires JOBSPIPE_API_KEY.")

    headers = dict(HEADERS)
    headers["Authorization"] = f"Bearer {api_key}"
    response = requests.post(
        f"{BASE_URL}/v1/jobs/search",
        json=payload,
        headers=headers,
        timeout=TIMEOUT,
        allow_redirects=False,
    )
    if 300 <= response.status_code < 400:
        raise ValueError("Provider redirected; request not followed")
    response.raise_for_status()
    return response.json()


def cached(key: str, loader, ttl: int = 3600):
    hit = get_json(key)
    if hit is not None:
        return hit
    data = loader()
    set_json(key, data, ttl)
    return data


def jobs(
    query: str | list[str],
    location: str = "",
    sources: list[str] | tuple[str, ...] | None = None,
    limit: int = 25,
    paginate: bool = False,
    companies: list[str] | None = None,
) -> list[dict]:
    if not configured():
        raise RuntimeError("JobsPipe requires JOBSPIPE_API_KEY.")

    titles = normalize_titles(query)
    if not titles:
        return []

    normalized_sources = [
        str(value or "").strip().lower()
        for value in (sources or [])
        if str(value or "").strip()
    ]
    normalized_sources=[s for s in normalized_sources if not linkedin_opportunity(s)]
    if sources and not normalized_sources:
        return []
    result_limit = max(1, min(int(limit or 25), 100))
    only_remote = remote_only(location)
    company_names = list(dict.fromkeys(n.strip() for n in (companies or []) if isinstance(n,str) and n.strip()))
    if companies is not None and not company_names:
        return []
    if len(company_names)>50:
        raise ValueError('JobsPipe exact company filter accepts at most 50 names')

    def load():
        payload = {
            "job_title_or": titles,
            "job_country_code_or": ["US"],
            "posted_at_max_age_days": 30,
            "limit": result_limit,
            "status": "active",
        }
        if company_names:
            payload["company_name_exact_or"] = company_names
        if normalized_sources:
            payload["source_or"] = normalized_sources
        if only_remote is True:
            payload["remote"] = True
        elif "tampa" in (location or "").lower():
            from app.services.search_scope import TAMPA_MARKET
            payload["job_location_or"] = list(TAMPA_MARKET)
            payload["region_or"] = ["US-FL"]
            payload["remote"] = False

        items = []
        cursor = None
        seen_cursors = set()
        max_pages = max(1, min(1000, int(os.getenv("JOBSPIPE_MAX_PAGES_PER_QUERY", "40")))) if paginate else 1
        log = logging.getLogger("uvicorn.error")
        for _ in range(max_pages):
            page = dict(payload)
            if cursor:
                page["cursor"] = cursor
            try:
                data = post_json(page)
            except Exception:
                if not items:
                    raise
                log.warning("JobsPipe %s: partial results; provider stopped pagination", ",".join(normalized_sources))
                break
            batch = data.get("data", [])
            if not isinstance(batch, list):
                raise ValueError("Unexpected JobsPipe response")
            items.extend(batch)
            meta = data.get("metadata") or {}
            cursor = meta.get("next_cursor")
            if not paginate or not cursor:
                break
            if cursor in seen_cursors or meta.get("credits_remaining") == 0:
                log.warning("JobsPipe %s: partial results; repeated cursor or credit quota exhausted", ",".join(normalized_sources))
                break
            seen_cursors.add(cursor)
        else:
            if cursor:
                log.warning("JobsPipe %s: partial results; configured page budget reached", ",".join(normalized_sources))
        rows: list[dict] = []

        for item in items:
            title = str(item.get("job_title") or item.get("title") or "").strip()
            company = str(item.get("company") or "").strip()
            url = str(
                item.get("final_url")
                or item.get("apply_url")
                or item.get("url")
                or ""
            ).strip()
            if not title or not url:
                continue

            providers = [str(s.get("provider") or "").strip().lower()
                         for s in (item.get("sources") or []) if isinstance(s,dict)]
            primary_source = str(item.get("source") or "").strip().lower()
            collector_source = next((s for s in normalized_sources if s in providers or s == primary_source),
                                    primary_source or next(iter(providers), "jobspipe"))
            if normalized_sources and collector_source not in normalized_sources:
                continue
            if linkedin_opportunity(collector_source,url) or linkedin_opportunity(primary_source):
                continue
            display_source = source_label(collector_source)
            technologies = item.get("technology_slugs") or []
            if not isinstance(technologies, list):
                technologies = []
            seniority = str(item.get("seniority") or "").strip()
            raw_description = str(
                item.get("description")
                or item.get("job_description")
                or ""
            ).strip()
            description = raw_description or " ".join(
                part
                for part in [
                    title,
                    seniority,
                    " ".join(str(value) for value in technologies),
                ]
                if part
            )

            job_location, location_remote = normalize_location(item.get("location"))
            if isinstance(item.get("location"), str):
                job_location = ", ".join(dict.fromkeys(p for p in [job_location, str(item.get("state_code") or ""), str(item.get("country_code") or "")] if p))
            salary = item.get("salary") or {}
            if isinstance(salary, dict):
                minimum = salary.get("min")
                maximum = salary.get("max")
            else:
                minimum = maximum = None
            minimum = item.get("min_annual_salary_usd", minimum)
            maximum = item.get("max_annual_salary_usd", maximum)

            rows.append(
                {
                    "provider_key": stable_key(
                        collector_source,
                        company,
                        title,
                        url,
                    ),
                    "title": title,
                    "company": company,
                    "location": job_location,
                    "description": description,
                    "url": url,
                    "source": display_source,
                    "posted_at": str(
                        item.get("date_posted")
                        or item.get("posted_at")
                        or ""
                    ).strip(),
                    "salary": salary_text(minimum, maximum),
                    "employment_type": str(
                        item.get("employment_type")
                        or item.get("job_employment_type")
                        or ""
                    ).strip(),
                    "remote": bool(item.get("remote", False)) or location_remote,
                }
            )
        return rows

    cache_location = (location or "").strip().lower() or "any"
    cache_sources = ",".join(normalized_sources) or "all"
    cache_titles = "|".join(value.lower() for value in titles)
    company_key=hashlib.sha256("\n".join(company_names).encode()).hexdigest() if company_names else "all"
    return [row for row in cached(
        f"jobs:jobspipe:v6:{cache_sources}:{result_limit}:{paginate}:{cache_titles}:{cache_location}:{company_key}",
        load,
        3600,
    ) if not linkedin_row(row)]
