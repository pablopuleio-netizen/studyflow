import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.clinical.alpha_conector import ciclo
from app.clinical.laboratorio import alertas_de
from app.clinical.models import (
    Base,
    Centro,
    ConexionOrigen,
    Evolucion,
    Participante,
    Protocolo,
    ReferenciaExterna,
    Usuario,
    VisitaEjecucion,
)

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)
SECRETO = Path(__file__).resolve().parents[1] / "secrets" / "centro-prueba.json"


class Falso:
    def __init__(self, paginas, forms, falla=False):
        self.paginas = paginas
        self.forms = forms
        self.falla = falla
        self.gets = []
        self.cuerpos = []

    def token(self, url, cuerpo):
        self.cuerpos.append(cuerpo)
        return {"access_token": "token-de-prueba"}

    def leer(self, url, token):
        assert token == "token-de-prueba"
        assert "fullName" not in url
        self.gets.append(url.split("?", 1)[0])
        if self.falla and "forms" in url:
            raise RuntimeError("corte")
        if "forms" in url:
            return self.forms
        return self.paginas


def _centro(session, codigo, visita_alpha, secreto):
    ahora = datetime.now(timezone.utc)
    centro = Centro(codigo=codigo, nombre=codigo, creado_en=ahora)
    session.add(centro)
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="P-" + codigo, titulo="P", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    participante = Participante(centro_id=centro.id, protocolo_id=protocolo.id, codigo="PRUEBA", creado_en=ahora)
    session.add(participante)
    session.flush()
    visita = VisitaEjecucion(centro_id=centro.id, participante_id=participante.id, matriz_version_id=1, estado="borrador", definicion={}, creado_en=ahora)
    session.add(visita)
    session.flush()
    session.add(Usuario(id=80 + centro.id, nombre_para_mostrar="Medico", activo=True, creado_en=ahora))
    session.add(Evolucion(centro_id=centro.id, visita_id=visita.id, texto="evolucion", creado_en=ahora, creado_por=80 + centro.id))
    session.add(ReferenciaExterna(centro_id=centro.id, sistema="alpha", tipo="visita", id_externo=str(visita_alpha), entidad="visita", entidad_id=visita.id, creado_en=ahora))
    if secreto:
        SECRETO.parent.mkdir(exist_ok=True)
        SECRETO.write_text(json.dumps({"client_id": "studyflow", "client_secret": "no-loguear", "protocolos": [28]}), encoding="utf-8")
        session.add(ConexionOrigen(centro_id=centro.id, sistema="alpha", url_base="https://alpha-cr.com.ar", secreto_ref="centro-prueba.json", activa=True, creado_en=ahora))
    session.flush()
    return centro, visita


LISTA = {"patients": {"data": [{"numberInProtocol": "P-1", "fullName": "No copiar", "visits": [{"id": 90, "crossVersionId": 1526}]}]}}
FORMS = {"forms": [{"title": "Laboratorio", "fields": [{"_t": "FileUploadField", "value": {"path": "ref-1", "validated": None, "uploaded": "2026-11-01T10:00:00+00:00"}}]}]}


def test_sin_credencial_no_consulta():
    session = Session(engine)
    centro, _visita = _centro(session, "CON-1", 90, False)
    estado = ciclo(session, centro.id, Falso(LISTA, FORMS))
    assert estado.estado == "sin_credencial"
    assert estado.ultimo_error


def test_lectura_alerta_una_vez_y_reanuda_tras_corte():
    session = Session(engine)
    centro, visita = _centro(session, "CON-2", 90, True)
    falso = Falso(LISTA, FORMS, falla=True)
    estado = ciclo(session, centro.id, falso, datetime(2026, 11, 2, tzinfo=timezone.utc))
    assert estado.estado == "error"
    assert estado.pagina == 1
    assert "no-loguear" not in (estado.ultimo_error or "")
    falso.falla = False
    estado = ciclo(session, centro.id, falso, datetime(2026, 11, 2, tzinfo=timezone.utc))
    assert estado.estado == "conectado"
    assert estado.ultimo_error is None
    medico = 80 + centro.id
    assert len(alertas_de(session, centro.id, medico)) == 1
    ciclo(session, centro.id, falso, datetime(2026, 11, 2, tzinfo=timezone.utc))
    assert len(alertas_de(session, centro.id, medico)) == 1
    assert falso.cuerpos[0]["grant_type"] == "client_credentials"
    otro = Centro(codigo="CON-3", nombre="CON-3", creado_en=datetime.now(timezone.utc))
    session.add(otro)
    session.flush()
    assert alertas_de(session, otro.id, medico) == []
    SECRETO.unlink(missing_ok=True)
    from app.clinical.laboratorio import escalar

    assert escalar(session, datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(days=6)) == 0
