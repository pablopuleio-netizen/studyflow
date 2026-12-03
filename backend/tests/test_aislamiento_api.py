from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.clinical.contexto import resolver_contexto
from app.clinical.identidad_local import identidad_local
from app.clinical.matrices import (
    importar_alpha,
    leer_protocolo,
    listar_auditoria,
    listar_formularios,
    listar_importaciones,
    listar_matrices,
    listar_protocolos,
    listar_referencias,
)
from app.clinical.models import Asignacion, Base, Centro, Etapa, EventoAuditoria, Rol, Usuario

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)


def test_la_identificacion_local_se_apaga(monkeypatch):
    monkeypatch.setenv("STUDYFLOW_IDENTIDAD", "apagada")
    with pytest.raises(HTTPException) as exc:
        identidad_local(1, None)
    assert exc.value.status_code == 503


def test_los_modulos_clinicos_no_leen_el_encabezado_de_desarrollo():
    raiz = Path(__file__).resolve().parents[1] / "app" / "clinical"
    for nombre in ("matrices.py", "alpha_import.py", "contexto.py"):
        texto = (raiz / nombre).read_text(encoding="utf-8")
        assert "X-Usuario-Id" not in texto
        assert "X-Centro-Id" not in texto
    assert "X-Usuario-Id" in (raiz / "identidad_local.py").read_text(encoding="utf-8")


def _preparar():
    ahora = datetime.now(timezone.utc)
    session = Session(engine)
    a = Centro(codigo="centro-a", nombre="Centro A", creado_en=ahora)
    b = Centro(codigo="centro-b", nombre="Centro B", creado_en=ahora)
    ua = Usuario(nombre_para_mostrar="Usuario A", activo=True, creado_en=ahora)
    ub = Usuario(nombre_para_mostrar="Usuario B", activo=True, creado_en=ahora)
    rol = Rol(codigo="coordinador", nombre="Coordinador")
    session.add(Etapa(codigo="seleccion", nombre="Selección"))
    session.add_all([a, b, ua, ub, rol])
    session.flush()
    session.add(Asignacion(usuario_id=ua.id, rol_id=rol.id, centro_id=a.id, desde=ahora, creado_en=ahora))
    session.add(Asignacion(usuario_id=ub.id, rol_id=rol.id, centro_id=b.id, desde=ahora, creado_en=ahora))
    session.add(EventoAuditoria(entidad="protocolo", entidad_id="1", accion="alta", ocurrido_en=ahora, centro_id=a.id, despues={"codigo": "centro-a"}))
    session.add(EventoAuditoria(entidad="protocolo", entidad_id="2", accion="alta", ocurrido_en=ahora, centro_id=b.id, despues={"codigo": "centro-b"}))
    session.commit()
    return session, ua.id, ub.id


def _cuerpo(codigo_centro: str):
    return {
        "centro": {"codigo": codigo_centro, "nombre": codigo_centro},
        "protocolo": {"codigo": "ESTUDIO", "titulo": "Estudio", "referencia_origen": "28"},
        "matrices": [
            {
                "codigo_logico": 1526,
                "orden": 1,
                "versiones": [
                    {
                        "numero": 1,
                        "estado": "vigente",
                        "titulo": "V1",
                        "etapa": "seleccion",
                        "offset_cantidad": 6,
                        "offset_unidad": "semana",
                        "referencia_origen": "1578",
                        "formularios": [
                            {
                                "orden": 1,
                                "titulo": "Consentimiento",
                                "referencia_origen": "16016",
                                "campos": [
                                    {
                                        "clave_estable": "11111111-1111-1111-1111-111111111111",
                                        "tipo": "BooleanField",
                                        "etiqueta": "Acepta",
                                        "orden": 1,
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }


def test_un_centro_no_ve_ni_importa_datos_del_otro():
    session, usuario_a, usuario_b = _preparar()
    ctx_a = resolver_contexto(session, usuario_a, None)
    ctx_b = resolver_contexto(session, usuario_b, None)
    alta = importar_alpha(_cuerpo("centro-a"), session, ctx_a)
    with pytest.raises(HTTPException) as cruce:
        importar_alpha(_cuerpo("centro-a"), session, ctx_b)
    assert cruce.value.status_code == 403
    for consulta in (listar_protocolos, listar_matrices, listar_formularios, listar_importaciones, listar_referencias):
        assert len(consulta(session, ctx_a)) >= 1
        assert consulta(session, ctx_b) == []
    with pytest.raises(HTTPException) as ajeno:
        leer_protocolo(alta["protocolo_id"], session, ctx_b)
    assert ajeno.value.status_code == 404
    assert leer_protocolo(alta["protocolo_id"], session, ctx_a)["centro_id"] == ctx_a.centro_id
    auditoria_a = listar_auditoria(session, ctx_a)
    auditoria_b = listar_auditoria(session, ctx_b)
    assert len(auditoria_a) == 1 and len(auditoria_b) == 1
    assert auditoria_a[0]["centro_id"] != auditoria_b[0]["centro_id"]
    with pytest.raises(HTTPException) as sin_usuario:
        resolver_contexto(session, 999999, None)
    assert sin_usuario.value.status_code == 401


def test_rls_de_postgresql_oculta_el_otro_centro():
    url = "postgresql+psycopg://studyflow_app:studyflow@localhost:5433/studyflow_clinical"
    motor = create_engine(url)
    try:
        with motor.connect() as conexion:
            conexion.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.fail(f"no se pudo probar RLS con studyflow_app: {type(exc).__name__}")
    dueno = create_engine("postgresql+psycopg://studyflow:studyflow@localhost:5433/studyflow_clinical")
    with dueno.begin() as admin:
        admin.execute(text("INSERT INTO centro (codigo, nombre, creado_en) VALUES ('rls-a', 'RLS A', now()), ('rls-b', 'RLS B', now())"))
        ids = [fila[0] for fila in admin.execute(text("SELECT id FROM centro WHERE codigo IN ('rls-a', 'rls-b') ORDER BY codigo"))]
    try:
        with motor.begin() as conexion:
            conexion.execute(text("SELECT set_config('app.centro_id', :centro, true)"), {"centro": str(ids[0])})
            conexion.execute(
                text("INSERT INTO protocolo (centro_id, codigo, titulo, estado, creado_en) VALUES (:centro, 'RLS', 'RLS', 'borrador', now())"),
                {"centro": ids[0]},
            )
            visible = conexion.execute(text("SELECT COUNT(*) FROM protocolo WHERE codigo = 'RLS'")).scalar()
            conexion.execute(text("SELECT set_config('app.centro_id', :centro, true)"), {"centro": str(ids[1])})
            oculto = conexion.execute(text("SELECT COUNT(*) FROM protocolo WHERE codigo = 'RLS'")).scalar()
            assert visible == 1
            assert oculto == 0
    finally:
        with dueno.begin() as admin:
            admin.execute(text("DELETE FROM protocolo WHERE codigo = 'RLS'"))
            admin.execute(text("DELETE FROM centro WHERE codigo IN ('rls-a', 'rls-b')"))
