"""Reimportar un paquete J2A sobre filas 02 existentes: 0 creados esperados (rollback al final)."""
from datetime import datetime, timezone

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.clinical.historico import importar_capturas
from app.clinical.models import MedicionHistorica


def main() -> None:
    engine = create_engine("postgresql+psycopg://studyflow:studyflow@127.0.0.1:5433/studyflow_clinical")
    with Session(engine) as session:
        session.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        part = "J2A-MC-GZVA-82687-10293"
        filas = list(
            session.scalars(
                select(MedicionHistorica).where(
                    MedicionHistorica.centro_id == 7,
                    MedicionHistorica.participante == part,
                    MedicionHistorica.protocolo == "02",
                    MedicionHistorica.visita_origen == "7252",
                )
            )
        )
        print("filas_02", len(filas))
        if not filas:
            raise SystemExit("sin filas 02 de control")
        # Armar captura mínima con los valores ya guardados.
        peso = next(f for f in filas if f.variable == "peso")
        sist = next(f for f in filas if f.variable == "pa_sistolica" and f.toma == 1)
        diast = next(f for f in filas if f.variable == "pa_diastolica" and f.toma == 1)
        fc = next(f for f in filas if f.variable == "fc" and f.toma == 1)
        antes = session.query(MedicionHistorica).filter_by(participante=part).count()
        paquete = {
            "protocolo": "J2A-MC-GZVA",
            "participante": part,
            "visita": peso.visita,
            "visita_id": "7252",
            "fecha": (peso.fecha_clinica or peso.fecha).isoformat() if (peso.fecha_clinica or peso.fecha) else None,
            "fuente": "alpha",
            "observado_en": datetime.now(timezone.utc).isoformat(),
            "captura": {
                "formularios": [
                    {
                        "nombre": "Datos Antropométricos",
                        "campos": [
                            {"id": peso.referencia_alpha, "etiqueta": "Peso", "unidad": "kg", "valor": peso.valor},
                        ],
                    },
                    {
                        "nombre": "Signos vitales",
                        "tomas": [
                            {
                                "numero": 1,
                                "hora": sist.hora or "09:10",
                                "sistolica": sist.valor,
                                "diastolica": diast.valor,
                                "fc": fc.valor,
                                "ids": [sist.referencia_alpha, sist.referencia_alpha, diast.referencia_alpha, fc.referencia_alpha],
                            }
                        ],
                    },
                ]
            },
        }
        out = importar_capturas(session, 7, [paquete])
        despues = session.query(MedicionHistorica).filter_by(participante=part).count()
        session.rollback()
        print("informe", out)
        print("filas_antes", antes, "filas_despues_sin_commit", despues)
        assert out["creados"] == 0, out
        assert despues == antes
        assert out["actualizados"] == 0, out
        assert out["sin_cambio"] >= 4, out
        print("OK reimport J2A sobre 02 sin crear filas ni revisiones")


if __name__ == "__main__":
    main()
