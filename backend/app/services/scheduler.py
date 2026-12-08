from __future__ import annotations

from datetime import datetime, timezone
import logging
import os
from app.core.config import settings
from app.models.resume import Resume
from app.models.profile import CareerProfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.automation import AutomationPreference, Notification, SavedSearch
from app.models.user import User
from app.services.automation_service import (
    notification_exists,
    refresh_smart_notifications,
)
from app.services.job_freshness import verify_stale_jobs
from app.services.report_service import build_weekly_report
from app.services.saved_search_runner import run_saved_search


log = logging.getLogger("uvicorn.error")
scheduler = BackgroundScheduler(timezone="UTC")
_initial_search_requested = False
_scheduler_state = {
    "last_started_at": None,
    "last_finished_at": None,
    "last_result": None,
    "last_error": None,
}


def _utc_naive(now: datetime | None = None) -> datetime:
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _local_now(preference: AutomationPreference, now_utc: datetime) -> datetime:
    try:
        zone = ZoneInfo(preference.timezone or "UTC")
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("UTC")
    aware_utc = now_utc.replace(tzinfo=timezone.utc)
    return aware_utc.astimezone(zone)


def _in_quiet_hours(hour: int, start: int, end: int) -> bool:
    if start == end:
        return False
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end


def _search_due(search: SavedSearch, local_now: datetime, preference: AutomationPreference) -> bool:
    cadence = (search.cadence or preference.default_search_cadence or "daily").lower()
    if cadence in {"manual", "manual-only"}:
        return False
    if local_now.hour < preference.daily_brief_hour:
        return False
    if cadence == "weekdays" and local_now.weekday() >= 5:
        return False
    if cadence == "weekly" and local_now.weekday() != preference.weekly_report_day:
        return False
    if not search.last_run_at:
        return True
    try:
        zone = ZoneInfo(preference.timezone or "UTC")
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("UTC")
    last_local = search.last_run_at.replace(tzinfo=timezone.utc).astimezone(zone)
    if cadence == "twice_daily":
        search_hours = (
            preference.daily_brief_hour,
            min(preference.daily_brief_hour + 8, 20),
        )
        due_slots = [hour for hour in search_hours if hour <= local_now.hour]
        if not due_slots:
            return False
        if last_local.date() < local_now.date():
            return True
        return last_local.hour < max(due_slots)
    if cadence in {"daily", "weekdays"}:
        return last_local.date() < local_now.date()
    if cadence == "weekly":
        return last_local.isocalendar()[:2] < local_now.isocalendar()[:2]
    return False


def _ensure_preference(db: Session, user_id: int) -> AutomationPreference:
    item = db.query(AutomationPreference).filter(AutomationPreference.user_id == user_id).first()
    if not item:
        item = AutomationPreference(user_id=user_id)
        db.add(item)
        db.commit()
        db.refresh(item)
    return item


def _create_daily_brief_notification(db: Session, preference: AutomationPreference, local_now: datetime) -> int:
    if not preference.daily_brief_enabled or local_now.hour < preference.daily_brief_hour:
        return 0
    key = local_now.date().isoformat()
    if notification_exists(db, preference.user_id, "daily_brief", "local_date", key):
        return 0
    unread = db.query(Notification).filter(
        Notification.user_id == preference.user_id,
        Notification.read.is_(False),
    ).all()
    counts: dict[str, int] = {}
    for item in unread:
        counts[item.kind] = counts.get(item.kind, 0) + 1
    message = (
        f"{counts.get('follow_up', 0)} follow-ups, "
        f"{counts.get('interview_reminder', 0)} interview reminders, and "
        f"{counts.get('high_match', 0) + counts.get('saved_search', 0)} job updates need review."
    )
    db.add(Notification(
        user_id=preference.user_id,
        kind="daily_brief",
        title="Your CareerNavIQ daily brief is ready",
        message=message,
        link="/command-center",
        metadata_json={"local_date": key},
    ))
    db.commit()
    return 1


