from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.orm import Session
from fastapi import Depends
from app.db.session import get_db

router = APIRouter(prefix="/api", tags=["Health"])

@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


@router.get("/readiness")
def readiness(db: Session = Depends(get_db)):
    """Check dependencies and migration head without returning credentials."""
    from pathlib import Path
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from redis import Redis
    from fastapi import HTTPException
    from app.core.config import settings
    try:
        root = Path(__file__).resolve().parents[3]
        cfg = Config(str(root / "alembic.ini"))
        cfg.set_main_option("script_location", str(root / "alembic"))
        expected = ScriptDirectory.from_config(cfg).get_current_head()
        actual = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        if actual != expected:
            raise RuntimeError("migration mismatch")
        with Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2) as cache:
            if not cache.ping():
                raise RuntimeError("cache unavailable")
    except Exception:
        raise HTTPException(503, "Dependencies or migrations are not ready")
    return {"status": "ready", "database": "connected", "redis": "connected", "migrations": "current"}
