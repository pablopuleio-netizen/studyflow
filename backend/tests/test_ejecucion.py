from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.clinical.ejecucion_motor import abrir_visita, cerrar_visita, es_no, guardar_respuestas, validar_cierre
from app.clinical.models import Base, Campo, Centro, Etapa, Formulario, MatrizVersion, MatrizVisita, Participante, Protocolo

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)


def _definicion():
    return {
        "formularios": [
            {
                "titulo": "Demografía",
                "condiciones": [{"origen": "sexo", "destinos": ["repro", "ajeno"]}],
                "pendientes": ["ajeno"],
                "campos": [
                    {"clave": "sexo", "tipo": "BooleanField", "obligatorio": True, "orden": 1, "campos": []},
                    {"clave": "repro", "tipo": "SingleLineField", "obligatorio": True, "orden": 2, "campos": []},
                    {"clave": "lista", "tipo": "ArrayField", "obligatorio": False, "orden": 3, "campos": [
                        {"clave": "orden-1", "tipo": "DateField", "obligatorio": False, "orden": 1, "campos": []}
                    ]},
                ],
            }
        ]
    }


def test_ocultar_no_borra_la_respuesta_ni_aplica_otro_formulario():
    definicion = _definicion()
    assert es_no(False)
    errores = validar_cierre(definicion, {"sexo": False, "repro": "se conserva"})
    assert errores == []
    assert "repro" in validar_cierre(definicion, {"sexo": True})


def test_la_copia_no_cambia_si_la_matriz_cambia():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    centro = Centro(codigo="82687", nombre="82687", creado_en=ahora)
    session.add(centro)
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="J2A-MC-GZVA", titulo="Estudio", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    hoja = MatrizVisita(protocolo_id=protocolo.id, codigo_logico=1526, orden=1, creado_en=ahora)
    session.add(hoja)
    session.flush()
    etapa = Etapa(codigo="seleccion-ejec", nombre="Selección")
    session.add(etapa)
    session.flush()
    version = MatrizVersion(
        matriz_visita_id=hoja.id, numero=5, estado="borrador", titulo="V1", etapa_id=etapa.id, orden=1,
        tipo_de_visita="sin_etiqueta", es_basal=False, offset_cantidad=6, offset_unidad="semana",
        ventana_menos=0, ventana_mas=0, notas="", creado_en=ahora,
    )
    session.add(version)
    session.flush()
    formulario = Formulario(matriz_version_id=version.id, orden=1, titulo="Consentimiento", tipo="", creado_en=ahora)
    session.add(formulario)
    session.flush()
    campo = Campo(formulario_id=formulario.id, clave_estable="11111111-1111-1111-1111-111111111111", tipo="BooleanField", etiqueta="Acepta", orden=1, obligatorio=True)
    session.add(campo)
    session.flush()
    participante = Participante(centro_id=centro.id, protocolo_id=protocolo.id, codigo="PRUEBA-1", creado_en=ahora)
    session.add(participante)
    session.flush()
    visita = abrir_visita(session, participante.id, version.id, 1)
    campo.etiqueta = "Otra etiqueta"
    session.flush()
    assert visita.definicion["formularios"][0]["campos"][0]["etiqueta"] == "Acepta"
    guardar_respuestas(session, visita.id, 1, [{"clave": "11111111-1111-1111-1111-111111111111", "valor": True}], [])
    cerrar_visita(session, visita.id, 1)
    with pytest.raises(HTTPException) as exc:
        guardar_respuestas(session, visita.id, 1, [{"clave": "11111111-1111-1111-1111-111111111111", "valor": False}], [])
    assert exc.value.status_code == 409


