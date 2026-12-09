"""Private career snapshot with deterministic read-only conversational commands."""
from collections import Counter
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.services.source_exclusions import linkedin_opportunity, linkedin_row
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.models.profile import CareerProfile
from app.models.job import Job, JobMatch
from app.models.application import Application
from app.models.automation import SavedSearch
from app.models.recruiting import InterviewEvent, RecruiterContact
from app.services.assistant_commands import command_intent, approved_action_links
from app.services.assistant_policy import salary_status

router=APIRouter(prefix="/api/assistant-chat",tags=["Career assistant chat"])

class Message(BaseModel):
    profile_id:int
    message:str=Field(min_length=1,max_length=1000)

def utc_string(value):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None

@router.post("")
def ask(body:Message,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    profile=db.query(CareerProfile).filter(CareerProfile.id==body.profile_id,CareerProfile.user_id==user.id).first()
    if not profile: raise HTTPException(404,"Career profile not found")
    intent=command_intent(body.message)
    links=approved_action_links()
    if intent=="help":
        return {"intent":intent,"answer":"I can summarize stored matches, application stages, interviews, follow-ups and saved searches. To run a search, prepare a resume or submit an application, use the relevant workflow below. This chat does not execute actions.","items":[],"links":links}
    now=datetime.utcnow()
    apps=db.query(Application,Job).join(Job,Application.job_id==Job.id).filter(
        Application.user_id==user.id,Application.profile_id==profile.id).all()
    apps=[(a,j) for a,j in apps if a.status!="wishlist" or not linkedin_opportunity(j.source,j.url)]
    statuses=Counter(a.status for a,j in apps)
    tracked_ids={a.job_id for a,j in apps}
    all_matches=db.query(Job,JobMatch).join(JobMatch,JobMatch.job_id==Job.id).filter(
        JobMatch.profile_id==profile.id,Job.active.is_(True),JobMatch.score>=70
    ).order_by(JobMatch.score.desc(),Job.last_seen.desc(),Job.id.desc()).all()
    candidates=[]
    for job,match in all_matches:
        if linkedin_opportunity(job.source,job.url): continue
        if job.id in tracked_ids or job.verification_status in {"closed","stale","expired","invalid_url"}: continue
        pay=salary_status(job.salary,profile.salary_min or 0)
        if pay=="below_floor": continue
        candidates.append((job,match,pay))
    if intent=="remote_matches": candidates=[r for r in candidates if r[0].remote]
    if intent=="local_matches": candidates=[r for r in candidates if not r[0].remote]
    if intent in {"matches","remote_matches","local_matches"}:
        items=[{"title":j.title,"detail":f"{j.company} | {j.location or 'Location unknown'} | {m.score}% match | {j.salary or 'Salary unknown'} | {pay.replace('_',' ')}","href":"/career-assistant"} for j,m,pay in candidates[:15]]
        label="remote-reported" if intent=="remote_matches" else "non-remote (local eligibility unverified)" if intent=="local_matches" else ""
        return {"intent":intent,"answer":f"{len(candidates)} {label} untracked stored matches scored 70% or higher. Showing up to 15. This is not a fresh search; verify job availability, location and base salary.","items":items,"links":links}
    if intent=="applications":
        items=[{"title":j.title,"detail":f"{j.company} | {a.status.replace('_',' ')}","href":"/applications"} for a,j in sorted(apps,key=lambda r:r[0].updated_at,reverse=True)[:30]]
        summary=", ".join(f"{k}: {v}" for k,v in sorted(statuses.items())) or "none"
        return {"intent":intent,"answer":f"{len(apps)} tracked opportunities in this profile. Stages: {summary}. These are saved records, not independent employer confirmations. Showing up to 30.","items":items,"links":links}
    searches=db.query(SavedSearch).filter(SavedSearch.user_id==user.id,SavedSearch.profile_id==profile.id).all()
    interviews=db.query(InterviewEvent).join(Application,InterviewEvent.application_id==Application.id).filter(
        InterviewEvent.user_id==user.id,Application.user_id==user.id,Application.profile_id==profile.id,
        InterviewEvent.completed.is_(False),InterviewEvent.starts_at>=now).order_by(InterviewEvent.starts_at).all()
    due=db.query(RecruiterContact).filter(RecruiterContact.user_id==user.id,
        RecruiterContact.next_follow_up_at<=now).order_by(RecruiterContact.next_follow_up_at).all()
    if intent=="searches":
        items=[{"title":s.name,"detail":f"{s.location} | {s.cadence} | {'enabled' if s.active else 'paused'} | Last run: {utc_string(s.last_run_at) or 'never'} | {s.last_result_count} recorded results","href":"/career-assistant"} for s in searches[:30]]
        return {"intent":intent,"answer":f"{len(searches)} saved searches in this profile. Enabled does not mean the worker is healthy; check recorded run times.","items":items,"links":links}
    if intent=="interviews":
        items=[{"title":e.title,"detail":utc_string(e.starts_at),"href":"/interviews"} for e in interviews[:20]]
        return {"intent":intent,"answer":f"{len(interviews)} upcoming interviews recorded in this profile. Calendar and email are not connected.","items":items,"links":links}
    if intent=="followups":
        items=[{"title":r.name,"detail":f"{r.company} | Due {utc_string(r.next_follow_up_at)}","href":"/applications"} for r in due[:20]]
        return {"intent":intent,"answer":f"{len(due)} recruiter follow-ups due across your account. This does not check your inbox or send messages.","items":items,"links":links}
    return {"intent":"briefing","answer":f"Career snapshot: {len(candidates)} untracked stored matches scored 70% or higher; {len(apps)} tracked opportunities ({statuses.get('wishlist',0)} selected for review); {len(interviews)} upcoming interviews; {len(due)} account-wide recruiter follow-ups due; {sum(s.active for s in searches)} enabled saved searches. Review salary and location before applying. No live search or email check was performed.","items":[{"title":j.title,"detail":f"{j.company} | {m.score}% match | {j.salary or 'Salary unknown'}","href":"/career-assistant"} for j,m,pay in candidates[:5]],"links":links}
