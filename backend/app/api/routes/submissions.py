from datetime import datetime
from collections import Counter
from app.services.ai_resume import source_lines, FULL_DRAFT_PREFIXES
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.application import Application
from app.models.profile import CareerProfile
from app.models.job import Job
from app.models.resume import Resume
from app.models.tailoring import TailoredResume
from app.models.submission import SubmissionReview
from app.services.submission_policy import digest, safe_employer_link, review_blocker
from app.services.application_identity import duplicate_reason

router = APIRouter(prefix="/api/submission-review", tags=["Submission review"])

class Approve(BaseModel):
    confirmed_base_salary: int = Field(ge=1, le=2000000)
    reviewed: Literal[True]

class Receipt(BaseModel):
    confirmation_reference: str = Field(min_length=5, max_length=500)
    submitted: Literal[True]

def owned(db, user, application_id, lock=False):
    q=db.query(Application).filter(Application.user_id==user.id,Application.id==application_id)
    app=(q.with_for_update() if lock else q).first()
    if not app: raise HTTPException(404,"Application not found")
    profile=db.query(CareerProfile).filter(CareerProfile.id==app.profile_id,CareerProfile.user_id==user.id).first()
    job=db.query(Job).filter(Job.id==app.job_id).first()
    if not profile or not job: raise HTTPException(404,"Application details not found")
    review=db.query(SubmissionReview).filter(SubmissionReview.application_id==app.id).first()
    return app,profile,job,review

def snapshots(db,user,app,profile,job):
    draft=db.query(TailoredResume).filter(TailoredResume.id==app.tailoring_id,
        TailoredResume.user_id==user.id,TailoredResume.profile_id==app.profile_id,
        TailoredResume.job_id==app.job_id).first()
    primary=db.query(Resume).filter(Resume.profile_id==profile.id,Resume.is_primary.is_(True)).all()
    if not draft or len(primary)!=1 or draft.resume_id!=primary[0].id or not primary[0].extracted_text:
        raise HTTPException(409,"Prepare a draft using the current approved resume first")
    if not draft.version_name.startswith(FULL_DRAFT_PREFIXES):
        raise HTTPException(409,"Create a full resume draft before approving")
    if Counter(source_lines(draft.tailored_text)) != Counter(source_lines(primary[0].extracted_text)):
        raise HTTPException(409,"Approved primary resume changed; regenerate the full draft")
    return digest(draft.id,draft.tailored_text,primary[0].extracted_text),digest(job.id,job.title,job.company,job.location,job.remote,job.salary,job.url,job.description)

def lock_account(db, user):
    # Serialize approvals and handoffs across profiles for the same account.
    db.query(User.id).filter(User.id == user.id).with_for_update().one()

def check_duplicates(db, user, app, job):
    rows = db.query(Application, Job, SubmissionReview).join(
        Job, Job.id == Application.job_id).outerjoin(
        SubmissionReview, SubmissionReview.application_id == Application.id).filter(
        Application.user_id == user.id, Application.id != app.id).all()
    for other_app, other_job, other_review in rows:
        if other_app.status == "wishlist" and not (
            other_review and other_review.state in {"ready", "user_confirmed"}):
            continue
        reason = duplicate_reason(job, other_job)
        if reason:
            raise HTTPException(409, f"{reason} Existing application #{other_app.id}.")

def validate_ready(db, user, app, profile, job, review):
    if not review or review.state != "ready":
        raise HTTPException(409, "Approve the current application first")
    blocker = review_blocker(status=app.status, active=job.active, freshness=job.verification_status,
        floor=profile.salary_min or 0, salary=review.confirmed_base_salary, approved=True, url=job.url)
    if blocker:
        raise HTTPException(409, blocker)
    a, b = snapshots(db, user, app, profile, job)
    if (a, b) != (review.resume_digest, review.job_digest) or review.salary_floor != profile.salary_min:
        raise HTTPException(409, "Application or approved resume changed; review and approve again")
    check_duplicates(db, user, app, job)

