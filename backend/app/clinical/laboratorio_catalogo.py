"""Catálogo extensible de analitos (Etapa 4A).

Los analitos se definen en config/laboratorio_analitos.json.
Agregar un analito no requiere cambiar el código central de series, 360° ni auditoría.
No se convierten unidades ni se infieren rangos/CS-NCS.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

# __file__ = .../app/clinical/laboratorio_catalogo.py → parents[2] = backend/
_CONFIG = Path(__file__).resolve().parents[2] / "config" / "laboratorio_analitos.json"


@lru_cache(maxsize=1)
def _cargar() -> dict:
    with _CONFIG.open(encoding="utf-8") as fh:
        return json.load(fh)


def recargar_catalogo() -> None:
    _cargar.cache_clear()


def analitos() -> dict[str, dict]:
    return dict(_cargar().get("analitos") or {})


def meta() -> dict:
    return dict(_cargar().get("_meta") or {})


def listar_analitos(*, priorizar: bool = True) -> list[dict]:
    items = []
    for codigo, cfg in analitos().items():
        items.append({
            "codigo": codigo,
            "etiqueta": cfg.get("etiqueta") or codigo,
            "aliases": list(cfg.get("aliases") or []),
            "unidades_aceptadas": list(cfg.get("unidades_aceptadas") or []),
            "unidad_preferida": cfg.get("unidad_preferida"),
            "prioridad": int(cfg.get("prioridad") or 999),
            "qa_cambio_llamativo": dict(cfg.get("qa_cambio_llamativo") or {}),
        })
    if priorizar:
        items.sort(key=lambda x: (x["prioridad"], x["codigo"]))
    else:
        items.sort(key=lambda x: x["codigo"])
    return items


def normalizar_codigo(texto: str | None) -> str | None:
    """Resuelve alias → código de catálogo. Si no hay match, None (no inventa)."""
    bruto = str(texto or "").strip().casefold()
    if not bruto:
        return None
    for codigo, cfg in analitos().items():
        if bruto == codigo.casefold():
            return codigo
        for alias in cfg.get("aliases") or []:
            if bruto == str(alias).casefold():
                return codigo
    return None


def unidades_aceptadas(codigo: str) -> set[str]:
    cfg = analitos().get(codigo) or {}
    return {str(u).casefold() for u in (cfg.get("unidades_aceptadas") or [])}


def unidad_compatible(codigo: str, unidad: str | None) -> bool | None:
    """True/False si el analito está en catálogo; None si el analito es desconocido."""
    aceptadas = unidades_aceptadas(codigo)
    if not aceptadas:
        return None
    if unidad is None or not str(unidad).strip():
        return False
    return str(unidad).strip().casefold() in aceptadas


def umbral_cambio(codigo: str) -> dict:
    cfg = analitos().get(codigo) or {}
    return dict(cfg.get("qa_cambio_llamativo") or {})


def etiqueta(codigo: str) -> str:
    cfg = analitos().get(codigo) or {}
    return str(cfg.get("etiqueta") or codigo)
