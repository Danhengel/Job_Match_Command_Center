from datetime import datetime, timezone, timedelta
from base64 import b64encode
import re
from urllib.parse import urlsplit
from fastapi.responses import JSONResponse
from collections import Counter
from app.services.ai_resume import source_lines, FULL_DRAFT_PREFIXES
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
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

@router.get("/{application_id}")
def get_review(application_id:int,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    app,profile,job,review=owned(db,user,application_id)
    state=review.state if review else "needs_review"
    if state=="ready":
        try:
            a,b=snapshots(db,user,app,profile,job)
            blocker=review_blocker(status=app.status,active=job.active,freshness=job.verification_status,
                floor=profile.salary_min or 0,salary=review.confirmed_base_salary,approved=True,url=job.url)
            if blocker or (a,b)!=(review.resume_digest,review.job_digest) or review.salary_floor!=profile.salary_min:
                state="needs_review"
        except HTTPException:
            state="needs_review"
    return {"state":state,"application_status":app.status,"company":job.company,"title":job.title,
        "location":job.location,"salary":job.salary,"salary_floor":profile.salary_min,
        "employer_url":job.url if safe_employer_link(job.url) else None,
        "confirmed_base_salary":review.confirmed_base_salary if review else None,
        "confirmation_reference":review.receipt_reference if review and state=="user_confirmed" else None}

@router.post("/{application_id}/approve")
def approve(application_id:int,body:Approve,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    app,profile,job,review=owned(db,user,application_id,True)
    if review and review.state=="user_confirmed": raise HTTPException(409,"Submission already recorded")
    blocker=review_blocker(status=app.status,active=job.active,freshness=job.verification_status,
        floor=profile.salary_min or 0,salary=body.confirmed_base_salary,approved=body.reviewed,url=job.url)
    if blocker: raise HTTPException(409,blocker)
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

def browser_job_key(url):
    try:
        if not safe_employer_link(url):
            return None
        parsed=urlsplit(url)
        host=parsed.hostname
        path=parsed.path.rstrip("/")
        if re.fullmatch(r"[a-z0-9-]+\.wd[0-9]+\.myworkdayjobs\.com",host or ""):
            # Preserve tenant, career site and complete job path. Never bind
            # login, candidate-home, or arbitrary application URLs.
            if re.search(r"%2e|%2f|%5c|%25",path,re.I) or any(s in {".",".."} for s in path.split("/")):
                return None
            match=re.fullmatch(r"(?:/[a-z]{2}-[A-Z]{2})?(/[A-Za-z0-9_-]+/job/(?:[A-Za-z0-9_.%~+-]+/)*[A-Za-z0-9_.%~+-]+)(?:/apply(?:/(?:applyManually|autofillWithResume|manual))?)?",path)
            if not match:
                return None
            job_path=re.sub(r"/apply(?:/(?:applyManually|autofillWithResume|manual))?$","",match.group(1))
            if not re.search(r"/[^/]+_[A-Za-z0-9-]+$",job_path):
                return None
            return host+job_path
        if host in {"boards.greenhouse.io","job-boards.greenhouse.io","job-boards.eu.greenhouse.io"}:
            if re.fullmatch(r"/[A-Za-z0-9_-]+/jobs/[0-9]+",path):
                return host+path
        if host in {"jobs.lever.co","jobs.eu.lever.co"}:
            path=path.removesuffix("/apply")
            if re.fullmatch(r"/[A-Za-z0-9_-]+/[0-9a-fA-F-]{36}",path):
                return host+path
    except (ValueError,TypeError):
        pass
    return None

@router.get("/{application_id}/browser-package")
def browser_package(application_id:int,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    app,profile,job,review=owned(db,user,application_id)
    if not review or review.state!="ready":
        raise HTTPException(409,"Approve this application before exporting a browser package")
    blocker=review_blocker(status=app.status,active=job.active,freshness=job.verification_status,
        floor=profile.salary_min or 0,salary=review.confirmed_base_salary,approved=True,url=job.url)
    a,b=snapshots(db,user,app,profile,job)
    if blocker or (a,b)!=(review.resume_digest,review.job_digest) or review.salary_floor!=profile.salary_min:
        raise HTTPException(409,blocker or "Application has changed; review it again")
    if not browser_job_key(job.url):
        raise HTTPException(409,"Browser packages currently support direct Greenhouse, Lever and recognized Workday postings only")
    from app.api.routes.career_assistant import full_draft_pdf
    pdf=full_draft_pdf(app.tailoring_id,user,db).body
    if len(pdf)>5*1024*1024 or not pdf.startswith(b"%PDF-"):
        raise HTTPException(409,"Full résumé PDF exceeds browser package limits")
    # Account identity is a suggestion only; the extension requires applicant confirmation.
    package={"format":"careernaviq.browser-package.v1","application_id":app.id,
        "company":job.company,"title":job.title,"employer_url":job.url,
        "expires_at":(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),
        "contact":{"fullName":user.full_name,"email":user.email},
        "resume_base64":b64encode(pdf).decode("ascii")}
    return JSONResponse(package,headers={"Cache-Control":"no-store","Content-Disposition":f'attachment; filename="careernaviq-application-{app.id}.json"'})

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