@router.get("/{application_id}")
def get_review(application_id:int,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    app,profile,job,review=owned(db,user,application_id)
    state=review.state if review else "needs_review"
    if state=="ready":
        try:
            validate_ready(db, user, app, profile, job, review)
        except HTTPException:
            state="needs_review"
    return {"state":state,"approval_pending":bool(review and review.state=="ready"),"application_status":app.status,"company":job.company,"title":job.title,
        "location":job.location,"salary":job.salary,"salary_floor":profile.salary_min,
        "employer_url":job.url if safe_employer_link(job.url) else None,
        "confirmed_base_salary":review.confirmed_base_salary if review else None,
        "confirmation_reference":review.receipt_reference if review and state=="user_confirmed" else None}

@router.post("/{application_id}/approve")
def approve(application_id:int,body:Approve,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    lock_account(db, user)
    app,profile,job,review=owned(db,user,application_id,True)
    if review and review.state=="user_confirmed": raise HTTPException(409,"Submission already recorded")
    blocker=review_blocker(status=app.status,active=job.active,freshness=job.verification_status,
        floor=profile.salary_min or 0,salary=body.confirmed_base_salary,approved=body.reviewed,url=job.url)
    if blocker: raise HTTPException(409,blocker)
    check_duplicates(db, user, app, job)
    a,b=snapshots(db,user,app,profile,job)
    if not review:
        review=SubmissionReview(application_id=app.id)
        db.add(review)
    review.tailoring_id=app.tailoring_id
    review.resume_digest=a
    review.job_digest=b
    review.salary_floor=profile.salary_min
    review.confirmed_base_salary=body.confirmed_base_salary
    review.state="ready"
    review.approved_at=datetime.utcnow()
    review.receipt_reference=""
    review.confirmed_at=None
    db.commit()
    return {"state":"ready","submitted":False}

@router.post("/{application_id}/handoff")
def handoff(application_id: int, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Revalidate immediately before an authenticated applicant-side handoff.
    This does not send applicant data or claim an employer submission.
    """
    lock_account(db, user)
    app, profile, job, review = owned(db, user, application_id, True)
    validate_ready(db, user, app, profile, job, review)
    response.headers["Cache-Control"] = "no-store"
    return {"state": "ready", "submitted": False, "employer_url": job.url,
            "resume_pdf_path": f"/api/career-assistant/ai-draft/{app.tailoring_id}/download.pdf",
            "confirmed_base_salary": review.confirmed_base_salary}

@router.post("/{application_id}/withdraw")
def withdraw(application_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lock_account(db, user)
    app, profile, job, review = owned(db, user, application_id, True)
    if app.status != "wishlist" or (review and review.state == "user_confirmed"):
        raise HTTPException(409, "Cannot withdraw approval for a tracked submission")
    if review:
        review.state = "needs_review"
        db.commit()
    return {"state": "needs_review", "submitted": False}

@router.post("/{application_id}/receipt")
def receipt(application_id:int,body:Receipt,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    app,profile,job,review=owned(db,user,application_id,True)
    if review and review.state=="user_confirmed":
        return {"state":"user_confirmed","verified_by_employer":False}
    if not review or review.state!="ready" or app.status!="wishlist":
        raise HTTPException(409,"Approve the application before recording its submission")
    reference=body.confirmation_reference.strip()
    if len(reference)<5: raise HTTPException(422,"Enter a confirmation reference")
    # Record the applicant's report, not an independently verified employer receipt.
    review.state="user_confirmed"
    review.receipt_reference=reference
    review.confirmed_at=datetime.utcnow()
    app.status="applied"
    app.applied_at=review.confirmed_at
    app.next_action="Monitor recruiter response; submission reported by applicant."
    db.commit()
    return {"state":"user_confirmed","verified_by_employer":False}
