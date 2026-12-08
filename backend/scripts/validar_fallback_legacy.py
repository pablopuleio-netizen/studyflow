"""Probar fallback semántico en QA: origen_id temporalmente no candidato (rollback)."""
from datetime import datetime, timezone

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.clinical.historico import importar_capturas, _buscar_fila_semantica
from app.clinical.models import MedicionHistorica
from app.clinical.protocolo_identidad import resolver_protocolo


def main() -> None:
    engine = create_engine("postgresql+psycopg://studyflow:studyflow@127.0.0.1:5433/studyflow_clinical")
    with Session(engine) as session:
        session.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        peso = session.scalar(
            select(MedicionHistorica).where(
                MedicionHistorica.centro_id == 7,
                MedicionHistorica.participante == "J2A-MC-GZVA-82687-10887",
                MedicionHistorica.variable == "peso",
                MedicionHistorica.protocolo == "02",
            )
        )
        assert peso is not None
        origen_real = peso.origen_id
        peso.origen_id = "legacy-test-sin-formato"
        session.flush()
        identidad = resolver_protocolo(session, 7, "J2A-MC-GZVA")
        found = _buscar_fila_semantica(
            session, 7, identidad, peso.participante, peso.visita_origen, "peso", None
        )
        print("semantica", found.id if found else None, found.origen_id if found else None)
        paquete = {
            "protocolo": "J2A-MC-GZVA",
            "participante": peso.participante,
            "visita": peso.visita,
            "visita_id": peso.visita_origen,
            "fecha": (peso.fecha_clinica or peso.fecha).isoformat() if (peso.fecha_clinica or peso.fecha) else None,
            "fuente": "alpha",
            "observado_en": datetime.now(timezone.utc).isoformat(),
            "captura": {
                "formularios": [
                    {
                        "nombre": "Datos Antropométricos",
                        "campos": [{"id": peso.referencia_alpha, "etiqueta": "Peso", "unidad": "kg", "valor": peso.valor}],
                    }
                ]
            },
        }
        antes = session.query(MedicionHistorica).filter_by(participante=peso.participante, variable="peso").count()
        out = importar_capturas(session, 7, [paquete])
        despues = session.query(MedicionHistorica).filter_by(participante=peso.participante, variable="peso").count()
        session.rollback()
        print("informe", out, "pesos", antes, "->", despues)
        assert out["creados"] == 0
        assert despues == antes
        print("OK fallback semántico; origen restaurado por rollback a", origen_real)


if __name__ == "__main__":
    main()
