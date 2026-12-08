"""Regresión GZVA V4: 7 procedimientos operativos; archivo 1OFHk fuera de operativa."""

from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.clinical.caratula import guia_jornada
from app.clinical.models import Base, Centro, GuiaDrive


def test_gzva_v4_resuelve_siete_procedimientos_sin_1ofhk():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    procs = [
        "AES",
        "Cuestionarios TABLET C-SSRS, PHQ-9.",
        "CONSULTA",
        "Capacitación estilo de vida",
        "LABO PK",
        "IWRS/ DISPENSA",
        "COMPLIANCE",
    ]
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora)
        session.add(centro)
        session.flush()
        session.add(
            GuiaDrive(
                centro_id=centro.id,
                archivo_id="1r1Ts_uV-Q8axTpUpCs4a9MywQjGus21l",
                codigo_protocolo="GZVA",
                nombre="Protocolo GZVA.docx",
                enlace="https://drive.google.com/file/d/1r1Ts_uV-Q8axTpUpCs4a9MywQjGus21l/view",
                seccion="Visita 4:",
                alias_visita="V4",
                visita_desde=4,
                visita_hasta=4,
                modificado="2026-12-01T00:00:00Z",
                version_declarada="",
                estado="borrador",
                operativa=True,
                procedimientos=[{"orden": i, "nombre": n, "condicion": ""} for i, n in enumerate(procs, start=1)],
                creado_en=ahora,
            )
        )
        session.add(
            GuiaDrive(
                centro_id=centro.id,
                archivo_id="1OFHk-demo",
                codigo_protocolo="GZVA",
                nombre="Protocolo GZVA viejo.docx",
                enlace="https://drive.google.com/file/d/1OFHk-demo/view",
                seccion="Visita 4:",
                alias_visita="V4",
                visita_desde=4,
                visita_hasta=4,
                modificado="2026-01-01T00:00:00Z",
                version_declarada="",
                estado="borrador",
                operativa=False,
                procedimientos=[{"orden": 1, "nombre": "OBSOLETO", "condicion": ""}],
                creado_en=ahora,
            )
        )
        session.flush()
        guia = guia_jornada(session, centro.id, "GZVA", "V4")
        assert guia["motivo"] == ""
        assert len(guia["procedimientos"]) == 7
        assert "OBSOLETO" not in guia["procedimientos"]
