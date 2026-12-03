from app.clinical.alpha_import import importar_estructura
from app.clinical.caratula import aprobar, crear_configuracion, emitir, resolver
from app.clinical.models import CaratulaEmitida, CaratulaVinculo, Formulario, MatrizVersion
from tests.test_formularios import _base, _session


def _preparar():
    session = _session()
    importar_estructura(session, _base())
    session.commit()
    version = session.query(MatrizVersion).one()
    formulario = session.query(Formulario).one()
    from app.clinical.models import Centro, Protocolo
    centro = session.query(Centro).one()
    protocolo = session.query(Protocolo).one()
    session.add(CaratulaVinculo(centro_id=centro.id, codigo_calendario="GZVA", protocolo_id=protocolo.id))
    session.commit()
    return session, centro.id, version, formulario


def test_visita_confirmada_presencial_y_telefonica():
    session, centro, version, formulario = _preparar()
    config = crear_configuracion(session, centro, "V1", version.id, [
        {"formulario_id": formulario.id, "condicion": "presencial", "instrucciones": "en el centro"},
        {"formulario_id": formulario.id, "condicion": "telefonica", "instrucciones": "por teléfono", "orden": 2},
    ])
    aprobar(session, centro, config.id)
    session.commit()
    presencial = resolver(session, centro, "GZVA", "PRUEBA-001", "V1", "alfanumerico", "Presencial")
    assert presencial["lista"] is True
    assert len(presencial["lineas"]) == 1
    assert presencial["lineas"][0]["instrucciones"] == "en el centro"
    telefonica = resolver(session, centro, "GZVA", "PRUEBA-001", "V1", "alfanumerico", "Telefónica")
    assert telefonica["lineas"][0]["instrucciones"] == "por teléfono"


def test_titulo_de_hoja_no_identifica_la_visita():
    session, centro, version, formulario = _preparar()
    config = crear_configuracion(session, centro, "DIA-1", version.id, [{"formulario_id": formulario.id}])
    aprobar(session, centro, config.id)
    session.commit()
    resultado = resolver(session, centro, "GZVA", "PRUEBA-001", version.titulo, "alfanumerico", "Presencial")
    assert resultado["lista"] is False
    assert any("no hay una configuración" in item for item in resultado["faltantes"])


def test_visita_ambigua_protocolo_sin_matriz_y_sin_aprobacion():
    session, centro, version, formulario = _preparar()
    config = crear_configuracion(session, centro, "V1", version.id, [{"formulario_id": formulario.id}])
    session.commit()
    sin_aprobar = resolver(session, centro, "GZVA", "PRUEBA-001", "V1", "alfanumerico", "Presencial")
    assert any("aprobada" in item for item in sin_aprobar["faltantes"])
    aprobar(session, centro, config.id)
    otra = crear_configuracion(session, centro, "V1", version.id, [{"formulario_id": formulario.id}])
    aprobar(session, centro, otra.id)
    session.commit()
    ambigua = resolver(session, centro, "GZVA", "PRUEBA-001", "V1", "alfanumerico", "Presencial")
    assert any("ambigua" in item for item in ambigua["faltantes"])
    candidato = resolver(session, centro, "GZVA", "12345", "V1", "candidato", "Presencial")
    assert any("participante" in item for item in candidato["faltantes"])
    sin_protocolo = resolver(session, centro, "OTRO", "PRUEBA-001", "V1", "alfanumerico", "Presencial")
    assert any("no está vinculado" in item for item in sin_protocolo["faltantes"])


def test_la_emision_no_cambia_si_la_matriz_cambia_despues():
    session, centro, version, formulario = _preparar()
    config = crear_configuracion(session, centro, "V1", version.id, [{"formulario_id": formulario.id, "campo_id": formulario.campos[0].id}])
    aprobar(session, centro, config.id)
    session.commit()
    emitida = emitir(session, centro, "GZVA", "PRUEBA-001", "V1", "alfanumerico", "Presencial", "GABI", "2026-11-29")
    session.commit()
    from app.clinical.models import CaratulaProcedimiento
    procedimiento = session.query(CaratulaProcedimiento).filter_by(config_id=config.id).one()
    procedimiento.nombre = "Nombre nuevo que no debe imprimirse"
    session.commit()
    guardada = session.get(CaratulaEmitida, emitida.id)
    assert guardada.lineas[0]["procedimiento"] == "Electrocardiograma de prueba"
    assert guardada.matriz_version_id == version.id


