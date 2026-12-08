"""Contradicción V/W y alias con sufijo/duda."""

from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.clinical.caratula import alias_visita_exacto, guia_jornada, numero_visita, visita_cierre_semana, visita_extension_inicio
from app.clinical.models import Base, Centro, GuiaDrive


def test_alias_exacto_conserva_sufijo():
    assert alias_visita_exacto("Semana 72 / V20") == "V20"
    assert alias_visita_exacto("V8B?") == "V8B?"
    assert numero_visita("V8B?") == "V8"


def test_w72_cierre_y_extension_v1_tienen_guias_distintas():
    assert visita_cierre_semana("W72 · Cierre") == "Semana 72"
    assert visita_extension_inicio("Extensión · V1 · Inicio")
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora)
        session.add(centro)
        session.flush()
        # Solo la extensión: el cierre W72 usa SEMANA 72=V21 del catálogo operativo.
        session.add(
            GuiaDrive(
                centro_id=centro.id,
                archivo_id="maritime2-ext-demo",
                codigo_protocolo="MARITIME 2 EXTENSION 182",
                nombre="Protocolo MARITIME 2 EXTENSION esquema.docx",
                enlace="https://drive.google.com/file/d/maritime2-ext-demo/view",
                seccion="VISITA 1 ES LA SEMANA 72 DEL VIEJO",
                alias_visita="V1",
                visita_desde=1,
                visita_hasta=1,
                modificado="2026-12-01T00:00:00Z",
                version_declarada="",
                estado="borrador",
                operativa=True,
                procedimientos=[{"orden": 1, "nombre": "CONSULTA EXTENSION", "condicion": ""}],
                creado_en=ahora,
            )
        )
        session.flush()
        cierre = guia_jornada(session, centro.id, "MARITIME -2/184", "W72 · Cierre")
        assert cierre["motivo"] == ""
        assert cierre["procedimientos"]
        assert cierre.get("cargado", {}).get("seccion", "").upper().startswith("SEMANA 72")
        inicio = guia_jornada(session, centro.id, "MARITIME -2/184", "Extensión · V1 · Inicio")
        assert inicio["motivo"] == ""
        assert inicio["procedimientos"] == ["CONSULTA EXTENSION"]
        # No debe caer en la V1 de selección del protocolo base.
        assert all("SELECCI" not in (p or "").upper() for p in inicio["procedimientos"])


def test_v20_w72_queda_pendiente_si_la_semana_no_esta_en_la_seccion():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=datetime.now(timezone.utc))
        session.add(centro)
        session.flush()
        session.add(
            GuiaDrive(
                centro_id=centro.id,
                archivo_id="maritime1-demo",
                codigo_protocolo="MARITIME -1/181",
                nombre="Protocolo MARITIME 1.docx",
                enlace="https://drive.google.com/file/d/maritime1-demo/view",
                seccion="VISITA 20 / Semana 68",
                alias_visita="V20",
                visita_desde=20,
                visita_hasta=20,
                modificado="2026-12-01T00:00:00Z",
                version_declarada="2",
                estado="borrador",
                operativa=True,
                procedimientos=[{"orden": 1, "nombre": "CONSULTA", "condicion": ""}],
                creado_en=datetime.now(timezone.utc),
            )
        )
        session.flush()
        guia = guia_jornada(session, centro.id, "MARITIME -1/181", "Semana 72 / V20")
        assert guia["motivo"] == "Falta confirmar la visita"
        assert "V20" in guia["auditoria"] and "Semana 72" in guia["auditoria"]
        assert guia["procedimientos"] == []


def test_v11_week104_resuelve_si_la_misma_seccion_cubre_ambas():
    """WEEK104 en V12 no vuelve ambigua la V11 que ya declara Semana 104."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    procs_v11 = [
        "CONSULTA",
        "PESO",
        "LAB ayuno",
        "COMPLIANCE",
        "IWRS",
        "APLICACIÓN",
        "Evolucionar ayuno",
    ]
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora)
        session.add(centro)
        session.flush()
        for seccion, alias, desde, lineas in (
            ("V11: (Semana 104, +/-7 días)", "V11", 11, procs_v11),
            ("V12: (Semana 104, +/-7 días) ES TELEFONICA", "V12", 12, ["REPETIR SECUENCIA"]),
        ):
            session.add(
                GuiaDrive(
                    centro_id=centro.id,
                    archivo_id="mk015-demo",
                    codigo_protocolo="MK-TEST-015",
                    nombre="Protocolo MK 015.docx",
                    enlace="https://drive.google.com/file/d/mk015-demo/view",
                    seccion=seccion,
                    alias_visita=alias,
                    visita_desde=desde,
                    visita_hasta=desde,
                    modificado="2026-12-01T00:00:00Z",
                    version_declarada="",
                    estado="borrador",
                    operativa=True,
                    procedimientos=[{"orden": i, "nombre": n, "condicion": ""} for i, n in enumerate(lineas, start=1)],
                    creado_en=ahora,
                )
            )
        session.flush()
        for visita in ("V11 / WEEK 104", "V11/WEEK104", "Semana 104 / V11"):
            guia = guia_jornada(session, centro.id, "MK-TEST-015", visita)
            assert guia["motivo"] == "", visita
            assert len(guia["procedimientos"]) == 7, visita
            assert guia["cargado"]["seccion"].startswith("V11")
