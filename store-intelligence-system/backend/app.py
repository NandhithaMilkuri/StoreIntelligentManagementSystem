"""
Store Intelligence System – FastAPI application entry point.

Run locally:
    uvicorn backend.app:app --reload --host 0.0.0.0 --port 8000

The dashboard (frontend/index.html) is served as a static file at /.
"""

import os
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from backend.routes import router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s – %(message)s",
)
logger = logging.getLogger(__name__)

# ── Shared mutable state (updated by the detection pipeline via background task)
shared_state: dict = {
    "total_visitors": 0,
    "active_customers": 0,
    "crowd_alerts": 0,
    "avg_dwell_seconds": 0,
    "revenue_today": 48320,  # seeded from uploaded Brigade Bangalore data
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀  Store Intelligence System starting …")
    yield
    logger.info("🛑  Store Intelligence System shutting down.")


app = FastAPI(
    title="Store Intelligence System",
    description="AI-powered retail analytics platform for Brigade Road, Bangalore",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS (allow dashboard to call the API from any origin in dev) ──────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API routes ─────────────────────────────────────────────────────────────────
app.include_router(router, prefix="")

# ── Static files (dashboard) ──────────────────────────────────────────────────
_frontend_dir = Path(__file__).parent.parent / "frontend"
if _frontend_dir.exists():
    app.mount("/static", StaticFiles(directory=str(_frontend_dir)), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_dashboard():
        return FileResponse(str(_frontend_dir / "index.html"))

else:
    @app.get("/", include_in_schema=False)
    async def root():
        return {"message": "Store Intelligence System API", "docs": "/docs"}


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health", tags=["ops"])
async def health():
    from backend.database import MONGO_AVAILABLE
    return {
        "status": "ok",
        "mongo": "connected" if MONGO_AVAILABLE else "demo_mode",
        "shared_state": shared_state,
    }
