import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.clinical.alpha_import import ImportacionRechazada, importar_estructura
from app.clinical.models import Base, Campo, CondicionDestino, Etapa, VersionInmutable


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add_all([Etapa(codigo="seleccion", nombre="Selección"), Etapa(codigo="randomizacion", nombre="Randomización")])
    session.commit()
    return session


def _base():
    return {
        "protocolo": {"codigo": "DEMO-FORM", "titulo": "Estructura de formularios"},
        "centros": [{"codigo": "C-FORM", "nombre": "Centro", "numero_de_centro": "1"}],
        "matrices": [
            {
                "codigo_logico": 9100,
                "orden": 1,
                "versiones": [
                    {
                        "numero": 1,
                        "estado": "historica",
                        "titulo": "V1",
                        "etapa": "seleccion",
                        "offset_cantidad": 6,
                        "offset_unidad": "semana",
                        "formularios": [
                            {
                                "orden": 1,
                                "titulo": "Electrocardiograma de prueba",
                                "tipo": "",
                                "referencia_origen": "f-1",
                                "campos": [
                                    {
                                        "clave_estable": "11111111-1111-1111-1111-111111111111",
                                        "tipo": "BooleanField",
                                        "etiqueta": "¿Se realizó?",
                                        "nombre": "BooleanField",
                                        "orden": 1,
                                        "obligatorio": True,
                                        "oculta_si_no": ["22222222-2222-2222-2222-222222222222"],
                                    },
                                    {
                                        "clave_estable": "22222222-2222-2222-2222-222222222222",
                                        "tipo": "TimeField",
                                        "etiqueta": "Horario",
                                        "nombre": "TimeField",
                                        "orden": 2,
                                        "obligatorio": True,
                                    },
                                    {
                                        "clave_estable": "33333333-3333-3333-3333-333333333333",
                                        "tipo": "ArrayField",
                                        "etiqueta": "",
                                        "nombre": "",
                                        "orden": 3,
                                        "components_type": "Drugs",
                                        "campos": [
                                            {
                                                "clave_estable": "44444444-4444-4444-4444-444444444444",
                                                "tipo": "SnomedField",
                                                "etiqueta": "Medicamento",
                                                "nombre": "Drug",
                                                "orden": 1,
                                                "obligatorio": True,
                                                "sync_to": "Drug",
                                                "snomed_expression": "404684003",
                                            }
                                        ],
                                    },
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }


def test_formulario_guarda_campo_condicion_y_array():
    session = _session()
    resultado = importar_estructura(session, _base())
    session.commit()
    assert resultado["faltantes"] == []
    campos = session.scalars(select(Campo)).all()
    assert {campo.tipo for campo in campos} == {"BooleanField", "TimeField", "ArrayField", "SnomedField"}
    hijo = session.scalars(select(Campo).where(Campo.tipo == "SnomedField")).one()
    assert hijo.campo_padre_id is not None
    assert hijo.sync_to == "Drug"
    assert session.scalars(select(CondicionDestino)).one().campo_destino_id is not None


def test_no_inventa_uuid_ni_acepta_un_valor_respondido():
    session = _session()
    payload = _base()
    del payload["matrices"][0]["versiones"][0]["formularios"][0]["campos"][0]["clave_estable"]
    with pytest.raises(ImportacionRechazada):
        importar_estructura(session, payload)
    session = _session()
    payload = _base()
    payload["matrices"][0]["versiones"][0]["formularios"][0]["campos"][1]["value"] = "08:00"
    with pytest.raises(ImportacionRechazada):
        importar_estructura(session, payload)


def test_version_publicada_bloquea_el_cambio_de_etiqueta():
    session = _session()
    importar_estructura(session, _base())
    session.commit()
    campo = session.scalars(select(Campo).where(Campo.tipo == "TimeField")).one()
    campo.etiqueta = "Otro horario"
    with pytest.raises(VersionInmutable):
        session.commit()
