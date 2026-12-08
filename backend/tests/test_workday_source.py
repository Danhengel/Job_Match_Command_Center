import pytest
from app.services import workday_source

def test_workday_catalog_validation():
    name, host, tenant, site = workday_source._board("raymondjames.wd1.myworkdayjobs.com/RaymondJamesCareers")
    assert name == "Raymond James"
    assert tenant == "raymondjames"
    with pytest.raises(ValueError):
        workday_source._board("example.com/not-approved")

@pytest.mark.parametrize("path", ["https://example.com/job/a", "/job/../secret", "/job/%2e%2e/secret", "/job/foo?redirect=1", "//job/foo"])
def test_workday_paths_reject_invalid(path):
    assert not workday_source._valid_path(path)

def test_workday_valid_path():
    assert workday_source._valid_path("/job/Tampa-FL/Director-Loan-Operations_R123")
