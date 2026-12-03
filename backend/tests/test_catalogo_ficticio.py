import io
import zipfile
from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.clinical.caratula import guia_jornada
from app.clinical.catalogo_sync import refrescar_catalogo_operativo
from app.clinical.models import Base, Centro, GuiaDrive


def _docx(lineas: list[str]) -> bytes:
    parrafos = "".join(f"<w:p><w:r><w:t>{linea}</w:t></w:r></w:p>" for linea in lineas)
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{parrafos}</w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as paquete:
        paquete.writestr("word/document.xml", xml)
    return buffer.getvalue()


class _Medio:
    def __init__(self, blob: bytes):
        self.blob = blob

    def execute(self):
        return self.blob


class _Lista:
    def __init__(self, files: list[dict]):
        self.files = files

    def execute(self):
        return {"files": self.files}


class _Archivos:
    def __init__(self, meta: dict, blob: bytes):
        self.meta = meta
        self.blob = blob

    def list(self, **_kwargs):
        return _Lista([self.meta])

    def get_media(self, fileId: str):
        assert fileId == self.meta["id"]
        return _Medio(self.blob)


class _Servicio:
    def __init__(self, meta: dict, blob: bytes):
        self._archivos = _Archivos(meta, blob)

    def files(self):
        return self._archivos


