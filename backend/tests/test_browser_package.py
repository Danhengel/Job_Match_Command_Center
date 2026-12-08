from app.api.routes.submissions import browser_job_key

def test_browser_package_job_binding():
    assert browser_job_key("https://jobs.lever.co/example/12345678-1234-1234-1234-123456789abc/apply?source=x") == "jobs.lever.co/example/12345678-1234-1234-1234-123456789abc"
    assert browser_job_key("https://job-boards.greenhouse.io/example/jobs/123?source=x") == "job-boards.greenhouse.io/example/jobs/123"
    for url in ["https://jobs.lever.co.evil.org/example/12345678-1234-1234-1234-123456789abc","https://job-boards.greenhouse.io/example/jobs/123/other","https://x@job-boards.greenhouse.io/example/jobs/123","http://job-boards.greenhouse.io/example/jobs/123","https://job-boards.greenhouse.io:444/example/jobs/123"]:
        assert browser_job_key(url) is None

def test_workday_browser_binding():
    base="https://example.wd5.myworkdayjobs.com"
    job="/External/job/Tampa/Loan-Operations-Director_R1234"
    key="example.wd5.myworkdayjobs.com"+job
    for path in ["/en-US"+job,job+"/apply","/en-US"+job+"/apply/applyManually","/en-US"+job+"/apply/autofillWithResume"]:
        assert browser_job_key(base+path)==key
    for url in [base+"/en-US/External/login",base+"/en-US/External/candidateHome",base+job+"/apply/unknown",base+"/External/job/Tampa/NoRequisition",base+"/External/job/%2e%2e/Title_R1",base+".evil.org"+job]:
        assert browser_job_key(url) is None

def test_shared_platform_fixtures():
    import json
    from pathlib import Path
    cases=json.loads((Path(__file__).resolve().parents[2]/"browser-assistant"/"platform-fixtures.json").read_text())
    for url,key,_ in cases:
        assert browser_job_key(url)==key,url
