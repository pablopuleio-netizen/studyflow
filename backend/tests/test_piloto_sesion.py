from datetime import date, datetime, timezone

from fastapi import Response
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.clinical.llegada import puede_marcar, registrar_paso
from app.clinical.models import Asignacion, Base, Centro, Rol, Usuario
from app.clinical.sesion_piloto import entrar, usuario_de_sesion

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)
ahora = datetime(2026, 11, 29, tzinfo=timezone.utc)


def _pedido(cookie: str, usuario_header: str) -> Request:
    return Request({"type": "http", "headers": [(b"cookie", cookie.encode()), (b"x-usuario-id", usuario_header.encode())], "query_string": b""})


def test_cuentas_separadas_y_el_encabezado_no_cambia_la_sesion(monkeypatch):
    monkeypatch.setenv("STUDYFLOW_IDENTIDAD", "sesion")
    with Session(engine) as session:
        session.add(Centro(id=1, codigo="CEMEDIC", nombre="CEMEDIC", creado_en=ahora))
        coordinador = Rol(codigo="coordinador", nombre="Coordinador")
        medico_rol = Rol(codigo="subinvestigador", nombre="Sub-investigador")
        session.add_all([coordinador, medico_rol])
        session.flush()
        from app.clinical.sesion_piloto import hash_clave
        sc = Usuario(nombre_para_mostrar="Coordinación", cuenta="sc", clave_hash=hash_clave("clave-sc"), activo=True, estado_cuenta="aprobado", creado_en=ahora)
        medico = Usuario(nombre_para_mostrar="Pablo Puleio", cuenta="medico", clave_hash=hash_clave("clave-medico"), activo=True, estado_cuenta="aprobado", creado_en=ahora)
        session.add_all([sc, medico])
        session.flush()
        session.add_all([
            Asignacion(usuario_id=sc.id, rol_id=coordinador.id, centro_id=1, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=medico.id, rol_id=medico_rol.id, centro_id=1, desde=ahora, creado_en=ahora),
        ])
        respuesta_sc = Response()
        entrar(session, "sc", "clave-sc", respuesta_sc, "coordinador")
        cookie_sc = respuesta_sc.headers["set-cookie"].split(";", 1)[0]
        assert usuario_de_sesion(session, _pedido(cookie_sc, str(medico.id)))[0] == sc.id
        from app.clinical.sesion_piloto import roles_activos_sesion
        assert roles_activos_sesion(session, _pedido(cookie_sc, str(sc.id))) == ["coordinador"]
        assert puede_marcar({"coordinador"}, "iwrs") is True
        assert puede_marcar({"coordinador"}, "dispensada") is False
        assert puede_marcar({"coordinador"}, "laboratorio") is True
        assert puede_marcar({"subinvestigador"}, "ecg") is True
        assert puede_marcar({"laboratorio"}, "ecg") is True
        assert puede_marcar({"recepcion"}, "llegada") is True
        assert puede_marcar({"recepcion"}, "iwrs") is False
        sc_id, medico_id = sc.id, medico.id
        iwrs = registrar_paso(session, 1, date(2099, 1, 1), "f-2", "iwrs", "PEREZ ANA", "FICTICIO · V2", sc_id)
        respuesta_medico = Response()
        entrar(session, "medico", "clave-medico", respuesta_medico, "subinvestigador")
        cookie_medico = respuesta_medico.headers["set-cookie"].split(";", 1)[0]
        assert usuario_de_sesion(session, _pedido(cookie_medico, str(sc.id)))[0] == medico.id
        assert roles_activos_sesion(session, _pedido(cookie_medico, str(medico.id))) == ["subinvestigador"]
        dispensada = registrar_paso(session, 1, date(2099, 1, 1), "f-9", "dispensada", "PEREZ ANA", "V9", medico_id)
        session.commit()
    assert iwrs["usuario_id"] == sc_id
    assert dispensada["usuario_id"] == medico_id


