from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Job Match Command Center"
    environment: str = "development"
    secret_key: str = "replace-this-secret"
    database_url: str = "postgresql+psycopg://jobmatch:jobmatch@db:5432/jobmatch"
    frontend_url: str = "http://localhost:3000"
    access_token_minutes: int = 1440
    registration_enabled: bool = True
    career_setup_code: str = ""
    scheduler_enabled: bool = True
    redis_url: str = "redis://redis:6379/0"
    rapidapi_key: str = ""
    brave_search_api_key: str = ""
    usajobs_api_key: str = ""
    usajobs_email: str = ""
    careeronestop_user_id: str = ""
    careeronestop_api_token: str = ""
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""
    jooble_api_key: str = ""
    password_reset_recovery_key: str = ""
    password_reset_recovery_email: str = ""
    password_reset_recovery_expires_at: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
if settings.environment != 'development' and (len(settings.secret_key) < 32 or settings.secret_key == 'replace-this-secret'):
    raise RuntimeError('A strong SECRET_KEY is required outside development')
