import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.alpha_raw import api as api_mod
from app.alpha_raw.models import Base, ExtraccionCorrida, ExtraccionDocumento
from app.alpha_raw.paquete import PaqueteRechazado, resumen_paquete, validar_paquete
from app.alpha_raw.servicio import descargar_corrida, detalle_corrida, guardar_estructura, listar_corridas
from app.clinical.contexto import resolver_contexto
from app.clinical.models import Asignacion, Base as ClinicalBase, Centro, Rol, Usuario

EVIDENCIA = Path(__file__).resolve().parents[2] / "evidencia" / "alpha" / "j2a-mc-gzva-v1.json"

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
ClinicalBase.metadata.create_all(engine)
Base.metadata.create_all(engine)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _sesiones():
    session = SessionLocal()
    ahora = datetime.now(timezone.utc)
    if session.query(Usuario).count() == 0:
        centro = Centro(codigo="82687", nombre="Centro piloto", creado_en=ahora)
        usuario = Usuario(nombre_para_mostrar="Operador", activo=True, creado_en=ahora, estado_cuenta="aprobado")
        rol = Rol(codigo="coordinador", nombre="Coordinador")
        session.add_all([centro, usuario, rol])
        session.flush()
        session.add(Asignacion(usuario_id=usuario.id, rol_id=rol.id, centro_id=centro.id, desde=ahora, creado_en=ahora))
        session.commit()
    return session


