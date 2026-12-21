import os
from pathlib import Path

from dotenv import load_dotenv
from sqlmodel import Session, SQLModel, create_engine

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _resolve(value: str, default: str) -> Path:
    p = Path(value or default)
    return p if p.is_absolute() else (ROOT / p).resolve()


ON_VERCEL = bool(os.getenv("VERCEL"))  # serverless hosting: only /tmp is writable, each instance seeds its own demo DB

_url = os.getenv("DATABASE_URL") or ("sqlite:////tmp/doxa.db" if ON_VERCEL else "sqlite:///./app.db")
if _url.startswith("sqlite:///./"):  # relative path -> anchor at project root, whatever the cwd
    _url = "sqlite:///" + str(_resolve(_url[len("sqlite:///"):], "app.db")).replace("\\", "/")

UPLOAD_DIR = _resolve(os.getenv("UPLOAD_DIR") or ("/tmp/uploads" if ON_VERCEL else "./uploads"), "uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

engine = create_engine(_url, connect_args={"check_same_thread": False})


def init_db() -> None:
    from backend import models  # noqa: F401  (register tables)
    SQLModel.metadata.create_all(engine)


def drop_all() -> None:
    from backend import models  # noqa: F401
    SQLModel.metadata.drop_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
