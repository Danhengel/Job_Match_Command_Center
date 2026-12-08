from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.routes import auth, health, profiles, resumes, dashboard, jobs, job_search_all, job_search_enriched, job_freshness, tailoring, applications, intelligence, automation, recruiting, enterprise
from app.services import job_quality, job_sources
from app.services.scheduler import start_scheduler

# Use one quality-aware dedupe implementation across manual searches,
# saved searches, direct ATS results, and supplemental provider results.
job_sources.dedupe = job_quality.dedupe_rows

app = FastAPI(title=settings.app_name, version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url] + (["http://localhost:3000"] if settings.environment == "development" else []),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(profiles.router)
app.include_router(resumes.router)
app.include_router(dashboard.router)
# Register enriched search first so /api/jobs/search keeps the existing
# frontend contract while adding JobsPipe to the expanded pipeline.
app.include_router(job_search_enriched.router)
app.include_router(job_search_all.router)
app.include_router(job_freshness.router)
app.include_router(jobs.router)

app.include_router(tailoring.router)

app.include_router(applications.router)

app.include_router(intelligence.router)

app.include_router(automation.router)


@app.on_event("startup")
def startup_event():
    from app.services.owner_setup import initialize_owner, update_local_radius
    initialize_owner()
    update_local_radius()
    if settings.scheduler_enabled:
        start_scheduler()

app.include_router(recruiting.router)

app.include_router(enterprise.router)

from app.api.routes import career_assistant
app.include_router(career_assistant.router)

from app.api.routes import submissions
app.include_router(submissions.router)

from app.api.routes import screening
app.include_router(screening.router)

from app.api.routes import assistant_chat
app.include_router(assistant_chat.router)