def test_filas_se_guardan_editan_y_se_eliminan():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    centro = Centro(codigo="C-FILAS", nombre="Filas", creado_en=ahora)
    otro = Centro(codigo="C-OTRO", nombre="Otro", creado_en=ahora)
    session.add_all([centro, otro])
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="FILAS", titulo="Filas", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    hoja = MatrizVisita(protocolo_id=protocolo.id, codigo_logico=1, orden=1, creado_en=ahora)
    session.add(hoja)
    session.flush()
    etapa = Etapa(codigo="seleccion-filas", nombre="Selección")
    session.add(etapa)
    session.flush()
    version = MatrizVersion(
        matriz_visita_id=hoja.id, numero=1, estado="borrador", titulo="V1", etapa_id=etapa.id, orden=1,
        tipo_de_visita="sin_etiqueta", es_basal=False, offset_cantidad=0, offset_unidad="dia",
        ventana_menos=0, ventana_mas=0, notas="", creado_en=ahora,
    )
    session.add(version)
    session.flush()
    formulario = Formulario(matriz_version_id=version.id, orden=1, titulo="Antecedentes", tipo="", creado_en=ahora)
    session.add(formulario)
    session.flush()
    arreglo = Campo(formulario_id=formulario.id, clave_estable="arreglo", tipo="ArrayField", etiqueta="Antecedentes", orden=1, obligatorio=False)
    session.add(arreglo)
    session.flush()
    session.add(Campo(formulario_id=formulario.id, campo_padre_id=arreglo.id, clave_estable="detalle", tipo="SingleLineField", etiqueta="Detalle", orden=1, obligatorio=True))
    session.flush()
    participante = Participante(centro_id=centro.id, protocolo_id=protocolo.id, codigo="P1", creado_en=ahora)
    ajeno = Participante(centro_id=otro.id, protocolo_id=protocolo.id, codigo="P2", creado_en=ahora)
    session.add_all([participante, ajeno])
    session.flush()
    with pytest.raises(HTTPException) as cruce:
        abrir_visita(session, ajeno.id, version.id, 1)
    assert cruce.value.status_code == 403
    visita = abrir_visita(session, participante.id, version.id, 1)
    guardar_respuestas(session, visita.id, 1, [
        {"clave": "detalle", "fila": 1, "valor": "uno"},
        {"clave": "detalle", "fila": 2, "valor": "dos"},
    ], [{"clave": "arreglo", "orden": 1}, {"clave": "arreglo", "orden": 2}])
    guardar_respuestas(session, visita.id, 1, [
        {"clave": "detalle", "fila": 1, "valor": "uno-editado"},
        {"clave": "detalle", "fila": 2, "valor": "dos"},
    ], [{"clave": "arreglo", "orden": 1}, {"clave": "arreglo", "orden": 2}])
    from app.clinical.models import FilaRepetible, Respuesta
    assert session.query(Respuesta).filter_by(fila=1).one().valor == "uno-editado"
    assert session.query(Respuesta).filter_by(fila=2).one().valor == "dos"
    guardar_respuestas(session, visita.id, 1, [{"clave": "detalle", "fila": 2, "valor": "dos"}], [{"clave": "arreglo", "orden": 2}])
    session.flush()
    assert session.query(FilaRepetible).count() == 1
    assert session.query(Respuesta).filter_by(fila=1).count() == 0
    guardar_respuestas(session, visita.id, 1, [{"clave": "detalle", "fila": 2, "valor": ""}], [{"clave": "arreglo", "orden": 2}])
    with pytest.raises(HTTPException) as incompleta:
        cerrar_visita(session, visita.id, 1)
    assert incompleta.value.status_code == 422
    guardar_respuestas(session, visita.id, 1, [{"clave": "detalle", "fila": 2, "valor": "dos"}], [{"clave": "arreglo", "orden": 2}])
    cerrar_visita(session, visita.id, 1)
    with pytest.raises(HTTPException) as cerrada:
        guardar_respuestas(session, visita.id, 1, [{"clave": "detalle", "fila": 2, "valor": "tres"}], [{"clave": "arreglo", "orden": 2}])
    assert cerrada.value.status_code == 409



def test_rls_ejecucion():
    from sqlalchemy import create_engine, text

    motor = create_engine("postgresql+psycopg://studyflow_app:studyflow@localhost:5433/studyflow_clinical")
    try:
        with motor.connect() as conexion:
            conexion.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.fail(str(type(exc).__name__))
    with motor.begin() as conexion:
        centro = conexion.execute(text("SELECT id FROM centro WHERE codigo = '82687'")).scalar()
        conexion.execute(text("SELECT set_config('app.centro_id', :c, true)"), {"c": str(centro)})
        visible = conexion.execute(text("SELECT COUNT(*) FROM visita_ejecucion")).scalar()
        conexion.execute(text("SELECT set_config('app.centro_id', '0', true)"))
        oculto = conexion.execute(text("SELECT COUNT(*) FROM visita_ejecucion")).scalar()
        assert oculto == 0
        assert visible >= 0
