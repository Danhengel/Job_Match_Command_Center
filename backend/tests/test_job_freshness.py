import pytest

from app.services.job_freshness import classify_job_response, verify_job_url
from app.services import job_freshness


@pytest.mark.parametrize(
    ("status_code", "text", "expected"),
    [
        (404, "", "closed"),
        (410, "", "closed"),
        (403, "", "inaccessible"),
        (429, "", "inaccessible"),
        (503, "", "unknown"),
        (200, "This job is no longer available.", "closed"),
        (200, "The position has been filled with another applicant.", "closed"),
        (200, "Applications are closed for this requisition.", "closed"),
        (200, "This posting is no longer active.", "closed"),
        (200, "Apply now for this open role.", "unknown"),
    ],
)
def test_classify_job_response(status_code, text, expected):
    status, _reason = classify_job_response(status_code, text)
    assert status == expected


def test_verify_job_url_rejects_private_network_targets(monkeypatch):
    monkeypatch.setattr(job_freshness.settings, "environment", "development")
    result = verify_job_url("http://127.0.0.1/jobs/123")
    assert result["status"] == "invalid_url"


def test_staging_never_fetches_arbitrary_job_urls(monkeypatch):
    monkeypatch.setattr(job_freshness.settings, "environment", "staging")
    def forbidden(*args, **kwargs):
        pytest.fail("Network access must not occur")
    monkeypatch.setattr(job_freshness.requests, "get", forbidden)
    assert verify_job_url("https://example.com/jobs/123")["status"] == "unknown"
