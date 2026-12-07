from app.services.ats_application import provider_for, greenhouse_target, parse_questions

def test_target_is_fixed_host():
    assert greenhouse_target("https://job-boards.greenhouse.io/example/jobs/123")==("example","123")
    for url in ["https://job-boards.greenhouse.io.evil.com/example/jobs/123","https://boards.greenhouse.io:444/example/jobs/123","https://boards.greenhouse.io/../jobs/123","https://x@boards.greenhouse.io/example/jobs/123"]:
        assert greenhouse_target(url) is None

def test_providers():
    assert provider_for("https://company.wd5.myworkdayjobs.com/job/123")=="Workday"
    assert provider_for("https://jobs.lever.co/company/123")=="Lever"
    assert provider_for("https://jobs.lever.co.evil.com")=="Other"

def test_questions_are_plain_text():
    result=parse_questions({"questions":[{"label":"<b>Question</b>","required":True,"fields":[{"type":"select","values":[{"label":"Yes"}]}]}]})
    assert result==[{"label":"Question","required":True,"field_types":["select"],"options":["Yes"]}]