def _mini():
    return {
        "documentos": [
            {"id": 28, "protocolNumber": "J2A-MC-GZVA", "title": "Estudio", "centerNumber": 82687},
            {
                "pageIndex": 1,
                "pageSize": 500,
                "count": 1,
                "data": [
                    {
                        "id": 1578,
                        "crossVersionId": 1526,
                        "version": 5,
                        "state": 1,
                        "order": 1,
                        "title": "V1 - Selección",
                        "offset": 6,
                        "offsetType": 1,
                        "stage": 0,
                    }
                ],
            },
            {
                "visitId": 1578,
                "forms": [
                    {
                        "id": 16010,
                        "title": "Datos Antropométricos",
                        "fields": [{"id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "_t": "NumberField", "label": "Peso", "order": 1}],
                    }
                ],
            },
            {"RoutesOfAdministration": [{"code": "1", "title": "Oral"}]},
        ]
    }


def test_resumen_cuenta_hojas_formularios_y_campos():
    piezas = _mini()["documentos"]
    resumen = resumen_paquete(piezas)
    assert resumen["hojas"] == 1
    assert resumen["formularios"] == 1
    assert resumen["campos"] == 1
    assert resumen["catalogos"] == 1
    assert resumen["por_tipo"]["protocolo"] == 1


def test_rechaza_visita_ejecutada_y_credenciales_y_sanitiza_fullname():
    with pytest.raises(PaqueteRechazado, match="visita ejecutada"):
        validar_paquete({"visitTracking": [], "id": 1, "protocolNumber": "X", "title": "Y"})
    with pytest.raises(PaqueteRechazado, match="credencial"):
        validar_paquete(
            {
                "documentos": [
                    {"id": 1, "protocolNumber": "X", "title": "Y", "password": "secreto"},
                    {"data": [{"crossVersionId": 1, "version": 1, "id": 2}]},
                ]
            }
        )
    piezas, _, meta = validar_paquete(
        {
            "documentos": [
                {"id": 1, "protocolNumber": "X", "title": "Y", "fullName": "Dr X", "email": "a@b.c"},
                {"data": [{"crossVersionId": 1, "version": 1, "id": 2}]},
            ]
        }
    )
    assert meta[0] == 1
    assert "fullName" not in piezas[0]
    assert "email" not in piezas[0]
    with pytest.raises(PaqueteRechazado, match="captura de pantalla"):
        validar_paquete({"formularios": [{"nombre": "F", "campos": [{"etiqueta": "x"}]}]})


def test_guarda_en_alpha_sin_mezclar_clinical():
    session = _sesiones()
    antes_clinical = session.query(Usuario).count()
    resultado = guardar_estructura(session, _mini(), usuario_studyflow_id=1, origen="test")
    session.commit()
    assert resultado["codigo_protocolo"] == "J2A-MC-GZVA"
    assert resultado["reutilizada"] is False
    assert resultado["resumen"]["formularios"] == 1
    assert session.scalar(select(ExtraccionCorrida).where(ExtraccionCorrida.id == resultado["id"])) is not None
    docs = session.scalars(select(ExtraccionDocumento).where(ExtraccionDocumento.corrida_id == resultado["id"])).all()
    assert {d.tipo for d in docs} >= {"protocolo", "hojas", "formularios", "catalogos"}
    assert session.query(Usuario).count() == antes_clinical
    detalle = detalle_corrida(session, resultado["id"])
    assert detalle is not None
    assert len(detalle["documentos"]) == 4
    assert "payload" not in detalle["documentos"][0]
    paquete = descargar_corrida(session, resultado["id"])
    assert len(paquete["documentos"]) == 4
    assert listar_corridas(session, "28")[0]["id"] == resultado["id"]


def test_export_semanal_reutiliza_si_no_cambio():
    session = _sesiones()
    paquete = _mini()
    paquete["documentos"][0] = {
        "id": 99028,
        "protocolNumber": "DEDUP-TEST",
        "title": "Estudio",
        "centerNumber": 82687,
    }
    primero = guardar_estructura(session, paquete, usuario_studyflow_id=1, origen="test")
    session.commit()
    assert primero["reutilizada"] is False
    mismo = guardar_estructura(session, paquete, usuario_studyflow_id=1, origen="test")
    session.commit()
    assert mismo["reutilizada"] is True
    assert mismo["id"] == primero["id"]
    assert session.query(ExtraccionCorrida).filter_by(protocolo_alpha_id=99028).count() == 1

    cambiado = json.loads(json.dumps(paquete))
    cambiado["documentos"][2]["forms"][0]["fields"].append(
        {"id": "nuevo", "_t": "NumberField", "label": "Talla", "order": 2}
    )
    segundo = guardar_estructura(session, cambiado, usuario_studyflow_id=1, origen="test")
    session.commit()
    assert segundo["reutilizada"] is False
    assert segundo["id"] != primero["id"]
    assert session.query(ExtraccionCorrida).filter_by(protocolo_alpha_id=99028).count() == 2


@pytest.mark.skipif(not EVIDENCIA.exists(), reason="falta evidencia/alpha/j2a-mc-gzva-v1.json")
def test_evidencia_real_se_guarda():
    session = _sesiones()
    payload = json.loads(EVIDENCIA.read_text(encoding="utf-8"))
    resultado = guardar_estructura(session, payload, usuario_studyflow_id=1, origen="evidencia")
    session.commit()
    assert resultado["protocolo_alpha_id"] == 28
    assert resultado["resumen"]["formularios"] >= 1
    assert resultado["resumen"]["hojas"] >= 1


def test_api_exige_rol_y_guarda(monkeypatch):
    session = _sesiones()
    ctx = resolver_contexto(session, session.query(Usuario).one().id, None)

    class FakeRequest:
        headers = {"X-Origen": "test"}

    def fake_clinica():
        yield session

    def fake_alpha():
        yield session

    monkeypatch.setattr(api_mod, "sesion_clinica", fake_clinica)
    monkeypatch.setattr(api_mod, "sesion_alpha", fake_alpha)

    out = api_mod.post_estructura(_mini(), FakeRequest(), session, session, ctx)
    assert out["codigo_protocolo"] == "J2A-MC-GZVA"

    laboratorio = Rol(codigo="laboratorio", nombre="Laboratorio")
    session.add(laboratorio)
    session.flush()
    user_lab = Usuario(nombre_para_mostrar="Lab", activo=True, creado_en=datetime.now(timezone.utc), estado_cuenta="aprobado")
    session.add(user_lab)
    session.flush()
    session.add(
        Asignacion(
            usuario_id=user_lab.id,
            rol_id=laboratorio.id,
            centro_id=ctx.centro_id,
            desde=datetime.now(timezone.utc),
            creado_en=datetime.now(timezone.utc),
        )
    )
    session.commit()
    ctx_lab = resolver_contexto(session, user_lab.id, None)
    with pytest.raises(HTTPException) as exc:
        api_mod.post_estructura(_mini(), FakeRequest(), session, session, ctx_lab)
    assert exc.value.status_code == 403