def test_registro_queda_pendiente_hasta_aprobacion(monkeypatch):
    monkeypatch.setenv("STUDYFLOW_IDENTIDAD", "sesion")
    monkeypatch.setenv("STUDYFLOW_CENTRO_REGISTRO", "CEMEDIC")
    from app.clinical.sesion_piloto import aprobar_usuario, clave_valida, listar_roles, listar_solicitudes, registrar

    with Session(engine) as session:
        if session.get(Centro, 1) is None:
            session.add(Centro(id=1, codigo="CEMEDIC", nombre="CEMEDIC", creado_en=ahora))
        if session.scalar(select(Rol).where(Rol.codigo == "laboratorio")) is None:
            session.add(Rol(codigo="laboratorio", nombre="Laboratorio"))
        if session.scalar(select(Rol).where(Rol.codigo == "coordinador")) is None:
            session.add(Rol(codigo="coordinador", nombre="Coordinador"))
        if session.scalar(select(Rol).where(Rol.codigo == "administrador")) is None:
            session.add(Rol(codigo="administrador", nombre="Administrador"))
        session.flush()
        admin_rol = session.scalar(select(Rol).where(Rol.codigo == "administrador"))
        from app.clinical.sesion_piloto import hash_clave
        admin = Usuario(
            nombre_para_mostrar="Admin",
            cuenta="admin.demo",
            clave_hash=hash_clave("clave-admin"),
            activo=True,
            estado_cuenta="aprobado",
            creado_en=ahora,
        )
        session.add(admin)
        session.flush()
        session.add(Asignacion(usuario_id=admin.id, rol_id=admin_rol.id, centro_id=1, desde=ahora, creado_en=ahora))
        session.flush()

        if session.scalar(select(Rol).where(Rol.codigo == "recepcion")) is None:
            session.add(Rol(codigo="recepcion", nombre="Recepción"))
            session.flush()
        assert {item["codigo"] for item in listar_roles(session)} >= {"laboratorio", "coordinador", "recepcion"}
        assert "monitor" not in {item["codigo"] for item in listar_roles(session)}
        assert "data_manager" not in {item["codigo"] for item in listar_roles(session)}

        respuesta = Response()
        creado = registrar(session, "nueva.cuenta", "clave-segura", "Ana Demo", respuesta, "laboratorio")
        assert creado["nombre"] == "Ana Demo"
        assert creado["rol"] == "laboratorio"
        assert creado["pendiente"] is True
        assert "clave" not in creado and "clave_hash" not in creado
        assert "set-cookie" not in {clave.lower() for clave in respuesta.headers.keys()}
        usuario = session.get(Usuario, creado["usuario_id"])
        assert usuario is not None
        assert usuario.estado_cuenta == "pendiente"
        assert usuario.activo is False
        assert usuario.clave_hash and "$" in usuario.clave_hash
        assert "clave-segura" not in usuario.clave_hash
        assert clave_valida("clave-segura", usuario.clave_hash)

        bloqueado = False
        try:
            entrar(session, "nueva.cuenta", "clave-segura", Response(), "laboratorio")
        except Exception as error:
            bloqueado = True
            assert "pendiente" in str(error).lower() or getattr(error, "status_code", None) == 403
        assert bloqueado

        pendientes = listar_solicitudes(session, admin.id, 1)
        assert any(item["cuenta"] == "nueva.cuenta" for item in pendientes["solicitudes"])
        aprobado = aprobar_usuario(session, admin.id, 1, creado["usuario_id"])
        assert aprobado["estado_cuenta"] == "aprobado"
        ok = Response()
        assert entrar(session, "nueva.cuenta", "clave-segura", ok, "laboratorio")["rol"] == "laboratorio"
        session.commit()


def test_recuperar_clave_reemplaza_la_anterior_y_no_activa_pendientes():
    from fastapi import HTTPException

    from app.clinical.sesion_piloto import clave_valida, entrar, hash_clave, recuperar_clave

    propio = create_engine("sqlite://")
    Base.metadata.create_all(propio)
    with Session(propio) as session:
        session.add(Centro(codigo="CEMEDIC", nombre="CEMEDIC", creado_en=ahora))
        rol = Rol(codigo="investigador", nombre="Investigador")
        session.add(rol)
        session.flush()
        usuario = Usuario(
            nombre_para_mostrar="Pablo",
            cuenta="pablo@cemedic.com.ar",
            clave_hash=hash_clave("clave-vieja"),
            activo=True,
            estado_cuenta="aprobado",
            creado_en=ahora,
        )
        pendiente = Usuario(
            nombre_para_mostrar="Ana",
            cuenta="ana@cemedic.com.ar",
            clave_hash=hash_clave("clave-ana"),
            activo=False,
            estado_cuenta="pendiente",
            creado_en=ahora,
        )
        session.add_all([usuario, pendiente])
        session.flush()
        session.add(Asignacion(usuario_id=usuario.id, rol_id=rol.id, centro_id=1, desde=ahora, creado_en=ahora))
        session.flush()

        aviso = recuperar_clave(session, "pablo@cemedic.com.ar", "clave-nueva")
        assert aviso["ok"] is True
        assert clave_valida("clave-nueva", usuario.clave_hash)
        assert not clave_valida("clave-vieja", usuario.clave_hash)
        assert entrar(session, "pablo@cemedic.com.ar", "clave-nueva", Response(), "investigador")["rol"] == "investigador"

        try:
            recuperar_clave(session, "ana@cemedic.com.ar", "otra-clave-1")
        except HTTPException as error:
            assert error.status_code == 403
        else:
            raise AssertionError("una cuenta pendiente no debe cambiar la clave")
        assert clave_valida("clave-ana", pendiente.clave_hash)

        try:
            recuperar_clave(session, "nadie@cemedic.com.ar", "clave-nueva")
        except HTTPException as error:
            assert error.status_code == 404
        else:
            raise AssertionError("una cuenta inexistente no debe quedar creada")
