import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1 import api_router
from app.api.v1.ws import router as ws_router
from app.core.config import settings
from app.core.middleware import SecurityAndRateLimitMiddleware, rate_limiter
from app.db.seed import seed_database
from app.db.session import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.models.campaign import Campaign
from app.services.asterisk import asterisk_service
from app.services.dialer_engine import calculate_pacing_plan
from app.services.ws_manager import ws_manager

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("nextgen_dialer")


async def background_scheduler():
    """Periodic background worker for live campaign pacing telemetry."""
    while True:
        try:
            db = SessionLocal()
            try:
                active_campaigns = (
                    db.query(Campaign)
                    .filter(Campaign.status == "active", Campaign.dialing_mode.in_(["progressive", "predictive"]))
                    .all()
                )
                for camp in active_campaigns:
                    pacing = calculate_pacing_plan(db, camp.tenant_id, camp)
                    await ws_manager.broadcast_to_tenant(
                        camp.tenant_id,
                        "dialer.pacing",
                        pacing,
                        roles={"company_admin", "supervisor"},
                    )
            finally:
                db.close()
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Background scheduler tick error: %s", exc)
        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()

    worker = None
    if settings.APP_ENV != "test" and not os.environ.get("VERCEL"):
        worker = asyncio.create_task(background_scheduler())
    yield
    if worker:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Commercial Multi-Tenant SaaS Call Center Dialer Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SecurityAndRateLimitMiddleware)

app.include_router(api_router, prefix=settings.API_V1_PREFIX)
app.include_router(ws_router)


@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "redis": "connected" if rate_limiter.redis_connected else "fallback",
        "websockets": ws_manager.stats(),
        "asterisk": asterisk_service.get_cached_status(),
    }


# Serve built React frontend on the SAME single URL (both local and Vercel FastAPI runtime)
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith(("api/", "ws", "docs", "redoc", "openapi.json", "health", "assets/")):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(
            str(FRONTEND_DIST / "index.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )
