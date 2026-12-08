"""Motor y sesiones de studyflow_alpha. No reutiliza el engine clínico."""

import os
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

ALPHA_DATABASE_URL = os.getenv(
    "ALPHA_DATABASE_URL",
    "postgresql+psycopg://studyflow_alpha_app:studyflow@localhost:5433/studyflow_alpha",
)
ALPHA_MIGRATION_URL = os.getenv(
    "ALPHA_MIGRATION_URL",
    "postgresql+psycopg://studyflow:studyflow@localhost:5433/studyflow_alpha",
)


def engine_for(url: str | None = None):
    return create_engine(url or ALPHA_DATABASE_URL, pool_pre_ping=True)


SessionLocal = sessionmaker(bind=engine_for(), autoflush=False, expire_on_commit=False)


def session_scope() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def sesion_alpha():
    yield from session_scope()


def postgres_status(url: str | None = None) -> dict:
    target = url or ALPHA_DATABASE_URL
    try:
        with engine_for(target).connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        return {"connected": False, "reason": type(exc).__name__}
    return {"connected": True, "reason": None}


def asegurar_base(admin_url: str | None = None) -> None:
    """Crea studyflow_alpha y el rol app si faltan. Solo con URL de superusuario."""
    admin = admin_url or os.getenv("CLINICAL_MIGRATION_URL") or "postgresql+psycopg://studyflow:studyflow@localhost:5433/studyflow_clinical"
    if "://" not in admin or admin.startswith("sqlite"):
        return
    raiz = admin.rsplit("/", 1)[0] + "/postgres"
    engine = create_engine(raiz, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        existe = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = 'studyflow_alpha'")).scalar()
        if not existe:
            conn.execute(text("CREATE DATABASE studyflow_alpha"))
        rol = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = 'studyflow_alpha_app'")).scalar()
        if not rol:
            conn.execute(text("CREATE ROLE studyflow_alpha_app LOGIN PASSWORD 'studyflow'"))
        conn.execute(text("GRANT CONNECT ON DATABASE studyflow_alpha TO studyflow_alpha_app"))
        conn.execute(text("GRANT ALL PRIVILEGES ON DATABASE studyflow_alpha TO studyflow"))
    alpha = create_engine(ALPHA_MIGRATION_URL, isolation_level="AUTOCOMMIT")
    with alpha.connect() as conn:
        conn.execute(text("GRANT USAGE ON SCHEMA public TO studyflow_alpha_app"))
        conn.execute(text("GRANT CREATE ON SCHEMA public TO studyflow"))