def _create_weekly_report_notification(db: Session, preference: AutomationPreference, local_now: datetime) -> int:
    if not preference.weekly_report_enabled:
        return 0
    if local_now.weekday() != preference.weekly_report_day or local_now.hour < preference.weekly_report_hour:
        return 0
    week_key = f"{local_now.isocalendar().year}-W{local_now.isocalendar().week:02d}"
    if notification_exists(db, preference.user_id, "weekly_report", "week", week_key):
        return 0
    report = build_weekly_report(db, preference.user_id)
    summary = report.get("summary", report)
    applications = summary.get("applications_submitted", summary.get("applications", 0))
    interviews = summary.get("interviews_completed", summary.get("interviews", 0))
    matches = summary.get("matches_generated", summary.get("matches", 0))
    db.add(Notification(
        user_id=preference.user_id,
        kind="weekly_report",
        title="Your weekly career report is ready",
        message=f"This week: {applications} applications, {interviews} interviews, and {matches} job matches recorded.",
        link="/reports/weekly",
        metadata_json={"week": week_key},
    ))
    db.commit()
    return 1


def run_user_automation(db: Session, user_id: int, now_utc: datetime | None = None, *, initial_search: bool = False) -> dict:
    now = _utc_naive(now_utc)
    preference = _ensure_preference(db, user_id)
    local_now = _local_now(preference, now)
    quiet = _in_quiet_hours(local_now.hour, preference.quiet_hours_start, preference.quiet_hours_end)
    categories = preference.notification_categories or {}
    result = {
        "user_id": user_id,
        "timezone": preference.timezone,
        "local_time": local_now.isoformat(),
        "quiet_hours": quiet,
        "searches_run": 0,
        "search_errors": 0,
        "follow_ups_created": 0,
        "interview_reminders_created": 0,
        "daily_briefs_created": 0,
        "weekly_reports_created": 0,
    }

    if not quiet or initial_search:
        searches = db.query(SavedSearch).filter(
            SavedSearch.user_id == user_id,
            SavedSearch.active.is_(True),
        ).all()
        for search in searches:
            if initial_search:
                if search.name not in {"Career assistant: local", "Career assistant: remote"} or search.last_run_at is not None or search.cadence != "daily":
                    continue
                if db.query(Resume).filter(Resume.profile_id == search.profile_id, Resume.is_primary.is_(True)).count() != 1:
                    continue
            elif not _search_due(search, local_now, preference):
                continue
            try:
                run = run_saved_search(db, search, notify=not quiet and bool(categories.get("jobs", True)))
                result["searches_run"] += 1
                log.info("Saved search completed: id=%s matches=%s provider_errors=%s", search.id, run.get("matched_job_count"), len(run.get("errors", [])))
            except Exception:
                db.rollback()
                result["search_errors"] += 1
                log.warning("Saved search failed; see automation status")

    if not quiet and not initial_search:
        created = refresh_smart_notifications(
            db,
            user_id,
            follow_up_days=preference.application_follow_up_days,
            interview_reminder_hours=preference.interview_reminder_hours or [48, 24],
            categories=categories,
        )
        result.update(created)
        result["daily_briefs_created"] = _create_daily_brief_notification(db, preference, local_now)
        result["weekly_reports_created"] = _create_weekly_report_notification(db, preference, local_now)

    return result


