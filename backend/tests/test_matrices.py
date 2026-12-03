import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.clinical.alpha_import import ImportacionRechazada, importar_estructura
from app.clinical.models import Base, Etapa, MatrizVersion, VersionInmutable


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add_all([Etapa(codigo="seleccion", nombre="Selección"), Etapa(codigo="randomizacion", nombre="Randomización")])
    session.commit()
    return session


def _payload():
    return {
        "protocolo": {"codigo": "DEMO-MATRIZ", "titulo": "Protocolo de estructura", "fase": "3", "estado": "vigente"},
        "centros": [{"codigo": "C-DEMO", "nombre": "Centro de estructura", "numero_de_centro": "1"}],
        "matrices": [
            {
                "codigo_logico": 9001,
                "orden": 1,
                "versiones": [
                    {
                        "numero": 1,
                        "estado": "historica",
                        "titulo": "V1",
                        "etapa": "seleccion",
                        "orden": 1,
                        "offset_cantidad": 28,
                        "offset_unidad": "dia",
                        "ventana_menos": 0,
                        "ventana_mas": 0,
                        "es_basal": False,
                        "referencia_origen": "100",
                    },
                    {
                        "numero": 2,
                        "estado": "vigente",
                        "titulo": "V1",
                        "etapa": "seleccion",
                        "orden": 1,
                        "offset_cantidad": 6,
                        "offset_unidad": "semana",
                        "ventana_menos": 0,
                        "ventana_mas": 0,
                        "es_basal": False,
                        "referencia_origen": "101",
                    },
                ],
            }
        ],
    }


def test_importacion_crea_hoja_logica_y_versiones():
    session = _session()
    resultado = importar_estructura(session, _payload())
    session.commit()
    assert resultado["faltantes"]
    versiones = session.scalars(select(MatrizVersion).order_by(MatrizVersion.numero)).all()
    assert [item.numero for item in versiones] == [1, 2]
    assert versiones[0].estado == "historica"
    assert versiones[1].offset_unidad == "semana"
    assert versiones[0].matriz.codigo_logico == 9001


def test_importacion_rechaza_personas_y_visitas_ejecutadas():
    session = _session()
    payload = _payload()
    payload["patients"] = [{"id": "no-copiar"}]
    with pytest.raises(ImportacionRechazada):
        importar_estructura(session, payload)


def test_version_historica_no_se_sobrescribe():
    session = _session()
    importar_estructura(session, _payload())
    session.commit()
    historica = session.scalars(select(MatrizVersion).where(MatrizVersion.numero == 1)).one()
    historica.offset_cantidad = 1
    with pytest.raises(VersionInmutable):
        session.commit()


def test_vigente_puede_pasar_a_historica_sin_cambiar_el_offset():
    session = _session()
    importar_estructura(session, _payload())
    session.commit()
    vigente = session.scalars(select(MatrizVersion).where(MatrizVersion.estado == "vigente")).one()
    vigente.estado = "historica"
    session.commit()
    assert vigente.offset_cantidad == 6
