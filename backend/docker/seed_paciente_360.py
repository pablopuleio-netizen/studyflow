"""Semilla sintética anonimizada para capturas de Paciente 360° (dev)."""
import os
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.clinical.database import engine_for, fijar_centro
from app.clinical.historico import importar_capturas
from app.clinical.models import Centro


def main() -> None:
    # Usuario de migración: sin RLS forzada para semilla de desarrollo.
    url = os.getenv("CLINICAL_MIGRATION_URL") or os.getenv("CLINICAL_DATABASE_URL")
    Session = sessionmaker(bind=engine_for(url), autoflush=False, expire_on_commit=False)
    paquetes = []
    base = [
        ("V1", "3601", "2026-01-07", "80", "120", True, "08:00", None),
        ("V2", "3602", "2026-02-07", "81", "118", False, "08:10", "No"),
        ("V3", "3603", "2026-03-07", "83", "122", False, "08:05", "Sí"),
        ("V4", "3604", "2026-04-07", "79.5", "119", False, None, None),
        ("V5", "3605", "2026-05-07", "78", "117", False, "08:00", "No"),
    ]
    for visita, vid, fecha, peso, sis, basal, fci, ea in base:
        forms = [
            {
                "nombre": "Datos Antropométricos",
                "campos": [
                    {"id": f"p-{vid}", "etiqueta": "Peso", "unidad": "kg", "valor": peso},
                    {"id": f"t-{vid}", "etiqueta": "Talla", "unidad": "cm", "valor": "170"},
                    {"id": f"c-{vid}", "etiqueta": "Cintura", "unidad": "cm", "valor": str(90 + int(vid[-1]))},
                ],
            },
            {
                "nombre": "Signos vitales",
                "tomas": [
                    {
                        "numero": 1,
                        "hora": "09:00",
                        "sistolica": sis,
                        "diastolica": "80",
                        "fc": "72",
                        "posicion": "sentado",
                        "ids": [f"h1-{vid}", f"s1-{vid}", f"d1-{vid}", f"f1-{vid}"],
                    },
                    {
                        "numero": 2,
                        "hora": "09:05",
                        "sistolica": str(int(float(sis)) - 2),
                        "diastolica": "78",
                        "fc": "70",
                        "posicion": "sentado",
                        "ids": [f"h2-{vid}", f"s2-{vid}", f"d2-{vid}", f"f2-{vid}"],
                    },
                ],
            },
        ]
        if fci:
            forms.append({
                "nombre": "Proceso de toma del consentimiento informado",
                "campos": [{
                    "id": f"fci-{vid}",
                    "etiqueta": "Horario de inicio de lectura del consentimiento",
                    "valor": fci,
                }],
            })
        if ea is not None:
            forms.append({
                "nombre": "Eventos Adversos",
                "campos": [{
                    "id": f"ea-{vid}",
                    "etiqueta": "El paciente tuvo algún evento adverso",
                    "valor": ea,
                }],
            })
        elif visita == "V4":
            forms.append({
                "nombre": "Eventos Adversos",
                "campos": [{
                    "id": f"ea-{vid}",
                    "etiqueta": "El paciente tuvo algún evento adverso",
                    "valor": "",
                }],
            })
        paquetes.append({
            "protocolo": "GZVA",
            "participante": "DEMO-360",
            "visita": visita,
            "visita_id": vid,
            "fecha": fecha,
            "basal": basal,
            "fuente": "demo",
            "captura": {"formularios": forms},
        })

    paquetes.append({
        "protocolo": "GZVA",
        "participante": "DEMO-PARCIAL",
        "fuente": "demo",
        "visita": "V1",
        "visita_id": "p1",
        "fecha": "2026-06-01",
        "captura": {
            "formularios": [{
                "nombre": "Signos vitales",
                "tomas": [{
                    "numero": 1,
                    "hora": "10:00",
                    "sistolica": "125",
                    "diastolica": "82",
                    "fc": "68",
                    "ids": ["h", "s", "d", "f"],
                }],
            }],
        },
    })
    paquetes.append({
        "protocolo": "GZVA",
        "participante": "DEMO-TEL",
        "visita": "V-TEL",
        "visita_id": "tel1",
        "fecha": "2026-07-01",
        "rol_visita": "telefonica",
        "fuente": "demo",
        "captura": {
            "formularios": [{
                "nombre": "Eventos Adversos telefónico",
                "campos": [{
                    "id": "ea-tel",
                    "etiqueta": "El paciente tuvo algún evento adverso",
                    "valor": "No",
                }],
            }],
        },
    })
    paquetes.append({
        "protocolo": "GZVA",
        "participante": "DEMO-UNO",
        "visita": "V1",
        "visita_id": "u1",
        "fecha": "2026-08-01",
        "fuente": "demo",
        "captura": {
            "formularios": [
                {
                    "nombre": "Datos Antropométricos",
                    "campos": [{"id": "pu", "etiqueta": "Peso", "unidad": "kg", "valor": "70"}],
                },
                {
                    "nombre": "Signos vitales",
                    "tomas": [{
                        "numero": 1,
                        "hora": "09:00",
                        "sistolica": "110",
                        "diastolica": "70",
                        "fc": "65",
                        "ids": ["hu", "su", "du", "fu"],
                    }],
                },
            ],
        },
    })

    session = Session()
    try:
        centro = session.scalar(select(Centro).limit(1))
        if centro is None:
            centro = Centro(codigo="82687", nombre="Demo", creado_en=datetime.now(timezone.utc))
            session.add(centro)
            session.flush()
        fijar_centro(session, centro.id)
        out = importar_capturas(session, centro.id, paquetes)
        corr = {
            "protocolo": "GZVA",
            "participante": "DEMO-360",
            "visita": "V5",
            "visita_id": "3605",
            "fecha": "2026-05-07",
            "fuente": "demo",
            "captura": {
                "formularios": [
                    {
                        "nombre": "Datos Antropométricos",
                        "campos": [
                            {"id": "p-3605", "etiqueta": "Peso", "unidad": "kg", "valor": "77.5"},
                            {"id": "t-3605", "etiqueta": "Talla", "unidad": "cm", "valor": "170"},
                            {"id": "c-3605", "etiqueta": "Cintura", "unidad": "cm", "valor": "95"},
                        ],
                    },
                    {
                        "nombre": "Signos vitales",
                        "tomas": [
                            {
                                "numero": 1,
                                "hora": "09:00",
                                "sistolica": "117",
                                "diastolica": "80",
                                "fc": "72",
                                "posicion": "sentado",
                                "ids": ["h1-3605", "s1-3605", "d1-3605", "f1-3605"],
                            },
                            {
                                "numero": 2,
                                "hora": "09:05",
                                "sistolica": "115",
                                "diastolica": "78",
                                "fc": "70",
                                "posicion": "sentado",
                                "ids": ["h2-3605", "s2-3605", "d2-3605", "f2-3605"],
                            },
                        ],
                    },
                    {
                        "nombre": "Eventos Adversos",
                        "campos": [{
                            "id": "ea-3605",
                            "etiqueta": "El paciente tuvo algún evento adverso",
                            "valor": "No",
                        }],
                    },
                ],
            },
        }
        out2 = importar_capturas(session, centro.id, [corr])
        session.commit()
        print({"centro": centro.id, "import": out, "corr": out2})
    finally:
        session.close()


if __name__ == "__main__":
    main()