def prepare_owner_review_queue(db):
    """Opt-in staging owner only; never sends an application externally."""
    if settings.environment != "staging" or settings.registration_enabled or os.getenv("CAREER_AUTO_PREPARE") != "true":
        return
    users = db.query(User).filter(User.is_active.is_(True)).all()
    if len(users) != 1 or str(users[0].id) != os.getenv("CAREER_AUTO_PREPARE_OWNER_ID"):
        return
    from app.api.routes.career_assistant import prepare_batch
    owner = users[0]
    try:
        score_floor = max(55, min(100, int(os.getenv("CAREER_REVIEW_SCORE_FLOOR", "70"))))
    except ValueError:
        score_floor = 70
    profile_ids = [p.id for p in db.query(CareerProfile).filter(CareerProfile.user_id == owner.id).all()]
    for profile_id in profile_ids:
        try:
            result = prepare_batch(profile_id, score_floor=score_floor, user=owner, db=db)
            log.info("Review queue: profile=%s score_floor=%s prepared=%s skipped=%s submitted=0 audit=%s", profile_id, score_floor, result["prepared_count"], len(result["skipped"]), result["audit"])
        except Exception as exc:
            db.rollback()
            log.warning("Review queue preparation skipped: %s", type(exc).__name__)

def run_automation_cycle(now_utc: datetime | None = None) -> dict:
    global _initial_search_requested
    initial_search = _initial_search_requested
    _initial_search_requested = False
    started = _utc_naive(now_utc)
    _scheduler_state["last_started_at"] = started.isoformat()
    _scheduler_state["last_error"] = None
    db = SessionLocal()
    results: list[dict] = []
    try:
        users = db.query(User).filter(User.is_active.is_(True)).all()
        for user in users:
            try:
                if initial_search:
                    if len(users) != 1:
                        continue
                    results.append(run_user_automation(db, user.id, started, initial_search=True))
                else:
                    results.append(run_user_automation(db, user.id, started))
            except Exception as exc:
                db.rollback()
                results.append({"user_id": user.id, "error": str(exc)})
        if settings.environment=="staging" and not settings.registration_enabled and os.getenv("CAREER_TAMPA_RADIUS_MILES")=="25":
            try:
                from app.services.local_employers import discover_local_employers
                directory=discover_local_employers()
                log.info("Tampa employer directory: %s records; sources=%s",len(directory["entities"]),directory["sources"])
            except Exception as exc:
                log.warning("Local employer discovery failed: %s",type(exc).__name__)
        from app.services.jobspipe_probe import run_probe
        run_probe(db)
        prepare_owner_review_queue(db)
        try:
            freshness = verify_stale_jobs(db)
        except Exception as exc:
            db.rollback()
            freshness = {"checked": 0, "error": str(exc)}
        summary = {
            "users_processed": len(results),
            "searches_run": sum(item.get("searches_run", 0) for item in results),
            "notifications_created": sum(
                item.get("follow_ups_created", 0)
                + item.get("interview_reminders_created", 0)
                + item.get("daily_briefs_created", 0)
                + item.get("weekly_reports_created", 0)
                for item in results
            ),
            "job_freshness": freshness,
            "results": results,
        }
        _scheduler_state["last_result"] = summary
        return summary
    except Exception as exc:
        _scheduler_state["last_error"] = str(exc)
        raise
    finally:
        finished = datetime.utcnow()
        _scheduler_state["last_finished_at"] = finished.isoformat()
        db.close()


def scheduler_status() -> dict:
    next_run = None
    job = scheduler.get_job("career_automation_cycle") if scheduler.running else None
    if job and job.next_run_time:
        next_run = job.next_run_time.isoformat()
    return {
        "running": scheduler.running,
        "next_run_at": next_run,
        **_scheduler_state,
    }


def start_scheduler():
    global _initial_search_requested
    if scheduler.running:
        return
    _initial_search_requested = (settings.environment == "staging" and not settings.registration_enabled and os.getenv("CAREER_FIRST_SEARCH_NOW") == "true")
    immediate = {"next_run_time": datetime.now(timezone.utc)} if (_initial_search_requested or (settings.environment == "staging" and not settings.registration_enabled and os.getenv("CAREER_AUTO_PREPARE") == "true")) else {}
    scheduler.add_job(
        run_automation_cycle,
        "interval",
        minutes=15,
        id="career_automation_cycle",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        **immediate,
    )
    scheduler.start()
    log.info("Career scheduler started; initial search requested=%s", _initial_search_requested)