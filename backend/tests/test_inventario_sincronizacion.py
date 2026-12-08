"""Inventario Alpha y sincronización histórica (sin llamada a Alpha)."""

from datetime import datetime, timezone

from app.clinical.inventario_alpha import clasificar_visita_inventario, registrar_inventario
from app.clinical.models import Centro, ColaCaptura, InventarioAlphaConsulta
from app.clinical import sincronizacion as sync
from tests.test_formularios import _session


def _centro():
    session = _session()
    session.add(Centro(codigo="C-SYNC", nombre="Centro", creado_en=datetime.now(timezone.utc)))
    session.commit()
    return session, session.query(Centro).one().id


def test_clasificar_visita_inventario():
    assert clasificar_visita_inventario({"fecha": "2099-01-01"}) == "futura"
    assert clasificar_visita_inventario({"fecha": "2020-01-01"}) == "registrada"
    assert clasificar_visita_inventario({"captura_local": "parcial"}) == "parcial"
    assert clasificar_visita_inventario({"captura_local": "sin_forms"}) == "sin_mediciones_aplicables"
    assert clasificar_visita_inventario({"estado_alpha": "completed"}) == "registrada"


def test_registrar_inventario_encola_y_marca_paginacion():
    session, centro = _centro()
    out = registrar_inventario(
        session,
        centro,
        {
            "protocolo": "J2A-MC-GZVA",
            "protocolo_alpha_id": "28",
            "paginacion": {
                "page_size": 5,
                "paginas_leidas": 1,
                "filas_leidas": 1,
                "corte": "short_page",
                "total_alpha": 1,
            },
            "visitas": [
                {
                    "numberInProtocol": "J2A-MC-GZVA-82687-1",
                    "visita": "V1",
                    "visita_id": "100",
                    "fecha": "2026-01-01",
                    "modificado": "2026-01-02T10:00:00Z",
                    "captura_local": "parcial",
                }
            ],
        },
        usuario_id=1,
    )
    assert out["paginacion"]["denominador_confiable"] is True
    assert out["resumen"]["visitas"] == 1
    assert out["resumen"]["parciales"] == 1
    assert session.query(InventarioAlphaConsulta).count() == 1
    assert session.query(ColaCaptura).filter_by(centro_id=centro).count() == 1


def test_sincronizacion_no_duplica_alcance_y_requiere_extension():
    session, centro = _centro()
    primero = sync.iniciar(session, centro, alcance="protocolo", protocolo="GZVA", usuario_id=1)
    assert primero["ok"] is True
    assert primero["sincronizacion"]["estado"] == "esperando_extension"
    segundo = sync.iniciar(session, centro, alcance="protocolo", protocolo="GZVA", usuario_id=1)
    assert segundo["ok"] is False
    assert segundo["motivo"] == "sincronizacion_activa"
    # Tampoco se superpone con otro alcance (centro/paciente) del mismo centro.
    centro_job = sync.iniciar(session, centro, alcance="centro", usuario_id=1)
    assert centro_job["ok"] is False
    assert centro_job["motivo"] == "sincronizacion_activa"
    paciente_job = sync.iniciar(
        session, centro, alcance="paciente", protocolo="GZVA", participante="P-1", usuario_id=1
    )
    assert paciente_job["ok"] is False
    assert paciente_job["motivo"] == "sincronizacion_activa"

    hb = sync.heartbeat_extension(session, centro)
    assert hb["extension_conectada"] is True
    trabajo = sync.tomar_trabajo(session, centro)
    assert trabajo and trabajo["estado"] == "en_curso"

    # en_curso con heartbeat fresco no se vuelve a tomar.
    assert sync.tomar_trabajo(session, centro) is None

    sin_sesion = sync.actualizar_progreso(session, centro, trabajo["id"], {"evento": "401"})
    assert sin_sesion["estado"] == "esperando_sesion"

    reanudado = sync.reanudar(session, centro, trabajo["id"])
    assert reanudado["estado"] == "esperando_extension"
    sync.heartbeat_extension(session, centro)
    sync.tomar_trabajo(session, centro)
    ok = sync.actualizar_progreso(
        session,
        centro,
        trabajo["id"],
        {
            "evento": "completada",
            "participantes_unicos_add": ["P-1", "P-2"],
            "visitas_unicas_add": ["28|P-1|v1", "28|P-2|v1", "28|P-2|v2"],
            "capturas_nuevas": 3,
            "capturas_actualizadas": 1,
            "capturas_sin_cambio": 4,
        },
    )
    assert ok["estado"] == "completada"
    assert ok["ultima_exitosa_en"]
    assert ok["finalizado_en"]
    assert ok["progreso"]["capturas_nuevas"] == 3
    assert ok["progreso"]["pct"] == 100
    assert ok["progreso"]["participantes_unicos"] == 2
    assert ok["progreso"]["visitas_unicas"] == 3


