"""Mapa de campos clave (PA/FC/antropometría/FCI/EA) sobre extracciones en studyflow_alpha."""

from __future__ import annotations

import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ExtraccionCorrida, ExtraccionDocumento

VARIABLES = (
    "pa_sistolica",
    "pa_diastolica",
    "fc",
    "hora",
    "peso",
    "talla",
    "cintura",
    "consentimiento_inicio",
    "eventos_adversos",
)


def _plano(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in base if unicodedata.category(c) != "Mn").lower().strip()


def _walk_campos(nodo, acc: list[dict] | None = None) -> list[dict]:
    acc = acc if acc is not None else []
    if isinstance(nodo, list):
        for item in nodo:
            _walk_campos(item, acc)
        return acc
    if not isinstance(nodo, dict):
        return acc
    if nodo.get("label") or nodo.get("etiqueta") or nodo.get("_t") or nodo.get("id"):
        acc.append(nodo)
    for clave in ("fields", "template", "componentTemplate", "components"):
        hijo = nodo.get(clave)
        if hijo:
            _walk_campos(hijo, acc)
    return acc


def _seccion_util(titulo: str) -> str | None:
    plano = _plano(titulo)
    # Signos primero: títulos mixtos "Signos vitales (con datos antropométricos)".
    if "signos vitales" in plano:
        return "signos_vitales"
    if "antropometr" in plano or "antroprom" in plano:
        return "antropometria"
    if (
        "consentimiento" in plano
        or "fci" in plano
        or "icf" in plano
        or ("firma" in plano and (" fi " in f" {plano} " or plano.endswith(" fi")))
    ):
        return "consentimiento"
    if "eventos adversos" in plano or "evento adverso" in plano:
        return "eventos_adversos"
    return None


def _tipo_campo(campo: dict) -> str:
    return str(campo.get("_t") or campo.get("tipo") or "")


def _es_numerico(campo: dict) -> bool:
    tipo = _tipo_campo(campo).lower()
    return any(t in tipo for t in ("integer", "decimal", "number", "float"))


def _es_medida(campo: dict) -> bool:
    """Alpha a veces carga PAS/PAD/FC/peso como SingleLineField."""
    if _es_numerico(campo):
        return True
    tipo = _tipo_campo(campo).lower()
    return "singleline" in tipo


def _es_tiempo(campo: dict) -> bool:
    return "time" in _tipo_campo(campo).lower()


def _es_boolean(campo: dict) -> bool:
    tipo = _tipo_campo(campo).lower()
    return "boolean" in tipo or "yesno" in tipo


def _es_pas(etiqueta: str) -> bool:
    return "sistol" in etiqueta or etiqueta == "pas" or etiqueta.startswith("pas ") or etiqueta.startswith("pas (")


def _es_pad(etiqueta: str) -> bool:
    return "diastol" in etiqueta or etiqueta == "pad" or etiqueta.startswith("pad ") or etiqueta.startswith("pad (")


def _es_hora_signos(etiqueta: str) -> bool:
    if "fin" in etiqueta:
        return False
    return (
        etiqueta == "hora"
        or etiqueta.startswith("hora ")
        or etiqueta.startswith("horario")
    )


def _es_inicio_fci(etiqueta: str) -> bool:
    if "fin" in etiqueta:
        return False
    return "inicio" in etiqueta or "comienzo" in etiqueta


def clasificar_campo(campo: dict, seccion: str | None) -> str | None:
    """Devuelve la variable StudyFlow o None. Evita falsos positivos de elegibilidad."""
    etiqueta = _plano(str(campo.get("label") or campo.get("etiqueta") or ""))
    sync = str(campo.get("syncTo") or campo.get("name") or "")
    sync_l = sync.lower()

    if seccion == "antropometria" or sync_l in {"height", "weight", "waist"}:
        if sync_l == "weight" or (etiqueta.startswith("peso") and _es_medida(campo)):
            return "peso"
        if sync_l == "height" or ((etiqueta.startswith("altura") or etiqueta.startswith("talla")) and _es_medida(campo)):
            return "talla"
        if sync_l == "waist" or ("cintura" in etiqueta and _es_medida(campo) and len(etiqueta) < 80):
            return "cintura"

    if seccion == "signos_vitales":
        if _es_tiempo(campo) and _es_hora_signos(etiqueta):
            return "hora"
        if _es_pas(etiqueta) and _es_medida(campo):
            return "pa_sistolica"
        if _es_pad(etiqueta) and _es_medida(campo):
            return "pa_diastolica"
        if (etiqueta == "fc" or etiqueta.startswith("fc ") or etiqueta.startswith("fc (") or "frecuencia cardi" in etiqueta) and _es_medida(campo):
            return "fc"
        # Formularios mixtos: "Signos vitales (con peso)".
        if sync_l == "weight" or (etiqueta.startswith("peso") and _es_medida(campo)):
            return "peso"
        if sync_l == "height" or ((etiqueta.startswith("altura") or etiqueta.startswith("talla")) and _es_medida(campo)):
            return "talla"
        if sync_l == "waist" or ("cintura" in etiqueta and _es_medida(campo) and len(etiqueta) < 80):
            return "cintura"

    if seccion == "consentimiento":
        if _es_tiempo(campo) and _es_inicio_fci(etiqueta):
            return "consentimiento_inicio"

    if seccion == "eventos_adversos":
        if _es_boolean(campo) and any(p in etiqueta for p in ("tuvo", "hubo", "activo", "evento adverso", "eventos adversos")):
            if "solapa" in etiqueta or "historia clinica" in etiqueta:
                return None
            return "eventos_adversos"

    return None


