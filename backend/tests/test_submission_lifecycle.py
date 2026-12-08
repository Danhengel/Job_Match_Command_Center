"""Synthetic integration coverage: never calls an employer or sends real data."""
import base64
import json
from datetime import datetime, timezone
from io import BytesIO

import pytest
from fastapi import HTTPException
from pypdf import PdfReader
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db.base import Base
from app.models.user import User
from app.models.profile import CareerProfile
from app.models.resume import Resume
from app.models.job import Job
from app.models.tailoring import TailoredResume
from app.models.application import Application
from app.models.submission import SubmissionReview
from app.models.screening import ScreeningAnswer
from app.api.routes.submissions import Approve, Receipt, approve, browser_package, get_review, receipt
from app.api.routes.tailoring import download_pdf

MASTER="Sample Candidate\nCommercial Lending Director\nLed loan operations and quality review.\nManaged portfolio reporting."

@pytest.fixture
def records():
    engine=create_engine("sqlite:///:memory:")
    models=[User,CareerProfile,Resume,Job,TailoredResume,Application,SubmissionReview,ScreeningAnswer]
    Base.metadata.create_all(engine,tables=[model.__table__ for model in models])
    with Session(engine) as db:
        user=User(email="candidate@example.test",full_name="Sample Candidate",password_hash="unused")
        other=User(email="other@example.test",full_name="Other Candidate",password_hash="unused")
        db.add_all([user,other]); db.flush()
        profile=CareerProfile(user_id=user.id,name="Sample",salary_min=120000,home_location="Tampa, FL")
        job=Job(provider_key="synthetic-001",title="Director",company="Example Employer",source="fixture",
                url="https://job-boards.greenhouse.io/example/jobs/123",salary="$130000",verification_status="open")
        db.add_all([profile,job]); db.flush()
        master=Resume(profile_id=profile.id,name="Master",original_filename="master.pdf",stored_filename="fixture.pdf",mime_type="application/pdf",file_size=100,extracted_text=MASTER,is_primary=True)
        db.add(master); db.flush()
        draft=TailoredResume(user_id=user.id,profile_id=profile.id,job_id=job.id,resume_id=master.id,
                             version_name="Local review | Example",tailored_text=MASTER)
        db.add(draft); db.flush()
        application=Application(user_id=user.id,profile_id=profile.id,job_id=job.id,tailoring_id=draft.id,status="wishlist")
        db.add_all([application,ScreeningAnswer(user_id=user.id,question_key="relocation",answer="No")]); db.commit()
        yield db,user,other,profile,job,master,draft,application
    engine.dispose()

def assert_conflict(call):
    with pytest.raises(HTTPException) as exc:
        call()
    assert exc.value.status_code==409

def test_complete_application_lifecycle(records):
    db,user,other,profile,job,master,draft,app=records
    assert get_review(app.id,user,db)["state"]=="needs_review"
    assert_conflict(lambda: browser_package(app.id,user,db))
    assert_conflict(lambda: approve(app.id,Approve(confirmed_base_salary=119999,reviewed=True),user,db))
    with pytest.raises(HTTPException) as exc:
        get_review(app.id,other,db)
    assert exc.value.status_code==404
    assert approve(app.id,Approve(confirmed_base_salary=130000,reviewed=True),user,db)=={"state":"ready","submitted":False}
    result=browser_package(app.id,user,db)
    package=json.loads(result.body)
    assert result.headers["cache-control"]=="no-store"
    assert package["application_id"]==app.id
    assert package["employer_url"]==job.url
    assert package["screening_answers"]==[{"label":"Willing to relocate?","answer":"No"}]
    assert set(package["contact"])=={"fullName","email"}
    assert datetime.fromisoformat(package["expires_at"])>datetime.now(timezone.utc)
    for raw in [base64.b64decode(package["resume_base64"]),download_pdf(draft.id,user,db).body]:
        text=" ".join(page.extract_text() for page in PdfReader(BytesIO(raw)).pages)
        for line in MASTER.splitlines():
            assert line in text
    assert app.status=="wishlist"
    assert_conflict(lambda: receipt(app.id,Receipt(confirmation_reference="Applicant-observed confirmation | application 999 | thank you for applying",submitted=True),user,db))
    result=receipt(app.id,Receipt(confirmation_reference="FIXTURE-RECEIPT-1",submitted=True),user,db)
    assert result=={"state":"user_confirmed","verified_by_employer":False}
    assert app.status=="applied" and app.applied_at and app.next_action_at
    assert (app.next_action_at-app.applied_at).days==7
    assert receipt(app.id,Receipt(confirmation_reference="FIXTURE-RECEIPT-2",submitted=True),user,db)==result
    assert get_review(app.id,user,db)["confirmation_reference"]=="FIXTURE-RECEIPT-1"
    assert_conflict(lambda: browser_package(app.id,user,db))

def test_changed_resume_or_job_invalidates_approval(records):
    db,user,other,profile,job,master,draft,app=records
    approve(app.id,Approve(confirmed_base_salary=130000,reviewed=True),user,db)
    job.description="Changed posting"; db.commit()
    assert get_review(app.id,user,db)["state"]=="needs_review"
    assert_conflict(lambda: browser_package(app.id,user,db))
    approve(app.id,Approve(confirmed_base_salary=130000,reviewed=True),user,db)
    master.extracted_text+="\nAdditional approved evidence."; db.commit()
    assert get_review(app.id,user,db)["state"]=="needs_review"
    assert_conflict(lambda: browser_package(app.id,user,db))
    assert_conflict(lambda: approve(app.id,Approve(confirmed_base_salary=130000,reviewed=True),user,db))
