from datetime import datetime, timezone, timedelta
from base64 import b64encode
import re
from urllib.parse import urlsplit, parse_qs
from fastapi.responses import JSONResponse
from collections import Counter
from app.services.source_exclusions import linkedin_opportunity, linkedin_row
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
        "browser_package_supported": bool(browser_job_key(job.url)),
        "confirmed_base_salary":review.confirmed_base_salary if review else None,
        "confirmation_reference":review.receipt_reference if review and state=="user_confirmed" else None}

@router.post("/{application_id}/approve")
def approve(application_id:int,body:Approve,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    app,profile,job,review=owned(db,user,application_id,True)
    if review and review.state=="user_confirmed": raise HTTPException(409,"Submission already recorded")
    if linkedin_opportunity(job.source,job.url):
        raise HTTPException(409,"LinkedIn opportunities are excluded")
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
        if re.search(r"%2e|%2f|%5c|%25",path,re.I) or any(s in {".",".."} for s in path.split("/")):
            return None
        uuid=r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
        query=parse_qs(parsed.query,keep_blank_values=True,max_num_fields=100)
        def one(name,pattern):
            values=query.get(name,[])
            return values[0] if len(values)==1 and re.fullmatch(pattern,values[0]) else None
        if host=="workforcenow.adp.com":
            if path not in {"/mascsr/default/mdf/recruitment/recruitment.html","/mascsr/applicant/mdf/recruitment/postLogin.html"}:
                return None
            cid=one("cid",uuid)
            job_id=one("jobId",r"[0-9]{1,24}(?:_[0-9]{1,10})?")
            cc=one("ccId",r"[0-9]+_[0-9]+")
            if not cid or not job_id or ("ccId" in query and not cc):
                return None
            return host+"/"+cid.lower()+"/"+job_id+"/"+(cc or "")
        if re.fullmatch(r"[a-z0-9-]+\.icims\.com",host or ""):
            match=re.fullmatch(r"/jobs/([0-9]{1,20})/[A-Za-z0-9_.%~+-]+/(?:job|apply)",path)
            return host+"/jobs/"+match.group(1) if match else None
        if re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+){1,5}\.oraclecloud\.com",host or ""):
            match=re.fullmatch(r"/hcmUI/CandidateExperience/[a-zA-Z-]+/sites/([A-Za-z0-9_-]+)/job/([A-Za-z0-9_-]+)(?:/apply)?",path)
            return host+"/"+match.group(1)+"/job/"+match.group(2) if match else None
        if host=="recruiting.ultipro.com":
            match=re.fullmatch(r"/([A-Za-z0-9_-]+)/JobBoard/("+uuid+r")/(?:Opportunity/)?OpportunityDetail",path)
            opportunity=one("opportunityId",uuid)
            return host+"/"+match.group(1).lower()+"/"+match.group(2).lower()+"/"+opportunity.lower() if match and opportunity else None
        if host in {"ats.rippling.com","jobs.ashbyhq.com"}:
            middle="/jobs/" if host=="ats.rippling.com" else "/"
            match=re.fullmatch(r"/([A-Za-z0-9_-]+)"+middle+"("+uuid+r")(?:/apply|/application)?",path)
            return host+"/"+match.group(1)+"/"+match.group(2).lower() if match else None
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
    if linkedin_opportunity(job.source,job.url):
        raise HTTPException(409,"LinkedIn opportunities are excluded")
    if not review or review.state!="ready":
        raise HTTPException(409,"Approve this application before exporting a browser package")
    blocker=review_blocker(status=app.status,active=job.active,freshness=job.verification_status,
        floor=profile.salary_min or 0,salary=review.confirmed_base_salary,approved=True,url=job.url)
    a,b=snapshots(db,user,app,profile,job)
    if blocker or (a,b)!=(review.resume_digest,review.job_digest) or review.salary_floor!=profile.salary_min:
        raise HTTPException(409,blocker or "Application has changed; review it again")
    if not browser_job_key(job.url):
        raise HTTPException(409,"This posting does not have a supported, unambiguous browser package destination. Use the full résumé PDF and employer form manually.")
    from app.api.routes.career_assistant import full_draft_pdf
    pdf=full_draft_pdf(app.tailoring_id,user,db).body
    if len(pdf)>5*1024*1024 or not pdf.startswith(b"%PDF-"):
        raise HTTPException(409,"Full résumé PDF exceeds browser package limits")
    from app.api.routes.screening import list_answers
    approved_answers=[{"label":row["label"],"answer":row["answer"]} for row in list_answers(user,db)
        if row["answer"] and row["answer"] in row["options"]]
    # Account identity and saved screening answers require applicant confirmation.
    package={"format":"careernaviq.browser-package.v1","application_id":app.id,
        "company":job.company,"title":job.title,"employer_url":job.url,
        "expires_at":(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),
        "contact":{"fullName":user.full_name,"email":user.email},
        "screening_answers":approved_answers,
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
    observed=re.match(r"Applicant-observed confirmation \| application (\d+) \|",reference)
    if observed and int(observed.group(1))!=app.id:
        raise HTTPException(409,"Confirmation evidence belongs to a different application")
    # Record the applicant's report, not an independently verified employer receipt.
    review.state="user_confirmed"
    review.receipt_reference=reference
    review.confirmed_at=datetime.utcnow()
    app.status="applied"
    app.applied_at=review.confirmed_at
    app.next_action="Monitor recruiter response; submission reported by applicant."
    if not app.next_action_at:
        app.next_action_at=review.confirmed_at+timedelta(days=7)
    db.commit()
    return {"state":"user_confirmed","verified_by_employer":False}
