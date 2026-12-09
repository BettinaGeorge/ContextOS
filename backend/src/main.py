import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.errors import register_exception_handlers
from src.core.config import get_settings
from src.core.job_worker import start_job_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Vercel sets VERCEL=1. Its functions freeze between requests, so a
    # polling loop can't run there; POST /ingest/work drives jobs instead
    # (ADR-009). Locally the in-process worker still runs as before.
    if os.environ.get("VERCEL"):
        yield
        return
    worker_task = start_job_worker()
    yield
    worker_task.cancel()


app = FastAPI(title="ContextOS API", lifespan=lifespan)
register_exception_handlers(app)


@app.middleware("http")
async def strip_vercel_api_prefix(request, call_next):
    # On Vercel the frontend and backend share one domain and the backend is
    # reached at /api/* (vercel.json, ADR-009). Vercel forwards the original
    # path, so drop the prefix here rather than mounting every route twice.
    path = request.scope["path"]
    if path == "/api" or path.startswith("/api/"):
        request.scope["path"] = path[len("/api") :] or "/"
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from src.api.ask import router as ask_router  # noqa: E402
from src.api.auth import router as auth_router  # noqa: E402
from src.api.connectors import router as connectors_router  # noqa: E402
from src.api.coverage import router as coverage_router  # noqa: E402

# Importing api.ingest also runs services.ingestion_svc at module load time,
# which registers its job handlers with the worker (T022/T039) — this must
# happen before the lifespan's start_job_worker() call above runs the loop.
from src.api.ingest import router as ingest_router  # noqa: E402
from src.api.workspaces import router as workspaces_router  # noqa: E402

app.include_router(auth_router)
app.include_router(workspaces_router)
app.include_router(connectors_router)
app.include_router(ingest_router)
app.include_router(ask_router)
app.include_router(coverage_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