def mapa_de_formularios(forms: list, *, formulario_meta: dict | None = None) -> list[dict]:
    """Arma filas de mapa a partir de forms Alpha (definición administrativa)."""
    salida: list[dict] = []
    for form in forms or []:
        if not isinstance(form, dict):
            continue
        # Contador por formulario: el mismo UUID de signos se reutiliza en varias visitas.
        contadores: dict[str, int] = {}
        titulo = str(form.get("title") or form.get("nombre") or "")
        seccion = _seccion_util(titulo)
        form_id = form.get("id")
        visit_id = form.get("visitId") or (formulario_meta or {}).get("visitId")
        for campo in _walk_campos(form.get("fields") or form.get("campos") or []):
            variable = clasificar_campo(campo, seccion)
            if variable is None:
                continue
            contadores[variable] = contadores.get(variable, 0) + 1
            toma = contadores[variable] if variable in {"pa_sistolica", "pa_diastolica", "fc", "hora", "cintura", "consentimiento_inicio"} else None
            if variable in {"peso", "talla", "eventos_adversos"}:
                toma = None
            salida.append({
                "variable": variable,
                "toma": toma,
                "etiqueta": str(campo.get("label") or campo.get("etiqueta") or ""),
                "campo_id": None if campo.get("id") is None else str(campo["id"]),
                "tipo_alpha": _tipo_campo(campo) or None,
                "sync_to": campo.get("syncTo") or None,
                "formulario_id": form_id,
                "formulario": titulo,
                "visit_id": visit_id,
                "seccion": seccion,
            })
    return salida


def _forms_de_documento(payload: dict) -> list[dict]:
    if not isinstance(payload, dict):
        return []
    if isinstance(payload.get("forms"), list):
        forms = []
        for form in payload["forms"]:
            if isinstance(form, dict):
                fila = dict(form)
                if payload.get("visitId") is not None and fila.get("visitId") is None:
                    fila["visitId"] = payload["visitId"]
                forms.append(fila)
        return forms
    if payload.get("fields") or payload.get("_Fields"):
        return [payload]
    return []


def mapa_de_corrida(session: Session, corrida_id: int) -> dict | None:
    corrida = session.get(ExtraccionCorrida, corrida_id)
    if corrida is None:
        return None
    docs = session.scalars(select(ExtraccionDocumento).where(ExtraccionDocumento.corrida_id == corrida_id)).all()
    forms: list[dict] = []
    for doc in docs:
        if doc.tipo != "formularios":
            continue
        forms.extend(_forms_de_documento(doc.payload or {}))
    campos = mapa_de_formularios(forms)
    cobertura = {var: sum(1 for c in campos if c["variable"] == var) for var in VARIABLES}
    return {
        "corrida_id": corrida.id,
        "protocolo_alpha_id": corrida.protocolo_alpha_id,
        "codigo_protocolo": corrida.codigo_protocolo,
        "centro_alpha": corrida.centro_alpha,
        "capturado_en": corrida.capturado_en.isoformat() if corrida.capturado_en else None,
        "cobertura": cobertura,
        "campos": campos,
    }


def _ultimas_corridas(session: Session, protocolo: str | None = None) -> list[ExtraccionCorrida]:
    filas = session.scalars(select(ExtraccionCorrida).order_by(ExtraccionCorrida.capturado_en.desc(), ExtraccionCorrida.id.desc())).all()
    vistos: set[int] = set()
    elegidas: list[ExtraccionCorrida] = []
    filtro = (protocolo or "").strip()
    for fila in filas:
        if fila.protocolo_alpha_id in vistos:
            continue
        if filtro:
            if filtro.isdigit():
                if fila.protocolo_alpha_id != int(filtro):
                    continue
            elif fila.codigo_protocolo.strip() != filtro:
                continue
        vistos.add(fila.protocolo_alpha_id)
        elegidas.append(fila)
    return elegidas


def listar_mapas(session: Session, protocolo: str | None = None) -> list[dict]:
    salida = []
    for corrida in _ultimas_corridas(session, protocolo):
        mapa = mapa_de_corrida(session, corrida.id)
        if mapa is not None:
            salida.append(mapa)
    return salida


def resolver_mapa(session: Session, protocolo: str) -> dict | None:
    """Última extracción del protocolo. Acepta código Alpha, id numérico o sufijo (GZVA)."""
    pedido = (protocolo or "").strip()
    if not pedido:
        return None
    exactos = listar_mapas(session, pedido)
    if exactos:
        return exactos[0]
    pedido_plano = _plano(pedido).replace(" ", "")
    for mapa in listar_mapas(session):
        codigo = _plano(mapa.get("codigo_protocolo") or "").replace(" ", "")
        if not codigo:
            continue
        if pedido_plano == codigo or codigo.endswith(pedido_plano) or pedido_plano.endswith(codigo):
            return mapa
        if pedido_plano in codigo or codigo in pedido_plano:
            return mapa
    return None


def resumen_mapas(mapas: list[dict]) -> dict:
    return {
        "protocolos": len(mapas),
        "con_pa": sum(1 for m in mapas if m["cobertura"].get("pa_sistolica")),
        "con_fc": sum(1 for m in mapas if m["cobertura"].get("fc")),
        "con_peso": sum(1 for m in mapas if m["cobertura"].get("peso")),
        "con_talla": sum(1 for m in mapas if m["cobertura"].get("talla")),
        "con_cintura": sum(1 for m in mapas if m["cobertura"].get("cintura")),
        "con_fci": sum(1 for m in mapas if m["cobertura"].get("consentimiento_inicio")),
        "con_ea": sum(1 for m in mapas if m["cobertura"].get("eventos_adversos")),
    }
