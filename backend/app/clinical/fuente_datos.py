"""Procedencia de mediciones históricas: alpha / demo / test / desconocido.

No depende solo del prefijo del participante: combina señal explícita,
formato Alpha del código, lista de semillas conocidas y patrones de prueba.
"""

from __future__ import annotations

import re

FUENTES = ("alpha", "demo", "test", "desconocido")
FUENTES_CLINICAS = frozenset({"alpha"})
FUENTES_NO_CLINICAS = frozenset({"demo", "test", "desconocido"})

# Semillas conocidas de scripts de desarrollo (no solo prefijo).
_PARTICIPANTES_DEMO = frozenset({
    "DEMO-360",
    "DEMO-PARCIAL",
    "DEMO-TEL",
    "DEMO-UNO",
})
_VISITAS_DEMO = frozenset({"3601", "3602", "3603", "3604", "3605", "p1", "t1", "u1"})

# Participante Alpha típico: CODIGO-CENTRO-IDNUM (p. ej. J2A-MC-GZVA-82687-10293).
_RE_ALPHA_PART = re.compile(r"^[A-Z0-9]+(?:-[A-Z0-9]+)+-\d{4,}-\d{3,}$", re.IGNORECASE)
_RE_DEMO_PREF = re.compile(r"^DEMO([_-]|$)", re.IGNORECASE)
_RE_TEST_PREF = re.compile(r"^(FICTICIO|TEST|QA)([_-]|$)", re.IGNORECASE)


def normalizar_fuente(valor: str | None) -> str | None:
    texto = str(valor or "").strip().casefold()
    if not texto:
        return None
    if texto in FUENTES:
        return texto
    aliases = {
        "sintetico": "demo",
        "sintético": "demo",
        "seed": "demo",
        "ficticio": "test",
        "unknown": "desconocido",
        "real": "alpha",
    }
    return aliases.get(texto)


def clasificar_fuente(
    *,
    fuente_explicita: str | None = None,
    participante: str = "",
    protocolo: str = "",
    visita_origen: str = "",
    origen_captura: str | None = None,
) -> str:
    """Resuelve procedencia. Señal explícita gana; el resto combina evidencias.

    `origen_captura` es un default débil (p. ej. vía extractor → alpha): no anula
    evidencias demo/test detectadas por código de participante, visita seed o protocolo.
    """
    explicita = normalizar_fuente(fuente_explicita)
    if explicita:
        return explicita

    part = str(participante or "").strip()
    prot = str(protocolo or "").strip()
    visita = str(visita_origen or "").strip()

    evidencias: list[str] = []

    if part in _PARTICIPANTES_DEMO or visita in _VISITAS_DEMO:
        evidencias.append("demo")
    if _RE_DEMO_PREF.match(part) or _RE_DEMO_PREF.match(prot):
        evidencias.append("demo")

    if _RE_TEST_PREF.match(part) or _RE_TEST_PREF.match(prot):
        evidencias.append("test")

    if _RE_ALPHA_PART.match(part):
        evidencias.append("alpha")

    # Consenso: demo/test prevalecen sobre formato Alpha o canal de captura.
    if "demo" in evidencias:
        return "demo"
    if "test" in evidencias:
        return "test"
    if "alpha" in evidencias:
        return "alpha"

    canal = normalizar_fuente(origen_captura)
    if canal == "alpha":
        return "alpha"
    if canal in FUENTES:
        return canal
    return "desconocido"


def es_clinica(fuente: str | None) -> bool:
    return (fuente or "desconocido") in FUENTES_CLINICAS


def filtro_fuentes_clinicas(incluir_no_clinicos: bool = False) -> frozenset[str]:
    if incluir_no_clinicos:
        return frozenset(FUENTES)
    return FUENTES_CLINICAS
