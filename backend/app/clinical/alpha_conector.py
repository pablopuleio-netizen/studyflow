"""Conector de lectura por centro. El secreto vive fuera de la base y del código.

Alpha publica grant_types_supported con client_credentials y el token en
https://identity.alpha-cr.com.ar/connect/token. No hay un client_id de StudyFlow
ni un scope de lectura confirmado: sin el archivo del centro no se llama a Alpha.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from sqlalchemy import select
from sqlalchemy.orm import Session

from .laboratorio import aplicar_lectura, escalar, referencias_de_listado
from .models import ConexionOrigen, ConsultaConector, ReferenciaExterna, VisitaEjecucion

SISTEMA = "alpha"
PAGINA = 5
TOKEN_PUBLICADO = "https://identity.alpha-cr.com.ar/connect/token"


class Transporte:
    def token(self, url: str, cuerpo: dict) -> dict:
        raise NotImplementedError

    def leer(self, url: str, token: str) -> dict:
        raise NotImplementedError


class HttpTransporte(Transporte):
    """Solo GET de datos y el POST de token. No escribe en Alpha."""

    def token(self, url: str, cuerpo: dict) -> dict:
        pedido = Request(url, data=urlencode(cuerpo).encode(), method="POST")
        return json.loads(_abrir(pedido))

    def leer(self, url: str, token: str) -> dict:
        pedido = Request(url, method="GET", headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
        datos = json.loads(_abrir(pedido))
        if isinstance(datos, str):
            datos = json.loads(datos)
        return datos


def _abrir(pedido: Request) -> str:
    try:
        with urlopen(pedido, timeout=30) as respuesta:
            return respuesta.read().decode()
    except HTTPError as exc:
        raise RuntimeError(f"alpha respondió {exc.code}") from None


def ciclo(session: Session, centro_id: int, transporte: Transporte, ahora: datetime | None = None) -> ConsultaConector:
    ahora = ahora or datetime.now(timezone.utc)
    estado = _estado(session, centro_id)
    estado.ultima_consulta = ahora
    conexion = session.scalar(select(ConexionOrigen).where(ConexionOrigen.centro_id == centro_id, ConexionOrigen.sistema == SISTEMA, ConexionOrigen.activa.is_(True)))
    secreto = _secreto(conexion.secreto_ref) if conexion is not None else None
    if conexion is None or secreto is None:
        estado.estado = "sin_credencial"
        estado.ultimo_error = "el centro no tiene credencial de lectura"
        return estado
    try:
        acceso = transporte.token(secreto.get("token_url") or TOKEN_PUBLICADO, _cuerpo_token(secreto))
        token = str(acceso.get("access_token") or "")
        if not token:
            raise RuntimeError("el token no llegó")
        _recorrer(session, conexion, secreto, token, transporte, estado)
        estado.estado = "conectado"
        estado.ultimo_error = None
        escalar(session, ahora)
    except Exception as exc:
        estado.estado = "error"
        estado.ultimo_error = str(exc)[:300]
    return estado


def _recorrer(session: Session, conexion: ConexionOrigen, secreto: dict, token: str, transporte: Transporte, estado: ConsultaConector) -> None:
    base = conexion.url_base.rstrip("/")
    for protocolo in secreto.get("protocolos") or []:
        url = f"{base}/api/v1/visitTracking/{int(protocolo)}/visitTracking?pageIndex={estado.pagina}&pageSize={PAGINA}&sortField=numberinprotocol"
        lista = transporte.leer(url, token)
        pacientes = (lista.get("patients") or {}).get("data") or []
        for ref in referencias_de_listado(lista):
            visita = _visita_local(session, conexion.centro_id, ref["visita_id"])
            if visita is None:
                continue
            forms_url = f"{base}/api/v1/visitTracking/{int(protocolo)}/visitTracking/{ref['crossVersionId']}/patient/{quote(ref['numberInProtocol'])}/forms"
            forms = transporte.leer(forms_url, token)
            aplicar_lectura(session, visita, _protocolo_local(session, visita), forms.get("forms") or [], None)
        if len(pacientes) < PAGINA:
            estado.pagina = 1
        else:
            estado.pagina += 1


def _protocolo_local(session: Session, visita: VisitaEjecucion) -> int:
    from .models import Participante

    participante = session.get(Participante, visita.participante_id)
    return participante.protocolo_id


def _visita_local(session: Session, centro_id: int, visita_alpha: int | None) -> VisitaEjecucion | None:
    if not visita_alpha:
        return None
    ref = session.scalar(
        select(ReferenciaExterna).where(
            ReferenciaExterna.centro_id == centro_id,
            ReferenciaExterna.sistema == SISTEMA,
            ReferenciaExterna.tipo == "visita",
            ReferenciaExterna.id_externo == str(visita_alpha),
        )
    )
    if ref is None:
        return None
    visita = session.get(VisitaEjecucion, ref.entidad_id)
    if visita is None or visita.centro_id != centro_id:
        return None
    return visita


def _cuerpo_token(secreto: dict) -> dict:
    cuerpo = {"grant_type": "client_credentials", "client_id": secreto["client_id"], "client_secret": secreto["client_secret"]}
    if secreto.get("scope"):
        cuerpo["scope"] = secreto["scope"]
    return cuerpo


def _secreto(referencia: str) -> dict | None:
    raiz = Path(__file__).resolve().parents[2] / "secrets"
    archivo = (raiz / referencia).resolve()
    if raiz.resolve() not in archivo.parents or not archivo.is_file():
        return None
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    if not datos.get("client_id") or not datos.get("client_secret"):
        return None
    return datos


def _estado(session: Session, centro_id: int) -> ConsultaConector:
    fila = session.scalar(select(ConsultaConector).where(ConsultaConector.centro_id == centro_id, ConsultaConector.sistema == SISTEMA))
    if fila is None:
        fila = ConsultaConector(centro_id=centro_id, sistema=SISTEMA, estado="sin_credencial", pagina=1)
        session.add(fila)
        session.flush()
    return fila
