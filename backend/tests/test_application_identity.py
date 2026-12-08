from types import SimpleNamespace
from app.services.application_identity import canonical_job_url, duplicate_reason

def job(url, title="Senior Manager", location="Tampa, FL", company="Example Inc."):
    return SimpleNamespace(url=url, title=title, location=location, company=company)

def test_tracking_urls_and_greenhouse_aliases():
    assert canonical_job_url("https://boards.greenhouse.io/example/jobs/123?utm_source=x") == canonical_job_url("https://job-boards.greenhouse.io/example/jobs/123")
    assert canonical_job_url("https://jobs.example.com/post?id=1&utm_campaign=a") == canonical_job_url("https://jobs.example.com/post?id=1")
    assert canonical_job_url("https://jobs.example.com/post?id=1") != canonical_job_url("https://jobs.example.com/post?id=2")
    assert canonical_job_url("http://jobs.example.com/post") is None

def test_duplicate_and_distinct_requisitions():
    a = job("https://boards.greenhouse.io/example/jobs/123")
    assert duplicate_reason(a, job("https://job-boards.greenhouse.io/example/jobs/123"))
    assert not duplicate_reason(a, job("https://job-boards.greenhouse.io/example/jobs/456"))
    assert "Possible duplicate" in duplicate_reason(a, job("https://jobs.example.com/post/123", title="Sr Manager", location="Tampa, Florida", company="Example"))
    assert not duplicate_reason(a, job("https://jobs.example.com/post/123", location="Miami, FL"))