def test_un_archivo_ficticio_actualiza_el_texto_sin_duplicar(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    anterior = "ECG de prueba FICTICIO"
    nuevo = "ECG de prueba FICTICIO actualizado"
    archivo = "ficticio-esquema-1"
    meta = {"id": archivo, "name": "Protocolo FICTICIO-ESQUEMA esquema de visitas.docx", "modifiedTime": "2026-11-29T10:00:00Z"}

    def usar(blob, momento):
        meta["modifiedTime"] = momento
        monkeypatch.setattr("app.clinical.catalogo_sync._servicio", lambda: _Servicio(meta, blob))

    with Session(engine) as session:
        centro = Centro(codigo="prueba-ficticia", nombre="Centro de prueba", creado_en=datetime.now(timezone.utc))
        session.add(centro)
        session.flush()
        usar(_docx(["V1 Selección de prueba", anterior, "Criterios de prueba"]), "2026-11-29T10:00:00Z")
        refrescar_catalogo_operativo(session, centro.id)
        session.flush()
        usar(_docx(["V1 Selección de prueba", nuevo, "Criterios de prueba"]), "2026-11-29T11:00:00Z")
        refrescar_catalogo_operativo(session, centro.id)
        session.flush()
        guia = guia_jornada(session, centro.id, "FICTICIO-ESQUEMA", "V1")
        assert nuevo in guia["procedimientos"]
        assert anterior not in guia["procedimientos"]
        refrescar_catalogo_operativo(session, centro.id)
        session.flush()
        filas = session.scalars(select(GuiaDrive).where(GuiaDrive.archivo_id == archivo)).all()
        assert len(filas) == 1
        nombres = [item["nombre"] for item in filas[0].procedimientos]
        assert nombres.count(nuevo) == 1
        assert anterior not in nombres


def test_una_seccion_que_desaparece_deja_de_aplicarse(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    meta = {"id": "ficticio-esquema-2", "name": "Protocolo FICTICIO-DOS esquema de visitas.docx", "modifiedTime": "2026-11-29T10:00:00Z"}

    def usar(blob, momento):
        meta["modifiedTime"] = momento
        monkeypatch.setattr("app.clinical.catalogo_sync._servicio", lambda: _Servicio(meta, blob))

    with Session(engine) as session:
        centro = Centro(codigo="prueba-ficticia-2", nombre="Centro de prueba", creado_en=datetime.now(timezone.utc))
        session.add(centro)
        session.flush()
        usar(_docx(["V1 Selección de prueba", "Texto vigente", "V2 Seguimiento", "Texto que sale"]), "2026-11-29T10:00:00Z")
        refrescar_catalogo_operativo(session, centro.id)
        session.flush()
        usar(_docx(["V1 Selección de prueba", "Texto vigente"]), "2026-11-29T12:00:00Z")
        refrescar_catalogo_operativo(session, centro.id)
        session.flush()
        filas = session.scalars(select(GuiaDrive).where(GuiaDrive.archivo_id == meta["id"])).all()
        assert len(filas) == 2
        activa = next(fila for fila in filas if fila.visita_desde == 1)
        retirada = next(fila for fila in filas if fila.visita_desde == 2)
        assert activa.operativa is True
        assert activa.modificado == "2026-11-29T12:00:00Z"
        assert retirada.operativa is False
        assert retirada.modificado == "2026-11-29T10:00:00Z"
        assert guia_jornada(session, centro.id, "FICTICIO-DOS", "V2")["procedimientos"] == []


def test_una_lectura_fallida_conserva_la_copia_y_avisa(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    meta = {"id": "ficticio-esquema-3", "name": "Protocolo FICTICIO-TRES esquema de visitas.docx", "modifiedTime": "2026-11-29T10:00:00Z"}
    monkeypatch.setattr("app.clinical.catalogo_sync._servicio", lambda: _Servicio(meta, _docx(["V1 Selección de prueba", "Copia válida"])))
    with Session(engine) as session:
        centro = Centro(codigo="prueba-ficticia-3", nombre="Centro de prueba", creado_en=datetime.now(timezone.utc))
        session.add(centro)
        session.flush()
        refrescar_catalogo_operativo(session, centro.id)
        session.flush()

        class _Roto(_Servicio):
            def files(self):
                archivos = super().files()
                def fallar(fileId):
                    raise OSError("lectura")
                archivos.get_media = fallar
                return archivos

        meta["modifiedTime"] = "2026-11-29T13:00:00Z"
        monkeypatch.setattr("app.clinical.catalogo_sync._servicio", lambda: _Roto(meta, b""))
        resultado = refrescar_catalogo_operativo(session, centro.id)
        session.flush()
        fila = session.scalars(select(GuiaDrive).where(GuiaDrive.archivo_id == meta["id"])).one()
        assert fila.modificado == "2026-11-29T10:00:00Z"
        assert fila.procedimientos[0]["nombre"] == "Copia válida"
        assert resultado["avisos"] == ["No se pudo leer «Protocolo FICTICIO-TRES esquema de visitas.docx». Se conserva la última copia válida."]


def test_mes_equivalente_conserva_las_dos_ramas_y_la_distinta_pide_confirmacion(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    meta = {"id": "1QB6zohs5W9BZ90wBnZ06sbcwyXq7SetO", "name": "Protocolo CHAGAS esquema de visitas.docx", "modifiedTime": "2026-12-01T10:00:00Z"}
    lineas = [
        "RAMAS CIEGAS (LXE408 Y placebo)",
        "MES 6:",
        "CONSULTA ciega",
        "MES 8:",
        "CONSULTA comun",
        "LABO comun",
        "RAMA ABIERTA : (benznidazol)",
        "MES 6:",
        "CONSULTA abierta",
        "LABO DTU Y SNP",
        "MES 8:",
        "CONSULTA comun",
        "LABO comun",
    ]
    monkeypatch.setattr("app.clinical.catalogo_sync._servicio", lambda: _Servicio(meta, _docx(lineas)))
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=datetime.now(timezone.utc))
        session.add(centro)
        session.flush()
        refrescar_catalogo_operativo(session, centro.id)
        session.flush()
        mes8 = guia_jornada(session, centro.id, "CHAGAS", "Mes 8")
        assert mes8["motivo"] == ""
        assert mes8["procedimientos"] == ["CONSULTA comun", "LABO comun"]
        assert "Ramas ciegas · MES 8:" in mes8["cargado"]["seccion"]
        assert "Rama abierta · MES 8:" in mes8["cargado"]["seccion"]
        abierta = guia_jornada(session, centro.id, "CHAGAS", "Mes 6 / Rama abierta")
        assert abierta["motivo"] == ""
        assert any("DTU" in item and "SNP" in item for item in abierta["procedimientos"])
        assert abierta["cargado"]["seccion"].startswith("Rama abierta · MES 6:")
        sin_rama = guia_jornada(session, centro.id, "CHAGAS", "Mes 6")
        assert sin_rama["motivo"].startswith("Falta confirmar la rama.")
        assert "Ramas ciegas · MES 6:" in sin_rama["motivo"] and "Rama abierta · MES 6:" in sin_rama["motivo"]
        assert sin_rama["procedimientos"] == []
        assert guia_jornada(session, centro.id, "CHAGAS", "No identificada")["motivo"] == "Falta confirmar la visita"


def test_mk_sin_aclaracion_usa_mk_015_y_037_el_estudio_nuevo():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=datetime.now(timezone.utc))
        session.add(centro)
        session.flush()
        v13 = guia_jornada(session, centro.id, "MK", "V13")
        assert v13["motivo"] == ""
        assert v13["cargado"]["seccion"].startswith("V9, V13, V17")
        assert "MK 015" in v13["auditoria"] or v13["cargado"]["seccion"]
        assert guia_jornada(session, centro.id, "MK", "V99")["motivo"] == "Visita sin guía en Drive"
        nuevo = guia_jornada(session, centro.id, "037", "V3")
        assert nuevo["motivo"] == ""
        assert nuevo["cargado"]["seccion"].startswith("V3")


def test_la_sincronizacion_de_agenda_muestra_el_aviso(monkeypatch):
    from sqlalchemy.orm import sessionmaker

    from app.main import _refrescar_catalogo

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    Fabrica = sessionmaker(bind=engine)
    with Fabrica() as session:
        session.add(Centro(codigo="82687", nombre="CEMEDIC", creado_en=datetime.now(timezone.utc)))
        session.commit()
    monkeypatch.setattr("app.clinical.database.SessionLocal", Fabrica)
    monkeypatch.setattr("app.clinical.catalogo_sync._servicio", lambda: (_ for _ in ()).throw(OSError("drive")))
    avisos = _refrescar_catalogo()
    assert avisos == ["No se pudo leer el catálogo de Drive. Se conserva la última copia válida."]
