"""Authenticated, review-first career workflow."""
import os
from collections import Counter
from io import BytesIO
from xml.sax.saxutils import escape
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph
from app.services.source_exclusions import linkedin_opportunity, linkedin_row
from app.services.ai_resume import configured, create_ai_draft, DraftError, source_lines, local_resume_draft, FULL_DRAFT_PREFIXES
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.automation import SavedSearch
from app.services.assistant_policy import salary_status
from app.services.submission_policy import safe_employer_link
from app.services.search_scope import location_bucket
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

@router.get("/local-employers/{profile_id}")
def local_employers(profile_id:int,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    profile=owned_profile(db,user,profile_id)
    if profile.radius_miles!=25 or profile.home_location.strip().lower() not in {"tampa, fl","tampa, florida"}:
        raise HTTPException(409,"This discovery connector is configured for Tampa, 25 miles")
    from app.services.local_employers import discover_local_employers
    return discover_local_employers()

@router.get("/queue/{profile_id}")
def queue(profile_id: int, score_floor: int = Query(70, ge=0, le=100),
          user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = owned_profile(db, user, profile_id)
    resumes = db.query(Resume).filter(Resume.profile_id == profile.id, Resume.is_primary.is_(True)).all()
    tracked = {a.job_id: a for a in db.query(Application).filter(Application.user_id == user.id).all()}
    primary = resumes[0] if len(resumes) == 1 else None
    full_drafts = {d.id for d in db.query(TailoredResume).filter(
        TailoredResume.user_id == user.id, TailoredResume.profile_id == profile.id,
        TailoredResume.version_name.startswith("AI review | ") | TailoredResume.version_name.startswith("Local review | "),
        TailoredResume.ats_score == 0).all() if primary and d.resume_id == primary.id and Counter(source_lines(d.tailored_text)) == Counter(source_lines(primary.extracted_text))}
    rows = db.query(Job, JobMatch).join(JobMatch, JobMatch.job_id == Job.id).filter(
        JobMatch.profile_id == profile.id, JobMatch.score >= score_floor
    ).order_by(JobMatch.score.desc(), Job.id.desc()).all()
    items = []
    for job, match in rows:
        if linkedin_opportunity(job.source,job.url):
            continue
        existing = tracked.get(job.id)
        geography = location_bucket(job.location, job.remote, profile.home_location)
        if not existing and (geography == "outside" or (geography == "remote" and not profile.remote_preferred)):
            continue
        state = queue_state(active=job.active, freshness=job.verification_status,
            existing_status=existing.status if existing else None, salary=job.salary,
            minimum=profile.salary_min or 0, score=match.score, score_floor=score_floor)
        items.append({"job_id": job.id, "title": job.title, "company": job.company,
            "location": job.location, "remote": job.remote, "geography": geography, "salary": job.salary,
            "score": match.score, "state": state, "freshness": job.verification_status,
            "url": job.url, "application_id": existing.id if existing else None,
            "tailoring_id": existing.tailoring_id if existing else None,
            "application_status": existing.status if existing else None,
            "full_draft": bool(existing and existing.tailoring_id in full_drafts)})
    return {"profile_id": profile.id, "salary_floor": profile.salary_min,
            "ai_enabled": ai_allowed(user),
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
    if linkedin_opportunity(job.source,job.url):
        raise HTTPException(409,"LinkedIn opportunities are excluded")
    if not job.active or job.verification_status in {"closed", "invalid_url", "expired", "stale"}:
        raise HTTPException(409, "Job is no longer active")
    geography = location_bucket(job.location, job.remote, profile.home_location)
    if geography == "outside" or (geography == "remote" and not profile.remote_preferred):
        raise HTTPException(409, "Location is outside the configured search market; update the profile if appropriate")
    if salary_status(job.salary, profile.salary_min or 0) == "below_floor":
        raise HTTPException(409, "Disclosed salary is below your configured floor")
    resumes = db.query(Resume).filter(Resume.profile_id == profile.id, Resume.is_primary.is_(True)).all()
    if len(resumes) != 1 or not resumes[0].extracted_text.strip():
        raise HTTPException(409, "Set one approved primary resume with extracted text first")
    resume = resumes[0]
    result = tailor_resume(resume.extracted_text, job.title, job.company, job.description, [])
    result["tailored_text"] = local_resume_draft(resume.extracted_text, job.title, job.description or "")
    result["ats_score"] = 0
    result["professional_summary"] = ""
    result["recommendations"].append("Local review draft: all source lines preserved; inspect PDF line breaks, bullet order and formatting before use.")
    draft = TailoredResume(user_id=user.id, profile_id=profile.id, resume_id=resume.id,
        job_id=job.id, version_name=f"Local review | {job.company} - {job.title}"[:255], **result)
    draft.cover_letter = generate_cover_letter(user.full_name, job.title, job.company,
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

def batch_candidate(job, match, profile, score_floor=70):
    """Draft only; salary/remote eligibility and live opening still need review."""
    if linkedin_opportunity(getattr(job,"source",""),getattr(job,"url","")):
        return False
    if not profile.salary_min or match.score < score_floor:
        return False
    if not job.active or job.verification_status in {"closed", "expired", "invalid_url", "stale"}:
        return False
    geography = location_bucket(job.location, job.remote, profile.home_location)
    if geography != "local" and not (geography == "remote" and profile.remote_preferred):
        return False
    if not safe_employer_link(job.url):
        return False
    return salary_status(job.salary, profile.salary_min) != "below_floor"

@router.post("/prepare-batch/{profile_id}")
def prepare_batch(profile_id: int, score_floor: int = Query(70, ge=55, le=100),
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = owned_profile(db, user, profile_id)
    resumes = db.query(Resume).filter(Resume.profile_id == profile.id, Resume.is_primary.is_(True)).all()
    if len(resumes) != 1 or not resumes[0].extracted_text.strip():
        raise HTTPException(409, "Set one approved primary resume with extracted text first")
    if not profile.salary_min:
        raise HTTPException(409, "Set your salary floor first")
    existing_ids = {a.job_id for a in db.query(Application).filter(Application.user_id == user.id).all()}
    rows = db.query(Job, JobMatch).join(JobMatch, JobMatch.job_id == Job.id).filter(
        JobMatch.profile_id == profile.id
    ).order_by(JobMatch.score.desc(), Job.id.desc()).all()
    audit = Counter()
    candidates = []
    for job, match in rows:
        audit["stored"] += 1
        if linkedin_opportunity(job.source,job.url):
            audit["linkedin_excluded"] += 1
        elif job.id in existing_ids:
            audit["already_tracked"] += 1
        elif match.score < score_floor:
            audit["below_match_threshold"] += 1
        elif not job.active or job.verification_status in {"closed", "expired", "invalid_url", "stale"}:
            audit["closed_or_stale"] += 1
        elif not batch_candidate(job, match, profile, score_floor):
            audit["salary_location_or_link_excluded"] += 1
        else:
            audit["eligible_for_review"] += 1
            candidates.append(job.id)
    audit["max_match_score"] = max((match.score for _, match in rows), default=0)
    prepared = []
    skipped = []
    for job_id in candidates:
        try:
            result = prepare(profile_id, job_id, user, db)
            if result["already_tracked"]:
                skipped.append({"job_id": job_id, "reason": "Already tracked"})
            else:
                prepared.append({"job_id": job_id, "application_id": result["application_id"]})
        except HTTPException as exc:
            db.rollback()
            skipped.append({"job_id": job_id, "reason": str(exc.detail)})
        except Exception:
            db.rollback()
            skipped.append({"job_id": job_id, "reason": "Draft preparation failed"})
    return {"prepared_count": len(prepared), "prepared": prepared, "skipped": skipped,
            "submitted_count": 0, "score_floor": score_floor, "audit": dict(audit), "note": "Review drafts only. Verify salary, location eligibility and live opening before submitting."}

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

def ai_allowed(user):
    # Disable paid AI requests unless explicitly configured for one account.
    return configured() and os.getenv("CAREER_AI_OWNER_ID") == str(user.id)

@router.post("/ai-draft/{profile_id}/{job_id}")
def ai_draft(profile_id: int, job_id: int, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    if not ai_allowed(user):
        raise HTTPException(503, "AI drafting is not enabled for this account")
    profile = owned_profile(db, user, profile_id, lock=True)
    row = db.query(Job, JobMatch).join(JobMatch, JobMatch.job_id == Job.id).filter(
        Job.id == job_id, JobMatch.profile_id == profile.id).first()
    if not row:
        raise HTTPException(404, "Matched job not found")
    job, match = row
    if linkedin_opportunity(job.source,job.url):
        raise HTTPException(409,"LinkedIn opportunities are excluded")
    if not job.active or job.verification_status in {"closed","expired","invalid_url","stale"}:
        raise HTTPException(409, "Job no longer active")
    if salary_status(job.salary, profile.salary_min or 0) == "below_floor":
        raise HTTPException(409, "Salary below configured floor")
    application = db.query(Application).filter(Application.user_id == user.id,
        Application.job_id == job_id).first()
    if not application or application.profile_id != profile.id or application.status != "wishlist":
        raise HTTPException(409, "Prepare a review draft for this profile first")
    resumes = db.query(Resume).filter(Resume.profile_id == profile.id, Resume.is_primary.is_(True)).all()
    if len(resumes) != 1 or not resumes[0].extracted_text.strip():
        raise HTTPException(409, "Set one approved primary resume first")
    resume = resumes[0]
    old = db.query(TailoredResume).filter(TailoredResume.user_id == user.id,
        TailoredResume.id == application.tailoring_id, TailoredResume.resume_id == resume.id).first()
    if old and old.version_name.startswith("AI review | ") and Counter(source_lines(old.tailored_text)) == Counter(source_lines(resume.extracted_text)):
        return {"tailoring_id":old.id,"status":"wishlist","reused":True}
    try:
        draft_text = create_ai_draft(resume.extracted_text, job.title, job.company, job.description)
    except DraftError as exc:
        raise HTTPException(502, str(exc)) from exc
    draft = TailoredResume(user_id=user.id, profile_id=profile.id, resume_id=resume.id,
        job_id=job.id, version_name=("AI review | "+job.company+" - "+job.title)[:255],
        professional_summary="", tailored_text=draft_text, ats_score=0,
        selected_evidence=[], matched_keywords=[], missing_keywords=[],
        recommendations=["Review extracted line breaks, formatting and bullet order against the approved resume."],
        cover_letter=old.cover_letter if old else "")
    db.add(draft)
    db.flush()
    application.tailoring_id = draft.id
    db.commit()
    return {"tailoring_id":draft.id,"status":"wishlist","reused":False}

@router.get("/ai-draft/{tailoring_id}/download.pdf")
def full_draft_pdf(tailoring_id:int, user:User=Depends(get_current_user), db:Session=Depends(get_db)):
    draft=db.query(TailoredResume).filter(TailoredResume.id==tailoring_id,
        TailoredResume.user_id==user.id).first()
    if not draft or not draft.version_name.startswith(FULL_DRAFT_PREFIXES):
        raise HTTPException(404,"Full resume review draft not found")
    styles=getSampleStyleSheet()
    style=styles["BodyText"]
    style.fontSize=10
    style.leading=13
    stream=BytesIO()
    story=[Paragraph(escape(line),style) for line in draft.tailored_text.splitlines() if line.strip()]
    SimpleDocTemplate(stream,pagesize=letter,rightMargin=48,leftMargin=48,topMargin=42,bottomMargin=42).build(story)
    return Response(stream.getvalue(),media_type="application/pdf",
        headers={"Content-Disposition":f'attachment; filename="resume-review-{tailoring_id}.pdf"'})
