"""Utilidades del motor: parseo, compatibilidad de mediciones, huellas."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timezone

from ..models import MedicionHistorica

UNIDADES_OK = {
    "peso": {"kg", "kilogramos"},
    "talla": {"cm", "centimetros", "centímetros"},
    "cintura": {"cm", "centimetros", "centímetros"},
    "pa_sistolica": {"mmhg", "mm hg"},
    "pa_diastolica": {"mmhg", "mm hg"},
    "fc": {"lpm", "bpm", "lat/min"},
}


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def numero(valor) -> float | None:
    try:
        return float(str(valor or "").replace(",", ".").strip())
    except ValueError:
        return None


def minuto(hora: str | None) -> int | None:
    texto = str(hora or "").strip()
    if len(texto) >= 5 and texto[2] == ":":
        try:
            return int(texto[:2]) * 60 + int(texto[3:5])
        except ValueError:
            return None
    return None


def orden_visita(filas: list[MedicionHistorica]) -> tuple:
    muestra = filas[0]
    visita = (muestra.visita or "").upper().replace(" ", "")
    numero_v = 10**6
    if visita.startswith("V") and visita[1:].isdigit():
        numero_v = int(visita[1:])
    fecha = (muestra.fecha_clinica or muestra.fecha)
    fecha_ord = fecha.toordinal() if fecha else 0
    return (fecha_ord, numero_v, muestra.visita_origen)


def fecha_de(filas: list[MedicionHistorica]) -> date | None:
    for f in filas:
        if f.fecha_clinica:
            return f.fecha_clinica
        if f.fecha:
            return f.fecha
    return None


def dias_entre(a: date | None, b: date | None) -> int | None:
    if a is None or b is None:
        return None
    return abs((b - a).days)


def toma_norm(toma) -> int:
    if toma is None or toma == "" or toma == 0 or toma == "0":
        return 0
    try:
        return int(toma)
    except (TypeError, ValueError):
        return 0


def posicion_norm(pos: str | None) -> str:
    return str(pos or "").strip().casefold() or "sin_posicion"


def unidad_norm(u: str | None) -> str:
    return str(u or "").strip().casefold().replace(" ", "")


def mediciones_comparables(a: MedicionHistorica, b: MedicionHistorica) -> bool:
    """No comparar mediciones incompatibles (variable, posición o unidad distinta)."""
    if a.variable != b.variable:
        return False
    if posicion_norm(a.posicion) != posicion_norm(b.posicion) and a.posicion and b.posicion:
        return False
    ua = unidad_norm(a.unidad_canonica or a.unidad)
    ub = unidad_norm(b.unidad_canonica or b.unidad)
    if ua and ub and ua != ub:
        return False
    return True


def huella(payload: dict) -> str:
    texto = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:40]


def identidad_hallazgo(regla: str, version_mayor: int, protocolo: str, participante: str, visita_origen: str, clave: str) -> str:
    base = "|".join([regla, str(version_mayor), protocolo, participante, visita_origen, clave])
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:40]


def candidato(
    *,
    regla: str,
    version: int,
    categoria: str,
    protocolo: str,
    participante: str,
    visita: str,
    visita_origen: str,
    fecha_clinica: date | None,
    motivo: str,
    valores: dict,
    evidencia: dict,
    clave_identidad: str,
    fuente_datos: str,
) -> dict:
    ev_huella = huella({"valores": valores, "evidencia": evidencia})
    return {
        "regla_codigo": regla,
        "regla_version": version,
        "categoria": categoria,
        "protocolo": protocolo,
        "participante": participante,
        "visita": visita,
        "visita_origen": visita_origen,
        "fecha_clinica": fecha_clinica,
        "motivo": motivo[:400],
        "valores": valores,
        "evidencia": evidencia,
        "huella_evidencia": ev_huella,
        "identidad": identidad_hallazgo(regla, version, protocolo, participante, visita_origen, clave_identidad),
        "fuente_datos": fuente_datos,
    }