def test_progreso_protocolos_no_100_prematuro_ni_divide_visitas():
    session, centro = _centro()
    job = sync.iniciar(session, centro, alcance="centro", usuario_id=1)["sincronizacion"]
    sync.heartbeat_extension(session, centro)
    sync.tomar_trabajo(session, centro)

    mid = sync.actualizar_progreso(
        session,
        centro,
        job["id"],
        {
            "protocolos_totales": 5,
            "protocolo_alpha_id": "33",
            "protocolo_etiqueta_alpha": "Amgen Inc.",
            "visitas_inventariadas_actual": 10,
            "visitas_procesadas_actual": 4,
            "participante_unico": "A-1",
            "visita_unica": "33|A-1|v1",
        },
    )
    assert mid["estado"] == "en_curso"
    assert mid["progreso"]["pct"] < 100
    assert mid["progreso"]["protocolos_completados"] == 0
    assert mid["progreso"]["protocolos_totales"] == 5
    assert mid["progreso"]["protocolo_alpha_actual"] == "33"
    assert mid["progreso"]["protocolo_etiqueta_actual"] == "Amgen Inc."
    # Sin Protocolo vinculado: código persistido = Alpha ID (no el sponsor).
    assert mid["progreso"]["protocolo_codigo_actual"] == "33"
    assert mid["progreso"]["visitas_procesadas_actual"] == 4
    assert mid["progreso"]["visitas_inventariadas_actual"] == 10
    assert mid["progreso"]["participantes_unicos"] == 1

    # Segundo protocolo: contadores únicos se acumulan, no se sobrescriben.
    mid2 = sync.actualizar_progreso(
        session,
        centro,
        job["id"],
        {
            "protocolo_completado": "33",
            "protocolos_totales": 5,
            "protocolo_alpha_id": "32",
            "protocolo_etiqueta_alpha": "Amgen Inc.",
            "participante_unico": "B-1",
            "visita_unica": "32|B-1|v1",
            "visitas_inventariadas_actual": 3,
            "visitas_procesadas_actual": 1,
        },
    )
    assert mid2["progreso"]["protocolos_completados"] == 1
    assert mid2["progreso"]["pct"] == 20  # 1/5 → 20, tope 99 mientras activa
    assert mid2["progreso"]["participantes_unicos"] == 2
    assert mid2["progreso"]["visitas_unicas"] == 2
    assert mid2["progreso"]["protocolo_alpha_actual"] == "32"
    assert mid2["progreso"]["protocolo_codigo_actual"] == "32"

    # Completar 33 y 32 ya hechos; marcar resto y finalizar parcial.
    for pid in ("32", "31", "28"):
        sync.actualizar_progreso(
            session, centro, job["id"], {"protocolo_completado": pid, "protocolos_totales": 5}
        )
    parcial = sync.actualizar_progreso(
        session,
        centro,
        job["id"],
        {
            "evento": "parcial",
            "protocolos_totales": 5,
            "protocolos_pendientes": ["27"],
            "motivo": "Pendientes: Alpha 27",
        },
    )
    assert parcial["estado"] == "parcial"
    assert parcial["finalizado_en"]
    assert parcial["progreso"]["pct"] == 80  # 4/5, no 100
    assert parcial["progreso"]["protocolos_pendientes"] == ["27"]


