import pytest
from app.services.ai_resume import validate_selection, DraftError, source_lines

SOURCE = ["Candidate", "Employer | 2020–2025", "- First accomplishment", "- Second accomplishment", "Education", "Degree"]

def test_prioritization_keeps_all_claims():
    assert validate_selection(SOURCE, {"line_order":[0,1,3,2,4,5]}).splitlines() == [SOURCE[i] for i in [0,1,3,2,4,5]]

@pytest.mark.parametrize("order", [[0,1,2,2,4,5],[0,1,3,2,5,4],[0,2,3,1,4,5],[0,1,3,2,4],[False,1,2,3,4,5]])
def test_invalid_orders_rejected(order):
    with pytest.raises(DraftError):
        validate_selection(SOURCE, {"line_order":order})

def test_source_extraction():
    assert source_lines(" Name \n\n - Work \n") == ["Name","- Work"]


def test_local_draft_preserves_lines_and_last_wrapped_bullet():
    from app.services.ai_resume import local_resume_draft
    text = "Candidate\nEmployer 2020–2025\n- General operations\n- Commercial lending portfolio\n- Managed staff\ncontinuation of staff bullet\nEducation"
    result = local_resume_draft(text, "Commercial lending", "portfolio management")
    assert result.splitlines() == ["Candidate", "Employer 2020–2025", "- Commercial lending portfolio", "- General operations", "- Managed staff", "continuation of staff bullet", "Education"]
    assert sorted(source_lines(text)) == sorted(source_lines(result))

def test_local_draft_does_not_need_api_key(monkeypatch):
    from app.services.ai_resume import local_resume_draft
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert local_resume_draft("Name\nExperience", "Director", "") == "Name\nExperience"


def test_batch_candidate_salary_and_location():
    from types import SimpleNamespace
    from app.api.routes.career_assistant import batch_candidate
    profile = SimpleNamespace(salary_min=120000, home_location="Tampa, FL", remote_preferred=True)
    match = SimpleNamespace(score=85)
    job = SimpleNamespace(active=True, verification_status="unverified", location="Tampa, FL",
                          remote=False, salary="$140,000 annual", url="https://jobs.example.com/role")
    assert batch_candidate(job, match, profile)
    job.salary = "$100,000 annual"
    assert not batch_candidate(job, match, profile)
    job.salary = ""
    assert batch_candidate(job, match, profile)
    job.location = "Chicago, IL"
    assert not batch_candidate(job, match, profile)
    job.remote = True
    assert batch_candidate(job, match, profile)
    job.verification_status = "closed"
    assert not batch_candidate(job, match, profile)
