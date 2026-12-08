"""Resolución de identidad de protocolo para histórico/estadísticas.

Reutiliza protocolo, referencia_externa y caratula_vinculo.
Los alias (p. ej. 02, GZVA) son por centro+protocolo, nunca globales.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import CaratulaVinculo, MedicionHistorica, Protocolo, ReferenciaExterna


@dataclass(frozen=True)
class ProtocoloResuelto:
    protocolo_id: int | None
    codigo_canonico: str
    etiqueta_recibida: str
    alpha_id: str | None
    aliases: tuple[str, ...]


def _norm(texto: str) -> str:
    return str(texto or "").strip()


def aliases_por_centro(session: Session, centro_id: int) -> dict[str, list[str]]:
    """codigo_canonico -> etiquetas conocidas (incluye el canónico)."""
    por_id: dict[int, Protocolo] = {
        p.id: p for p in session.scalars(select(Protocolo).where(Protocolo.centro_id == centro_id))
    }
    salida: dict[str, set[str]] = {}
    for p in por_id.values():
        salida.setdefault(p.codigo, set()).add(p.codigo)
        if p.referencia_origen:
            salida[p.codigo].add(str(p.referencia_origen).strip())

    for ref in session.scalars(
        select(ReferenciaExterna).where(
            ReferenciaExterna.centro_id == centro_id,
            ReferenciaExterna.sistema == "alpha",
            ReferenciaExterna.tipo.in_(("protocolo", "alias_codigo")),
        )
    ):
        if ref.entidad != "protocolo":
            continue
        proto = por_id.get(ref.entidad_id) or (session.get(Protocolo, ref.protocolo_id) if ref.protocolo_id else None)
        if proto is None or proto.centro_id != centro_id:
            continue
        salida.setdefault(proto.codigo, set()).add(proto.codigo)
        if ref.id_externo:
            salida[proto.codigo].add(str(ref.id_externo).strip())

    for vinculo in session.scalars(select(CaratulaVinculo).where(CaratulaVinculo.centro_id == centro_id)):
        proto = por_id.get(vinculo.protocolo_id)
        if proto is None:
            continue
        salida.setdefault(proto.codigo, set()).add(proto.codigo)
        if vinculo.codigo_calendario:
            salida[proto.codigo].add(str(vinculo.codigo_calendario).strip())

    return {codigo: sorted(etiquetas, key=lambda x: (len(x), x)) for codigo, etiquetas in salida.items()}


def resolver_protocolo(session: Session, centro_id: int, etiqueta: str) -> ProtocoloResuelto:
    recibida = _norm(etiqueta)
    mapa = aliases_por_centro(session, centro_id)
    # Exacto por código canónico.
    for codigo, etiquetas in mapa.items():
        if recibida.casefold() == codigo.casefold() or recibida in etiquetas:
            proto = session.scalar(
                select(Protocolo).where(Protocolo.centro_id == centro_id, Protocolo.codigo == codigo)
            )
            alpha = None
            if proto and proto.referencia_origen:
                alpha = str(proto.referencia_origen)
            elif recibida.isdigit():
                alpha = recibida
            return ProtocoloResuelto(
                protocolo_id=proto.id if proto else None,
                codigo_canonico=codigo,
                etiqueta_recibida=recibida,
                alpha_id=alpha,
                aliases=tuple(etiquetas),
            )
    # Alpha id numérico → referencia_origen / referencia_externa.
    if recibida.isdigit():
        proto = session.scalar(
            select(Protocolo).where(Protocolo.centro_id == centro_id, Protocolo.referencia_origen == recibida)
        )
        if proto is None:
            ref = session.scalar(
                select(ReferenciaExterna).where(
                    ReferenciaExterna.centro_id == centro_id,
                    ReferenciaExterna.sistema == "alpha",
                    ReferenciaExterna.tipo == "protocolo",
                    ReferenciaExterna.id_externo == recibida,
                    ReferenciaExterna.entidad == "protocolo",
                )
            )
            if ref is not None:
                proto = session.get(Protocolo, ref.entidad_id)
        if proto is not None and proto.centro_id == centro_id:
            aliases = tuple(mapa.get(proto.codigo, [proto.codigo]))
            return ProtocoloResuelto(
                protocolo_id=proto.id,
                codigo_canonico=proto.codigo,
                etiqueta_recibida=recibida,
                alpha_id=recibida,
                aliases=aliases if aliases else (proto.codigo, recibida),
            )
    # Sin match: la etiqueta recibida es su propio canónico provisional.
    return ProtocoloResuelto(
        protocolo_id=None,
        codigo_canonico=recibida,
        etiqueta_recibida=recibida,
        alpha_id=None,
        aliases=(recibida,),
    )


def etiquetas_equivalentes(session: Session, centro_id: int, etiqueta: str) -> list[str]:
    res = resolver_protocolo(session, centro_id, etiqueta)
    return list(res.aliases) if res.aliases else [res.codigo_canonico]


def normalizar_toma(toma) -> int:
    """None y 0 son la misma toma lógica (antropometría / sin índice)."""
    if toma is None or toma == 0 or toma == "0":
        return 0
    return int(toma)


def origen_id_canonico(codigo_canonico: str, participante: str, visita_origen: str, variable: str, toma) -> str:
    return "|".join([codigo_canonico, participante, str(visita_origen), variable, str(normalizar_toma(toma))])


def candidatos_origen_id(res: ProtocoloResuelto, participante: str, visita_origen: str, variable: str, toma) -> list[str]:
    vistos: list[str] = []
    for etiqueta in (res.codigo_canonico, *res.aliases, res.etiqueta_recibida):
        oid = origen_id_canonico(etiqueta, participante, visita_origen, variable, toma)
        if oid not in vistos:
            vistos.append(oid)
    return vistos


def dedupe_mediciones_lectura(filas: list[MedicionHistorica], *, canon: str | None = None) -> tuple[list[MedicionHistorica], list[dict]]:
    """Una medición lógica por (participante, visita_origen, variable, toma).

    Si hay valores distintos en pares equivalentes, conserva ambos y reporta conflicto.
    """
    grupos: dict[tuple, list[MedicionHistorica]] = {}
    for fila in filas:
        clave = (fila.participante, str(fila.visita_origen), fila.variable, normalizar_toma(fila.toma))
        grupos.setdefault(clave, []).append(fila)

    elegidas: list[MedicionHistorica] = []
    conflictos: list[dict] = []
    for clave, items in grupos.items():
        if len(items) == 1:
            elegidas.append(items[0])
            continue
        valores = {str(i.valor) for i in items}
        if len(valores) > 1:
            conflictos.append({
                "participante": clave[0],
                "visita_origen": clave[1],
                "variable": clave[2],
                "toma": clave[3],
                "valores": [
                    {
                        "id": i.id,
                        "protocolo": i.protocolo,
                        "valor": i.valor,
                        "origen_id": i.origen_id,
                        "importado_en": i.importado_en.isoformat() if i.importado_en else None,
                    }
                    for i in items
                ],
            })
            # Conservar todos los conflictivos en la salida lógica (no silenciar).
            elegidas.extend(items)
            continue
        # Valores iguales: preferir etiqueta canónica, luego la más reciente.
        items_ord = sorted(
            items,
            key=lambda i: (
                0 if (canon and i.protocolo == canon) else 1,
                -(i.importado_en.timestamp() if i.importado_en else 0),
                i.id,
            ),
        )
        elegidas.append(items_ord[0])
    return elegidas, conflictos