def test_tomar_recupera_interrumpida_sin_segunda_sync():
    session, centro = _centro()
    job = sync.iniciar(session, centro, alcance="centro", usuario_id=1)["sincronizacion"]
    sync.heartbeat_extension(session, centro)
    sync.tomar_trabajo(session, centro)
    sync.actualizar_progreso(
        session,
        centro,
        job["id"],
        {
            "protocolos_totales": 3,
            "protocolo_completado": "33",
            "protocolo_alpha_id": "27",
            "visita_unica": "27|P|v1",
            "cursor_participante": "P",
            "cursor_visita": "v1",
        },
    )
    sync.actualizar_progreso(
        session, centro, job["id"], {"evento": "interrumpida", "motivo": "popup cerrado"}
    )
    estado = sync.estado(session, centro, job["id"])
    assert estado["estado"] == "interrumpida"
    assert estado["finalizado_en"]

    # Sin ejecución automática: tomar no retoma interrumpida por sí solo.
    assert sync.tomar_trabajo(session, centro) is None

    # Recuperación explícita vía Reanudar (conserva checkpoints).
    reanudado = sync.reanudar(session, centro, job["id"])
    assert reanudado["estado"] == "esperando_extension"
    assert "33" in (reanudado["detalle"] or {}).get("protocolos_completados", [])
    sync.heartbeat_extension(session, centro)
    recuperado = sync.tomar_trabajo(session, centro)
    assert recuperado is not None
    assert recuperado["id"] == job["id"]
    assert recuperado["estado"] == "en_curso"
    assert recuperado["progreso"]["pct"] < 100

    # Con en_curso activo, no se superpone otra sync.
    bloqueo2 = sync.iniciar(session, centro, alcance="centro", usuario_id=1)
    assert bloqueo2["ok"] is False
    assert bloqueo2["motivo"] == "sincronizacion_activa"


def test_amgen_32_y_33_distintos_por_alpha_id():
    from app.clinical.models import Protocolo
    from app.clinical.protocolo_identidad import resolver_protocolo

    session, centro = _centro()
    ahora = datetime.now(timezone.utc)
    session.add(
        Protocolo(
            centro_id=centro,
            codigo="AMGEN-32",
            titulo="Amgen",
            referencia_origen="32",
            estado="activo",
            creado_en=ahora,
        )
    )
    session.add(
        Protocolo(
            centro_id=centro,
            codigo="AMGEN-33",
            titulo="Amgen",
            referencia_origen="33",
            estado="activo",
            creado_en=ahora,
        )
    )
    session.commit()

    r32 = resolver_protocolo(session, centro, "32")
    r33 = resolver_protocolo(session, centro, "33")
    assert r32.codigo_canonico == "AMGEN-32"
    assert r33.codigo_canonico == "AMGEN-33"
    assert r32.protocolo_id != r33.protocolo_id
    # Sponsor name alone is NOT a reliable code.
    r_sponsor = resolver_protocolo(session, centro, "Amgen Inc.")
    assert r_sponsor.protocolo_id is None
    assert r_sponsor.codigo_canonico == "Amgen Inc."


def test_importar_por_alpha_id_conserva_etiqueta_sponsor():
    from app.clinical.historico import importar_capturas
    from app.clinical.models import MedicionHistorica, Protocolo

    session, centro = _centro()
    ahora = datetime.now(timezone.utc)
    session.add(
        Protocolo(
            centro_id=centro,
            codigo="NOVO-27",
            titulo="Novo",
            referencia_origen="27",
            estado="activo",
            creado_en=ahora,
        )
    )
    session.commit()
    out = importar_capturas(
        session,
        centro,
        [
            {
                "protocolo": "27",
                "protocolo_alpha_id": "27",
                "protocolo_etiqueta_alpha": "Novo Nordisk",
                "participante": "N-1",
                "visita": "V1",
                "visita_id": "9001",
                "fecha": "2026-01-01",
                "observado_en": ahora.isoformat(),
                "fuente": "alpha",
                "captura": {
                    "formularios": [
                        {
                            "nombre": "Datos Antropométricos",
                            "campos": [
                                {"id": "sf_peso", "etiqueta": "Peso", "unidad": "kg", "valor": "80"}
                            ],
                        }
                    ]
                },
            }
        ],
        ahora=ahora,
        usuario_id=1,
    )
    assert out["creados"] >= 1
    filas = list(session.query(MedicionHistorica).filter_by(centro_id=centro, participante="N-1"))
    assert filas
    assert all(f.protocolo == "NOVO-27" for f in filas)
    assert all(f.protocolo_etiqueta_alpha == "Novo Nordisk" for f in filas)
