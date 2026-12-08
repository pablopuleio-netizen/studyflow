from datetime import datetime, timezone

from sqlalchemy import text

from app.clinical.auditoria_motor import evaluar_y_materializar
from app.clinical.database import SessionLocal, fijar_centro


def main() -> None:
    s = SessionLocal()
    try:
        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        fijar_centro(s, 7)
        n = s.execute(text("SELECT count(*) FROM medicion_historica WHERE fuente='demo'")).scalar()
        print("demo_mediciones", n)
        t0 = datetime.now(timezone.utc)
        r = evaluar_y_materializar(s, 7, protocolo="QA-AUDIT")
        s.commit()
        ms = (datetime.now(timezone.utc) - t0).total_seconds() * 1000
        print(f"evaluar_ms={ms:.0f}", r)
        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        h = s.execute(text("SELECT count(*) FROM hallazgo_clinico WHERE vigencia='vigente'")).scalar()
        print("hallazgos_vigentes", h)
    finally:
        s.close()


if __name__ == "__main__":
    main()
