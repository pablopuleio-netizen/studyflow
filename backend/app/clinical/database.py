import os
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

CLINICAL_DATABASE_URL = os.getenv(
    "CLINICAL_DATABASE_URL",
    "postgresql+psycopg://studyflow:studyflow@localhost:5432/studyflow_clinical",
)


def engine_for(url: str | None = None):
    return create_engine(url or CLINICAL_DATABASE_URL, pool_pre_ping=True)


SessionLocal = sessionmaker(bind=engine_for(), autoflush=False, expire_on_commit=False)


def fijar_centro(session: Session, centro_id: int) -> None:
    """Activa la política de fila de PostgreSQL para esta transacción."""
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("SELECT set_config('app.centro_id', :centro, true)"), {"centro": str(centro_id)})


def session_scope() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def postgres_status(url: str | None = None) -> dict:
    """Intenta una conexión real. No convierte un fallo en conectado."""
    target = url or CLINICAL_DATABASE_URL
    try:
        engine = engine_for(target)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        return {"connected": False, "reason": type(exc).__name__}
    return {"connected": True, "reason": None}
