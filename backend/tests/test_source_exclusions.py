
from app.services.source_exclusions import linkedin_opportunity, linkedin_row
from app.services import job_sources, job_quality, jobspipe_source

def test_linkedin_source_and_destination():
    for source,url in [("LinkedIn","https://example.com/job"),("JobsPipe / LinkedIn","https://example.com/job"),("Indeed","https://www.linkedin.com/jobs/view/123"),("JSearch","https://lnkd.in/example")]:
        assert linkedin_opportunity(source,url)
    for source,url in [("Indeed","https://indeed.com/jobs/123"),("Greenhouse","https://job-boards.greenhouse.io/linkedin/jobs/123"),("Workday","https://notlinkedin.com/job")]:
        assert not linkedin_opportunity(source,url)

def test_direct_employer_survives_duplicate():
    row={"title":"Director","company":"Employer","location":"Tampa","source":"LinkedIn","url":"https://linkedin.com/jobs/123","description":"x"*10000}
    direct={**row,"source":"Greenhouse","url":"https://job-boards.greenhouse.io/employer/jobs/123","description":"Direct listing"}
    assert job_sources.dedupe([row,direct])==[direct]
    assert job_quality.dedupe_rows([row,direct])==[direct]

def test_explicit_linkedin_query_disabled(monkeypatch):
    monkeypatch.setattr(jobspipe_source,"configured",lambda:True)
    assert jobspipe_source.jobs("Director",sources=["linkedin"])==[]
