from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.clinical.alpha_import import ImportacionRechazada
from app.clinical.alpha_paquete import preparar_paquete
from app.clinical.matrices import importar_alpha
from app.clinical.models import Asignacion, Base, Campo, CatalogoSelector, Centro, Etapa, Formulario, Protocolo, Rol, Usuario
from app.clinical.contexto import resolver_contexto

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)


def _sesion():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    if session.query(Etapa).count() == 0:
        session.add(Etapa(codigo="seleccion", nombre="Selección"))
        centro = Centro(codigo="82687", nombre="Centro piloto", creado_en=ahora)
        usuario = Usuario(nombre_para_mostrar="Operador", activo=True, creado_en=ahora)
        rol = Rol(codigo="coordinador-paquete", nombre="Coordinador")
        session.add_all([centro, usuario, rol])
        session.flush()
        session.add(Asignacion(usuario_id=usuario.id, rol_id=rol.id, centro_id=centro.id, desde=ahora, creado_en=ahora))
        for codigo in ("RoutesOfAdministration", "Units", "Frequencies", "Intensity", "Actions", "RelationWithDrugs"):
            session.add(CatalogoSelector(codigo=codigo, nombre=codigo))
        session.commit()
    return session


def _alpha():
    campo = {
        "id": "11111111-1111-1111-1111-111111111111",
        "_t": "BooleanField",
        "label": "Acepta",
        "order": 1,
        "required": True,
        "conditional": ["22222222-2222-2222-2222-222222222222"],
        "syncTo": "",
    }
    oculto = {"id": "22222222-2222-2222-2222-222222222222", "_t": "DateField", "label": "Fecha", "order": 2}
    arreglo = {
        "id": "33333333-3333-3333-3333-333333333333",
        "_t": "ArrayField",
        "label": "Antecedentes",
        "order": 3,
        "componentsType": "AdverseEvents",
        "template": [{"id": "44444444-4444-4444-4444-444444444444", "_t": "SnomedField", "label": "Evento", "order": 1, "syncTo": "AdverseEvent"}],
    }
    return {
        "documentos": [
            {"id": 28, "protocolNumber": "J2A-MC-GZVA", "title": "Estudio", "fullTitle": "Estudio completo"},
            {
                "id": 1578,
                "crossVersionId": 1526,
                "version": 5,
                "order": 1,
                "title": "V1 Selección",
                "stateName": "Activa",
                "stageName": "seleccion",
                "offset": 6,
                "offsetUnit": "semana",
            },
            {"visitId": 1578, "forms": [{"id": 16016, "order": 1, "title": "Consentimiento", "type": "", "fields": [campo, oculto, arreglo]}]},
            {"RoutesOfAdministration": [{"code": "1", "title": "Oral"}]},
        ]
    }


def test_reconoce_alpha_e_importa_sin_duplicar():
    session = _sesion()
    ctx = resolver_contexto(session, session.query(Usuario).one().id, None)
    primero = importar_alpha(_alpha(), session, ctx)
    session.commit()
    assert primero["omitidos"] == []
    assert session.scalar(select(func.count()).select_from(Formulario)) == 1
    assert session.scalar(select(func.count()).select_from(Campo)) == 4
    segundo = importar_alpha(_alpha(), session, ctx)
    session.commit()
    assert segundo["omitidos"][0]["numero"] == 5
    assert session.query(Protocolo).count() == 1


def test_no_adivina_el_estado_numerico_y_no_deja_datos():
    session = _sesion()
    ctx = resolver_contexto(session, session.query(Usuario).one().id, None)
    antes = session.query(Protocolo).count()
    documento = _alpha()
    documento["documentos"][1]["stateName"] = None
    documento["documentos"][1]["state"] = 9
    with pytest.raises(HTTPException) as exc:
        importar_alpha(documento, session, ctx)
    assert exc.value.status_code == 422
    assert session.query(Protocolo).count() == antes


def test_dry_run_no_escribe():
    session = _sesion()
    antes = session.query(Protocolo).count()
    ctx = resolver_contexto(session, session.query(Usuario).one().id, None)
    resultado = importar_alpha(_alpha(), session, ctx, dry_run=True)
    session.commit()
    assert resultado["dry_run"] is True
    assert session.query(Protocolo).count() == antes


def test_la_captura_de_pantalla_no_se_importa():
    with pytest.raises(ImportacionRechazada) as exc:
        preparar_paquete({"formularios": [{"nombre": "Consentimiento", "campos": [{"tipo": "text", "etiqueta": "A"}]}], "nota": "", "version": "0.8"})
    assert "captura de pantalla" in str(exc.value)


def test_los_archivos_reales_disponibles_no_son_la_definicion():
    from pathlib import Path

    archivo = Path(r"C:\Users\pulei\Downloads\StudyFlow_Alpha_formularios_2026-11-28 (5).json")
    if not archivo.exists():
        pytest.skip("no está la captura local")
    import json

    data = json.loads(archivo.read_text(encoding="utf-8"))
    assert len(data["formularios"]) == 15
    assert sum(len(item["campos"]) for item in data["formularios"]) == 169
    with pytest.raises(ImportacionRechazada):
        preparar_paquete(data)
