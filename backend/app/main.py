"""
SentinelAI FastAPI entrypoint.
"""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.database import Base, engine
from app.routers import auth, demobot, scans

# Create tables on startup for local/dev use. In production at real scale
# you'd use Alembic migrations instead of create_all.
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="SentinelAI",
    version="0.2.0",
    description="Automated red-teaming for AI chatbots — attack, judge, report.",
)

# CORS: wide open for local dev; set CORS_ORIGINS in .env to a comma-separated
# list of your real frontend domain(s) before deploying publicly.
if settings.CORS_ORIGINS.strip() == "*":
    allow_origins = ["*"]
else:
    allow_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(demobot.router)
app.include_router(scans.router)


@app.get("/health")
def health():
    return {"status": "ok", "env": settings.ENV}


# --------------------------------------------------------------------------
# Serve the dashboard (single-page frontend) at "/", if it's present.
# The API itself still lives under /auth, /scans, /demobot, /docs as normal.
# --------------------------------------------------------------------------
_FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "frontend")
if os.path.isdir(_FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=_FRONTEND_DIR, html=True), name="frontend")