def test_una_indicacion_de_calendar_no_duplica_y_la_ajena_queda_pendiente():
    from app.clinical.caratula import conciliar
    procedimientos = ["ECG de 12 derivaciones", "Pulso"]
    assert conciliar(procedimientos, ["ECG de 12 derivaciones"]) == []
    assert conciliar(procedimientos, ["Hacer también ECG de V1"]) == []
    assert conciliar(procedimientos, ["Hacer también ECG de V1"]) != procedimientos
    pendientes = conciliar(procedimientos, ["Hacer también densitometría ósea"])
    assert pendientes == ["Hacer también densitometría ósea"]


def test_una_regla_aprobada_reordena_y_una_pendiente_no():
    from app.clinical.caratula import aplicar_secuencia
    filas = ["Consentimiento", "Cuestionarios", "Signos vitales", "Eventos adversos"]
    aprobada = ["Revisar eventos adversos antes de los cuestionarios"]
    assert aplicar_secuencia(filas, aprobada) == ["Consentimiento", "Eventos adversos", "Cuestionarios", "Signos vitales"]
    assert aplicar_secuencia(filas, []) == filas


def test_el_consentimiento_queda_antes_y_la_regla_solo_mueve_lo_posterior():
    from app.clinical.caratula import ordenar_ejecucion
    filas = ["Cuestionarios", "Inicio del consentimiento", "Eventos adversos"]
    reglas = ["Revisar eventos adversos antes de los cuestionarios"]
    assert ordenar_ejecucion(filas, reglas) == ["Inicio del consentimiento", "Eventos adversos", "Cuestionarios"]


def test_la_cobertura_ficticia_no_completa_una_guia_en_borrador():
    from app.clinical.caratula import asignar_protocolo_cita, candidatos_guia, confirmar_cobertura, guia_jornada
    from datetime import datetime, timezone
    from app.clinical.models import Protocolo, Usuario
    session, centro, version, formulario = _preparar()
    session.add(Usuario(id=1, nombre_para_mostrar="SC ficticia", activo=True, creado_en=datetime.now(timezone.utc)))
    config = crear_configuracion(session, centro, "V1", version.id, [{"formulario_id": formulario.id, "nombre": "ECG de prueba"}])
    session.commit()
    codigo = session.get(Protocolo, config.protocolo_id).codigo
    polaris = candidatos_guia(session, centro, "POLARIS", "V1")
    assert polaris and all("GZVA" not in item["documento"] for item in polaris)
    assert "selección" in polaris[0]["seccion"].casefold()
    try:
        confirmar_cobertura(session, centro, 1, "POLARIS", "V1", config.id)
        raise AssertionError("POLARIS no debe guardarse")
    except ValueError:
        pass
    pendiente = confirmar_cobertura(session, centro, 1, codigo, "V1", config.id)
    session.commit()
    assert pendiente["motivo"] == "Guía pendiente de validación"
    assert pendiente["procedimientos"] == []
    assert guia_jornada(session, centro, codigo, "V1")["procedimientos"] == []
    aprobar(session, centro, config.id)
    session.commit()
    lista = guia_jornada(session, centro, codigo, "V1")
    otra = guia_jornada(session, centro, codigo, "Semana 1 / V1")
    assert lista["procedimientos"] == ["ECG de prueba"]
    assert otra["procedimientos"] == lista["procedimientos"]
    assert guia_jornada(session, centro, "SIN-ALIAS", "V9")["motivo"] == "Protocolo sin vincular"
    primera = asignar_protocolo_cita(session, centro, 1, "cita-ficticia-1", "2026-11-30", config.protocolo_id)
    session.commit()
    assert primera["procedimientos"] == ["ECG de prueba"]
    from app.clinical.caratula import asignaciones_cita
    guardadas = {item["cita_id"] for item in asignaciones_cita(session, centro, "2026-11-30")}
    assert guardadas == {"cita-ficticia-1"}
    from app.clinical.caratula import asegurar_guias_drive
    asegurar_guias_drive(session, centro)
    session.commit()
    resumen = guia_jornada(session, centro, "MARITIME HF 0227", "V3")
    assert resumen["motivo"] == ""
    assert resumen["cargado"]["etiqueta"] == "Cargado desde Drive"
    assert resumen["cargado"]["version"] == "Versión sin declarar"
    assert resumen["cargado"]["seccion"] == "SEMANA 2 = V3"
    assert any("fértiles" in nombre for nombre in resumen["procedimientos"])
    estudio = guia_jornada(session, centro, "MARITIME -1/181", "V3")
    assert estudio["motivo"] == ""
    assert "1CzBmJ2oxvl03HC0Za1hHu09oATvz_aby" not in estudio["cargado"]["enlace"]
    assert guia_jornada(session, centro, "MARITIME -1/181", "Semana 68 / V20")["procedimientos"] == guia_jornada(session, centro, "MARITIME -1/181", "V20")["procedimientos"]
    visita_4 = guia_jornada(session, centro, "MARITIME HF 0227", "V4")
    assert visita_4["cargado"]["seccion"] == "SEMANA 4 = V4"
    assert visita_4["procedimientos"]
    assert guia_jornada(session, centro, "MARITIME HF 0227", "V20")["procedimientos"] == []
    assert guia_jornada(session, centro, "OTRO", "V3")["procedimientos"] == []


