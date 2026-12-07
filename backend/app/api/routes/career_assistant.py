"""Authenticated, review-first career workflow."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.automation import SavedSearch
from app.services.assistant_policy import salary_status
from app.models.profile import CareerProfile
from app.models.resume import Resume
from app.models.job import Job, JobMatch
from app.models.application import Application
from app.models.tailoring import TailoredResume
from app.services.assistant_policy import queue_state
from app.services.resume_tailor import tailor_resume, generate_cover_letter

router = APIRouter(prefix="/api/career-assistant", tags=["Career Assistant"])

def owned_profile(db, user, profile_id, lock=False):
    query = db.query(CareerProfile).filter(CareerProfile.id == profile_id, CareerProfile.user_id == user.id)
    profile = (query.with_for_update() if lock else query).first()
    if not profile:
        raise HTTPException(404, "Profile not found")
    return profile

@router.get("/queue/{profile_id}")
def queue(profile_id: int, score_floor: int = Query(70, ge=0, le=100),
          user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = owned_profile(db, user, profile_id)
    resumes = db.query(Resume).filter(Resume.profile_id == profile.id, Resume.is_primary.is_(True)).all()
    tracked = {a.job_id: a for a in db.query(Application).filter(Application.user_id == user.id).all()}
    rows = db.query(Job, JobMatch).join(JobMatch, JobMatch.job_id == Job.id).filter(
        JobMatch.profile_id == profile.id, JobMatch.score >= score_floor
    ).order_by(JobMatch.score.desc(), Job.id.desc()).all()
    items = []
    for job, match in rows:
        existing = tracked.get(job.id)
        state = queue_state(active=job.active, freshness=job.verification_status,
            existing_status=existing.status if existing else None, salary=job.salary,
            minimum=profile.salary_min or 0, score=match.score, score_floor=score_floor)
        items.append({"job_id": job.id, "title": job.title, "company": job.company,
            "location": job.location, "remote": job.remote, "salary": job.salary,
            "score": match.score, "state": state, "freshness": job.verification_status,
            "url": job.url, "application_id": existing.id if existing else None,
            "tailoring_id": existing.tailoring_id if existing else None})
    return {"profile_id": profile.id, "salary_floor": profile.salary_min,
            "primary_resume_ready": len(resumes) == 1 and bool(resumes[0].extracted_text.strip()),
            "items": items}

@router.post("/prepare/{profile_id}/{job_id}")
def prepare(profile_id: int, job_id: int, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    profile = owned_profile(db, user, profile_id, lock=True)
    existing = db.query(Application).filter(Application.user_id == user.id, Application.job_id == job_id).first()
    if existing:
        return {"application_id": existing.id, "tailoring_id": existing.tailoring_id,
                "status": existing.status, "already_tracked": True}
    row = db.query(Job, JobMatch).join(JobMatch, JobMatch.job_id == Job.id).filter(
        Job.id == job_id, JobMatch.profile_id == profile.id).first()
    if not row:
        raise HTTPException(404, "Matched job not found")
    job, match = row
    if not job.active or job.verification_status in {"closed", "invalid_url", "expired", "stale"}:
        raise HTTPException(409, "Job is no longer active")
    if salary_status(job.salary, profile.salary_min or 0) == "below_floor":
        raise HTTPException(409, "Disclosed salary is below your configured floor")
    resumes = db.query(Resume).filter(Resume.profile_id == profile.id, Resume.is_primary.is_(True)).all()
    if len(resumes) != 1 or not resumes[0].extracted_text.strip():
        raise HTTPException(409, "Set one approved primary resume with extracted text first")
    resume = resumes[0]
    result = tailor_resume(resume.extracted_text, job.title, job.company, job.description, [])
    draft = TailoredResume(user_id=user.id, profile_id=profile.id, resume_id=resume.id,
        job_id=job.id, version_name=f"{job.company} - {job.title}"[:255], **result)
    draft.cover_letter = generate_cover_letter(profile.name, job.title, job.company,
        job.location, draft.selected_evidence, draft.matched_keywords)
    try:
        db.add(draft)
        db.flush()
        application = Application(user_id=user.id, profile_id=profile.id, job_id=job.id,
            tailoring_id=draft.id, status="wishlist", priority="normal",
            next_action="Review draft, compensation, location and live opening; submit manually.")
        db.add(application)
        db.commit()
        db.refresh(application)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Application already tracked; refresh the queue")
    return {"application_id": application.id, "tailoring_id": application.tailoring_id,
            "status": "wishlist", "already_tracked": False}

@router.post("/daily-searches/{profile_id}")
def configure_daily_searches(profile_id: int, user: User = Depends(get_current_user),
                             db: Session = Depends(get_db)):
    profile = owned_profile(db, user, profile_id, lock=True)
    titles = list(dict.fromkeys(t.strip() for t in (profile.target_titles or []) if isinstance(t,str) and t.strip()))
    if not titles or not (profile.home_location or "").strip():
        raise HTTPException(409, "Set target job titles and home location in the career profile first")
    if not profile.salary_min:
        raise HTTPException(409, "Set your minimum annual salary in the career profile first")
    specs = [("Career assistant: local", profile.home_location.strip())]
    if profile.remote_preferred:
        specs.append(("Career assistant: remote", "Remote"))
    results = []
    for name, location in specs:
        search = db.query(SavedSearch).filter(SavedSearch.user_id == user.id,
            SavedSearch.profile_id == profile.id, SavedSearch.name == name).first()
        if not search:
            search = SavedSearch(user_id=user.id, profile_id=profile.id, name=name)
            db.add(search)
        search.titles = titles
        search.location = location
        search.minimum_score = 0
        search.cadence = "daily"
        search.active = True
        search.use_catalog = search.use_remotive = search.use_jsearch = True
        db.flush()
        results.append({"id":search.id, "name":search.name, "location":search.location})
    if not profile.remote_preferred:
        db.query(SavedSearch).filter(SavedSearch.user_id == user.id,
            SavedSearch.profile_id == profile.id,
            SavedSearch.name == "Career assistant: remote").update({"active":False})
    db.commit()
    return {"searches":results, "cadence":"daily", "note":"Runs on the existing scheduler; actual timing follows your automation preferences."}
