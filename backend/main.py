import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend import auth
from backend.ai.router import router as ai_router
from backend.db import ON_VERCEL, ROOT, engine, init_db
from backend.errors import ApiError
from backend.models import User
from backend.routers import applications, audit, decisions, entities, evaluations, interviews, postings, requests


def ensure_db() -> None:
    """Create tables and seed on first run: demo-ready without any manual step (idempotent)."""
    init_db()
    with Session(engine) as s:
        empty = s.exec(select(User)).first() is None
    if empty:
        from backend.seed import reset_and_seed
        reset_and_seed()


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_db()
    yield


if ON_VERCEL:  # serverless cold start: make sure the instance's /tmp database exists before the first request
    ensure_db()


app = FastAPI(title="Doxa Recruitment API", version="1.0", lifespan=lifespan,
              description="9-step recruitment workflow. All status changes go through workflow.advance.")
origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(ApiError)
async def api_error(_: Request, e: ApiError):
    body = {"detail": e.detail, "code": e.code}
    if e.fields:
        body["fields"] = e.fields
    return JSONResponse(body, status_code=e.status)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, e: RequestValidationError):
    fields = {}
    for err in e.errors():
        loc = [str(x) for x in err.get("loc", []) if x not in ("body", "query", "path")]
        fields[".".join(loc) or "body"] = err.get("msg", "Invalid value")
    return JSONResponse({"detail": "Invalid input", "code": "validation_error", "fields": fields}, status_code=422)


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, e: StarletteHTTPException):
    return JSONResponse({"detail": e.detail, "code": f"http_{e.status_code}"}, status_code=e.status_code)


for r in (auth.router, requests.router, postings.router, applications.router, interviews.router,
          evaluations.router, decisions.router, entities.router, audit.router, ai_router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True}


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
