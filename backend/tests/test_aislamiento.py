from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.clinical.alpha_import import importar_estructura
from app.clinical.models import Base, Etapa, Importacion, Protocolo, ReferenciaExterna


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine)
    session.add(Etapa(codigo="seleccion", nombre="Selección"))
    session.commit()
    return session


def _payload(centro: str, origen: str):
    return {
        "centro": {"codigo": centro, "nombre": centro, "numero_de_centro": "1"},
        "protocolo": {"codigo": "MISMO-CODIGO", "titulo": "Estudio", "referencia_origen": origen},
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
                    }
                ],
            }
        ],
    }


def test_el_mismo_codigo_queda_aislado_por_centro():
    session = _session()
    importar_estructura(session, _payload("centro-a", "28"))
    importar_estructura(session, _payload("centro-b", "28"))
    session.commit()
    assert session.query(Protocolo).count() == 2
    refs = session.scalars(select(ReferenciaExterna).where(ReferenciaExterna.id_externo == "28")).all()
    assert len(refs) == 2
    assert {item.centro_id for item in refs} == {refs[0].centro_id, refs[1].centro_id}
    assert len({item.centro_id for item in refs}) == 2
    assert session.query(Importacion).count() == 2
