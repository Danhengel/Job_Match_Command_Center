"""Explicit, opt-in single-owner staging initialization. No personal data in source."""
import logging
import os
from sqlalchemy import text
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.user import User
from app.models.profile import CareerProfile
from app.models.automation import SavedSearch, AutomationPreference
from app.schemas.profile import ProfileCreate

log = logging.getLogger("uvicorn.error")

def initialize_owner():
    payload = os.environ.get("CAREER_INITIAL_PROFILE_JSON", "")
    if not payload:
        return
    if settings.environment != "staging" or settings.registration_enabled:
        log.warning("Career setup refused outside private staging")
        return
    try:
        spec = ProfileCreate.model_validate_json(payload)
        if not spec.salary_min or not spec.home_location or not spec.target_titles:
            raise ValueError("Required profile fields missing")
        with SessionLocal() as db:
            db.execute(text("SELECT pg_advisory_xact_lock(86792413)"))
            users = db.query(User).all()
            if len(users) != 1 or not users[0].is_active:
                log.warning("Career setup skipped: expected one active owner")
                return
            owner = users[0]
            profiles = db.query(CareerProfile).filter(CareerProfile.user_id == owner.id).all()
            if profiles:
                matches = [p for p in profiles if p.name == spec.name]
                if len(matches) != 1:
                    log.warning("Career setup skipped: existing profiles preserved")
                    return
                profile = matches[0]
            else:
                profile = CareerProfile(user_id=owner.id, **spec.model_dump())
                db.add(profile)
                db.flush()
            if not profile.salary_min or not profile.home_location or not profile.target_titles:
                log.warning("Career setup skipped: existing profile incomplete")
                return
            searches = [("Career assistant: local", profile.home_location)]
            if profile.remote_preferred:
                searches.append(("Career assistant: remote", "Remote"))
            for name, location in searches:
                existing = db.query(SavedSearch).filter(SavedSearch.user_id == owner.id, SavedSearch.profile_id == profile.id, SavedSearch.name == name).first()
                if existing is None:
                    db.add(SavedSearch(user_id=owner.id, profile_id=profile.id, name=name, titles=profile.target_titles, location=location, minimum_score=0, cadence="daily", active=True))
            if not db.query(AutomationPreference).filter(AutomationPreference.user_id == owner.id).first():
                db.add(AutomationPreference(user_id=owner.id, timezone="America/New_York", daily_brief_hour=8))
            db.commit()
            count = db.query(SavedSearch).filter(SavedSearch.user_id == owner.id, SavedSearch.profile_id == profile.id).count()
            log.info("Career owner setup verified: profile present, %s saved searches; scheduler enabled=%s", count, settings.scheduler_enabled)
    except Exception as exc:
        log.error("Career owner setup failed: %s", type(exc).__name__)


def update_local_radius():
    """Explicit private owner setting, preserving the national remote search."""
    if settings.environment != "staging" or settings.registration_enabled or os.getenv("CAREER_TAMPA_RADIUS_MILES") != "25":
        return
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT pg_advisory_xact_lock(86792413)"))
            users=db.query(User).filter(User.is_active.is_(True)).all()
            if len(users)!=1 or str(users[0].id)!=os.getenv("CAREER_AUTO_PREPARE_OWNER_ID"):
                return
            profiles=db.query(CareerProfile).filter(CareerProfile.user_id==users[0].id).all()
            for profile in profiles:
                if profile.home_location.strip().lower() in {"tampa, fl","tampa, florida"}:
                    profile.radius_miles=25
            db.commit()
            log.info("Local Tampa search radius set to 25 miles; remote criteria unchanged")
    except Exception as exc:
        log.warning("Local radius update failed: %s",type(exc).__name__)
