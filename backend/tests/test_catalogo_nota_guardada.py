"""Word → GuiaDrive: la aclaración cortisol se guarda como nota, no como procs de V11."""

from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.clinical.caratula import guia_jornada, secciones_operativas
from app.clinical.catalogo_sync import (
    _aplicar_secciones,
    _secciones_de_lineas,
    leer_notas_protocolo,
)
from app.clinical.models import Base, Centro, GuiaDrive
from tests.test_catalogo_ficticio import _docx
from tests.test_catalogo_nota_cortisol import INICIO, LINEA_CENTRAL, LINEA_V1, LINEA_V34


def _lineas_easi_minimas() -> list[str]:
    return [
        "VISITA 4:",
        *["PROC V4"] * 10,
        "LABO (CKD-EPI) aldosterona,",
        "PRUEBA DE CORTISOL ANTES DE LAS 9:00",
        "VISITA 5:",
        "TELEFONICA",
        "CONSULTA",
        "EA/EAS/EAEI/EP",
        "VISITA 6:",
        *["PROC V6"] * 10,
        "LABO (CKD-EPI) aldosterona,",
        "PRUEBA DE CORTISOL (antes de las 9hs)",
        "VISITA 7:",
        "TELEFONICA",
        "CONSULTA",
        "EA/EAS/EAEI/EP",
        "VISITA 8",
        *["PROC V8"] * 11,
        "VISITA 9:",
        "TELEFONICA",
        "CONSULTA",
        "EA/EAS/EAEI/EP",
        "VISITA 11: TELEFONICA",
        "CONSULTA",
        "EA/EAS/EAEI/EP",
        INICIO,
        LINEA_V1,
        LINEA_V34,
        LINEA_CENTRAL,
    ]


def _guardar(session: Session, centro_id: int, archivo: str, nombre: str, modificado: str, lineas: list[str]) -> None:
    actuales = session.scalars(
        select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.archivo_id == archivo)
    ).all()
    secciones = _secciones_de_lineas(nombre, lineas)
    _aplicar_secciones(session, centro_id, archivo, nombre, modificado, secciones, list(actuales))
    session.flush()


def test_nota_cortisol_se_guarda_y_no_entra_en_v11():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    archivo = "1PhL2FtkVMYnqF0tOji2wyvdh1I36D1h3"
    nombre = "Protocolo EASI 0020 esquema de visitas.docx"
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=datetime.now(timezone.utc))
        session.add(centro)
        session.flush()
        _guardar(session, centro.id, archivo, nombre, "2026-12-06T12:00:00Z", _lineas_easi_minimas())

        v11 = guia_jornada(session, centro.id, "EASI 0020", "V11")
        assert v11["motivo"] == ""
        assert v11["procedimientos"] == ["CONSULTA", "EA/EAS/EAEI/EP"]

        notas = leer_notas_protocolo(session, centro.id, codigo="EASI 0020", archivo_id=archivo)
        assert len(notas) == 1
        assert notas[0]["lineas"] == [INICIO, LINEA_V1, LINEA_V34, LINEA_CENTRAL]
        assert "V1" in notas[0]["alcance"] and "V3" in notas[0]["alcance"]
        assert "central" in notas[0]["alcance"].casefold()

        aliases = {item["alias"] for item in secciones_operativas(session, centro.id, "EASI 0020")}
        assert "NOTA" not in aliases
        assert "V6" in aliases and "V11" in aliases

        v4 = guia_jornada(session, centro.id, "EASI 0020", "V4")["procedimientos"]
        assert len(v4) == 12
        assert any("Cortisol local" in p for p in v4)
        assert guia_jornada(session, centro.id, "EASI 0020", "V5")["procedimientos"] == ["CONSULTA", "EA/EAS/EAEI/EP"]
        v6 = guia_jornada(session, centro.id, "EASI 0020", "V6")["procedimientos"]
        assert len(v6) == 11  # cortisol 09:00 entra en LABO, sin segunda extracción
        assert any(p.upper().startswith("LABO") and "Cortisol sérico" in p for p in v6)
        assert guia_jornada(session, centro.id, "EASI 0020", "V7")["procedimientos"] == ["CONSULTA", "EA/EAS/EAEI/EP"]
        assert len(guia_jornada(session, centro.id, "EASI 0020", "V8")["procedimientos"]) == 11
        assert guia_jornada(session, centro.id, "EASI 0020", "V9")["procedimientos"] == ["CONSULTA", "EA/EAS/EAEI/EP"]

        # Segunda relectura: actualiza, no duplica.
        _guardar(session, centro.id, archivo, nombre, "2026-12-06T13:00:00Z", _lineas_easi_minimas())
        filas_nota = session.scalars(
            select(GuiaDrive).where(
                GuiaDrive.centro_id == centro.id,
                GuiaDrive.archivo_id == archivo,
                GuiaDrive.alias_visita == "NOTA",
            )
        ).all()
        assert len(filas_nota) == 1
        assert filas_nota[0].operativa is True
        assert filas_nota[0].modificado == "2026-12-06T13:00:00Z"
        notas2 = leer_notas_protocolo(session, centro.id, archivo_id=archivo)
        assert len(notas2) == 1
        assert notas2[0]["lineas"] == [INICIO, LINEA_V1, LINEA_V34, LINEA_CENTRAL]
        assert guia_jornada(session, centro.id, "EASI 0020", "V11")["procedimientos"] == ["CONSULTA", "EA/EAS/EAEI/EP"]


def test_relectura_desde_docx_bytes_conserva_nota(monkeypatch):
    """Recorrido cercano a Word: blob docx → secciones → guardado → lectura."""
    from app.clinical.catalogo_sync import _lineas, refrescar_catalogo_operativo
    from tests.test_catalogo_ficticio import _Servicio

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    archivo = "easi-nota-docx-1"
    meta = {
        "id": archivo,
        "name": "Protocolo EASI 0020 esquema de visitas.docx",
        "modifiedTime": "2026-12-06T14:00:00Z",
    }
    blob = _docx(_lineas_easi_minimas())
    assert "Tras una revisión interna" in "\n".join(_lineas(blob))
    monkeypatch.setattr("app.clinical.catalogo_sync._servicio", lambda: _Servicio(meta, blob))
    with Session(engine) as session:
        centro = Centro(codigo="prueba-nota-easi", nombre="Prueba", creado_en=datetime.now(timezone.utc))
        session.add(centro)
        session.flush()
        refrescar_catalogo_operativo(session, centro.id)
        session.flush()
        assert guia_jornada(session, centro.id, "EASI 0020", "V11")["procedimientos"] == ["CONSULTA", "EA/EAS/EAEI/EP"]
        notas = leer_notas_protocolo(session, centro.id, archivo_id=archivo)
        assert len(notas) == 1 and len(notas[0]["lineas"]) == 4
        meta["modifiedTime"] = "2026-12-06T15:00:00Z"
        refrescar_catalogo_operativo(session, centro.id)
        session.flush()
        assert len(leer_notas_protocolo(session, centro.id, archivo_id=archivo)) == 1
        assert session.scalars(select(GuiaDrive).where(GuiaDrive.archivo_id == archivo, GuiaDrive.alias_visita == "NOTA")).all().__len__() == 1