def test_la_jornada_agrupa_por_medico_y_protocolo_y_ordena_la_visita():
    from app.clinical.caratula import agrupar_jornada
    visitas = [
        {"medico": "Médico ficticio B", "protocolo": "J2A-MC-GZVA", "visita": "V2", "participante": "FICTICIO-010"},
        {"medico": "Médico ficticio A", "protocolo": "OTRO-001", "visita": "V1", "participante": "FICTICIO-003"},
        {"medico": "Médico ficticio A", "protocolo": "J2A-MC-GZVA", "visita": "V10", "participante": "FICTICIO-004"},
        {"medico": "Médico ficticio A", "protocolo": "J2A-MC-GZVA", "visita": "V3", "participante": "FICTICIO-002"},
        {"medico": "Médico ficticio A", "protocolo": "J2A-MC-GZVA", "visita": "V2", "participante": "FICTICIO-001"},
    ]
    grupos = agrupar_jornada(visitas)
    assert [grupo["medico"] for grupo in grupos] == ["Médico ficticio A", "Médico ficticio B"]
    gzva = grupos[0]["protocolos"][0]
    assert gzva["protocolo"] == "J2A-MC-GZVA"
    assert [visita["visita"] for visita in gzva["visitas"]] == ["V2", "V3", "V10"]
    assert "horario" not in gzva["visitas"][0]


def test_admite_un_procedimiento_de_la_planilla_sin_formulario():
    session, centro, version, formulario = _preparar()
    campo = formulario.campos[0].id
    config = crear_configuracion(session, centro, "V1", version.id, [
        {"formulario_id": formulario.id, "campo_id": campo, "nombre": "Horario de ECG", "categoria": "coincide"},
        {"nombre": "Registro en IWRS", "fuente": "drive", "categoria": "operativo", "instrucciones": "Fuente: Drive / SC"},
    ])
    session.commit()
    assert config.estado == "borrador"
    from app.clinical.models import CaratulaProcedimiento
    filas = session.query(CaratulaProcedimiento).filter_by(config_id=config.id).order_by(CaratulaProcedimiento.orden).all()
    assert filas[0].campo_id == campo
    assert filas[0].fuente == "drive"
    assert filas[1].formulario_id is None
    assert filas[1].fuente == "drive"
    assert filas[1].categoria == "operativo"


def test_rechaza_un_procedimiento_que_no_esta_en_la_matriz():
    session, centro, version, formulario = _preparar()
    try:
        crear_configuracion(session, centro, "V1", version.id, [{"formulario_id": formulario.id + 99}])
        raise AssertionError("debía rechazar el formulario")
    except ValueError as error:
        assert "no pertenece" in str(error)


def test_gzpl_v18_no_arrastra_v801_ni_ed():
    from app.clinical.caratula import _recorte_por_visita

    lineas = ["ECG", "IWRS", "V801: FUP", "IWRS 801", "ED", "LABO-PK"]
    assert _recorte_por_visita(lineas, "V18") == ["ECG", "IWRS"]
    assert _recorte_por_visita(lineas, "V18 y V801") == ["ECG", "IWRS", "V801: FUP", "IWRS 801"]
    assert "ED" not in _recorte_por_visita(lineas, "V801")
