from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from app.api.v1 import api_router
from app.config.settings import settings
from app.core.logging import configure_logging, log
from app.core.rate_limit import limiter
from app.core.security_headers import SecurityHeadersMiddleware
from app.core.sentry import init_sentry
from app.core.startup_checks import run_startup_checks
from app.core import ehr_audit  # noqa: F401
from app.database.database import engine, init_db
from app.services.scheduler_service import start_scheduler, stop_scheduler
from app.utils.bootstrap import ensure_first_admin

configure_logging()
init_sentry()

@asynccontextmanager
async def lifespan(app: FastAPI):
    run_startup_checks()
    init_db()
    ensure_first_admin()
    start_scheduler()
    log.info("app_started", env=settings.ENVIRONMENT, version="5.1.0")
    yield
    stop_scheduler()

_is_prod = (settings.ENVIRONMENT or "").strip().lower() in ("production", "staging", "prod")

def _check_database() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        log.warning("healthcheck_database_failed")
        return False

def _check_redis() -> bool:
    if not settings.REDIS_URL:
        return False
    try:
        import redis as redis_lib
        client = redis_lib.from_url(
            settings.REDIS_URL,
            socket_connect_timeout=settings.HEALTHCHECK_REDIS_TIMEOUT_SECONDS,
            socket_timeout=settings.HEALTHCHECK_REDIS_TIMEOUT_SECONDS,
            health_check_interval=30,
        )
        client.ping()
        client.close()
        return True
    except Exception:
        log.warning("healthcheck_redis_failed")
        return False

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="5.1.0",
    description="Clinix Health Suite — international multi-tenant clinic management platform",
    openapi_url=None if _is_prod else f"{settings.API_V1_PREFIX}/openapi.json",
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    lifespan=lifespan,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With"],
    max_age=600,
)
app.include_router(api_router, prefix=settings.API_V1_PREFIX)

@app.api_route("/health/live", methods=["GET", "HEAD"], tags=["meta"])
def liveness():
    return {"status": "alive"}

@app.api_route("/health/ready", methods=["GET", "HEAD"], tags=["meta"])
def readiness():
    db_ok = _check_database()
    redis_ok = _check_redis()
    redis_required = _is_prod
    ready = db_ok and (redis_ok or not redis_required)
    payload = {
        "status": "ready" if ready else "not_ready",
        "database": db_ok,
        "redis": redis_ok,
        "redis_required": redis_required,
        "version": "5.1.0",
    }
    return JSONResponse(payload, status_code=200 if ready else 503)

@app.api_route("/health", methods=["GET", "HEAD"], tags=["meta"])
def health():
    db_ok = _check_database()
    redis_ok = _check_redis()
    overall = "ok" if (db_ok and redis_ok) else "degraded"
    result = {"status": overall, "database": db_ok, "redis": redis_ok, "version": "5.1.0"}
    if not _is_prod:
        result["env"] = settings.ENVIRONMENT
    return result
