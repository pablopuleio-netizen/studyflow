from datetime import datetime, timezone

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.clinical.auditoria import deteccion
from app.clinical.models import AlertaLaboratorio, Asignacion, Base, Centro, EventoAuditoria, Participante, Protocolo, Rol, Usuario
from app.clinical.monitoreo import aplicar_monitoreo

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)


def test_la_lectura_guarda_metadatos_y_no_repite_el_cambio():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    centro = Centro(codigo="mon-1", nombre="CEMEDIC", creado_en=ahora)
    ajeno = Centro(codigo="mon-2", nombre="Otro", creado_en=ahora)
    session.add_all([centro, ajeno])
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="J2A-MC-GZVA", titulo="J2A-MC-GZVA", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    participante = Participante(centro_id=centro.id, protocolo_id=protocolo.id, codigo="P-1", creado_en=ahora)
    rol = Rol(codigo="coordinador", nombre="Coordinador")
    session.add_all([participante, rol])
    session.flush()
    usuario = Usuario(nombre_para_mostrar="Coord", activo=True, creado_en=ahora)
    session.add(usuario)
    session.flush()
    session.add(Asignacion(usuario_id=usuario.id, rol_id=rol.id, centro_id=centro.id, desde=ahora, creado_en=ahora))
    session.flush()
    paquete = {
        "protocolo": "J2A-MC-GZVA",
        "solo_monitoreo": True,
        "visitas": [{
            "numberInProtocol": "P-1",
            "visita_id": "10",
            "crossVersionId": "1526",
            "fecha": "2026-01-15T10:00:00",
            "laboratorios": [{"path": "lab/a", "uploaded": "2026-01-15T11:00:00+00:00", "validated": False, "validatedBy": None}],
            "obligatorios_vacios": [{"formulario": "f1", "clave": "c1"}],
            "horarios": [{"formulario": "f1", "clave": "t1", "hora": "08:30"}],
            "evoluciones": [{"id": "9", "visitId": "10", "crossVersionId": "1526", "created": "2026-01-15T12:00:00+00:00", "createdById": "autor-z"}],
        }],
    }
    primero = aplicar_monitoreo(session, centro.id, usuario.id, paquete)
    session.flush()
    paquete["visitas"][0]["laboratorios"][0]["validated"] = True
    paquete["visitas"][0]["laboratorios"][0]["validatedBy"] = "validador-1"
    segundo = aplicar_monitoreo(session, centro.id, usuario.id, paquete)
    session.flush()
    tercero = aplicar_monitoreo(session, centro.id, usuario.id, paquete)
    session.flush()
    assert primero["alertas"] == 0
    assert segundo["cambios"] == 1
    assert tercero["cambios"] == 0
    assert session.scalar(select(func.count()).select_from(AlertaLaboratorio)) == 0
    cambios = session.scalars(select(EventoAuditoria).where(EventoAuditoria.accion == "cambio", EventoAuditoria.centro_id == centro.id)).all()
    assert len(cambios) == 1
    assert cambios[0].despues["validado"] is True
    lectura = deteccion(session, centro.id, usuario.id)
    assert next(item["cantidad"] for item in lectura["revision"] if item["control"] == "laboratorios") == 0
    assert next(item["cantidad"] for item in lectura["revision"] if item["control"] == "obligatorios") == 1
    assert all(item["control"] != "ventana" or item["estado"] == "pendiente_revision" for item in lectura["revision"])
    assert deteccion(session, ajeno.id, usuario.id)["visitas"] == 0
