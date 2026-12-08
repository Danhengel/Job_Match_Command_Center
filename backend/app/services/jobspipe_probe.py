"""One-time owner-authorized smoke test; never submits applications."""
import logging
import os
from app.core.config import settings
from app.models.user import User
from app.models.automation import SavedSearch
from app.services import jobspipe_source, cache_service
from app.services.saved_search_runner import run_saved_search
from app.services.search_scope import in_saved_scope

log=logging.getLogger("uvicorn.error")
KEY="career:jobspipe-probe:v1"

def run_probe(db):
    if settings.environment!="staging" or settings.registration_enabled or os.getenv("CAREER_JOBSPIPE_PROBE")!="true" or not jobspipe_source.configured():
        return
    if cache_service.get_json(KEY):
        return
    users=db.query(User).filter(User.is_active.is_(True)).all()
    if len(users)!=1 or str(users[0].id)!=os.getenv("CAREER_AUTO_PREPARE_OWNER_ID"):
        return
    # Mark before requests so that a restart does not repeatedly spend credits.
    cache_service.set_json(KEY,{"started":True},86400*30)
    searches=db.query(SavedSearch).filter(SavedSearch.user_id==users[0].id,SavedSearch.active.is_(True)).all()
    for search in searches:
        if search.name not in {"Career assistant: local","Career assistant: remote"}:
            continue
        rows=[]
        statuses=[]
        errors=[]
        for source in ("linkedin","indeed"):
            try:
                found=jobspipe_source.jobs(search.titles,search.location,[source],5,False)
                accepted=[row for row in found if in_saved_scope(row,search.name,search.location)]
                rows.extend(accepted)
                statuses.append({"source":source,"returned":len(found),"accepted":len(accepted)})
            except Exception as exc:
                # Report HTTP status without printing headers, credentials or response bodies.
                response=getattr(getattr(exc,"last_attempt",None),"exception",lambda:exc)()
                code=getattr(getattr(response,"response",None),"status_code",None)
                statuses.append({"source":source,"error":type(response).__name__,"http_status":code})
                errors.append(f"{source}: smoke test failed ({type(response).__name__})")
        unique=list({r["provider_key"]:r for r in rows}.values())
        if unique:
            # Do not mark today's normal full search as completed by this smoke test.
            previous=search.last_run_at
            try:
                run_saved_search(db,search,notify=False,collection_override={"rows":unique,"raw_count":len(rows),"errors":errors,"searched_sources":["LinkedIn","Indeed"],"source_status":statuses,"coverage_notes":["Limited connection test"]})
                search.last_run_at=previous
                db.commit()
            except Exception as exc:
                db.rollback()
                log.warning("JobsPipe test import failed: %s",type(exc).__name__)
        log.info("JobsPipe connection test: search=%s sources=%s",search.id,statuses)
