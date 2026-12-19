"""Inventario autorizado Alpha: consulta fechada + cobertura de extracción (≠ cumplimiento)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .historico import cobertura, encolar
from .models import InventarioAlphaConsulta
from .protocolo_identidad import resolver_protocolo

ESTADOS_VISITA = (
    "futura",
    "registrada",
    "capturada",
    "parcial",
    "sin_mediciones_aplicables",
    "desconocido",
)


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def clasificar_visita_inventario(visita: dict, *, hoy: date | None = None) -> str:
    """Clasifica con señales Alpha disponibles; sin inventar cumplimiento protocolar."""
    hoy = hoy or date.today()
    explicita = str(visita.get("estado_inventario") or visita.get("estado_alpha") or "").strip().casefold()
    mapa = {
        "future": "futura",
        "futura": "futura",
        "scheduled": "futura",
        "registered": "registrada",
        "registrada": "registrada",
        "completed": "registrada",
        "captured": "capturada",
        "capturada": "capturada",
        "partial": "parcial",
        "parcial": "parcial",
        "n/a": "sin_mediciones_aplicables",
        "na": "sin_mediciones_aplicables",
        "sin_mediciones_aplicables": "sin_mediciones_aplicables",
        "not_applicable": "sin_mediciones_aplicables",
    }
    if explicita in mapa:
        return mapa[explicita]

    captura_local = str(visita.get("captura_local") or "").strip().casefold()
    if captura_local in {"sin_forms", "sin_mediciones_aplicables", "no_aplica"}:
        return "sin_mediciones_aplicables"
    if captura_local == "parcial":
        return "parcial"
    if captura_local in {"con_valores", "completa", "capturada"}:
        return "capturada"
    if captura_local == "vacia":
        return "registrada"

    fecha_txt = visita.get("fecha")
    if fecha_txt:
        try:
            f = date.fromisoformat(str(fecha_txt)[:10])
            if f > hoy:
                return "futura"
            return "registrada"
        except ValueError:
            pass
    return "desconocido"


def registrar_inventario(
    session: Session,
    centro_id: int,
    payload: dict,
    *,
    usuario_id: int | None = None,
    ahora: datetime | None = None,
) -> dict:
    """Persiste consulta de inventario y encola visitas sin importar mediciones clínicas."""
    ahora = ahora or _ahora()
    protocolo_recibido = str(payload.get("protocolo") or "").strip()
    protocolo_alpha_id = str(payload.get("protocolo_alpha_id") or payload.get("protocolo_id") or "").strip() or None
    participante_filtro = str(payload.get("participante") or "").strip() or None
    if not protocolo_recibido and not protocolo_alpha_id:
        raise ValueError("faltan protocolo o protocolo_alpha_id")

    identidad = resolver_protocolo(session, centro_id, protocolo_recibido or protocolo_alpha_id or "")
    protocolo = identidad.codigo_canonico or protocolo_recibido

    paginacion = payload.get("paginacion") or {}
    page_size = int(paginacion.get("page_size") or payload.get("page_size") or 5)
    paginas = int(paginacion.get("paginas_leidas") or payload.get("paginas_leidas") or 0)
    filas_leidas = int(paginacion.get("filas_leidas") or payload.get("filas_leidas") or 0)
    total_alpha = paginacion.get("total_alpha")
    if total_alpha is not None:
        total_alpha = int(total_alpha)
    corte = str(paginacion.get("corte") or payload.get("corte") or "desconocido").strip()
    denominador = bool(paginacion.get("denominador_confiable"))
    if not denominador:
        # Confianza mínima: cierre por página corta y, si Alpha expuso total, coincidencia.
        if corte == "short_page" and (total_alpha is None or filas_leidas == total_alpha):
            denominador = True
        elif corte == "short_page" and total_alpha is not None and filas_leidas != total_alpha:
            denominador = False
            corte = "short_page_descuadre"

    visitas_raw = list(payload.get("visitas") or [])
    contadores = {k: 0 for k in ESTADOS_VISITA}
    por_persona: dict[str, list[dict]] = {}
    detalle_visitas = []
    for visita in visitas_raw:
        part = str(visita.get("numberInProtocol") or visita.get("participante") or participante_filtro or "").strip()
        if not part:
            continue
        estado = clasificar_visita_inventario(visita)
        contadores[estado] = contadores.get(estado, 0) + 1
        origen = str(visita.get("visita_id") or visita.get("crossVersionId") or "").strip()
        nombre = str(visita.get("visita") or origen).strip()
        fila = {
            "visita": nombre,
            "visita_id": origen,
            "fecha": visita.get("fecha"),
            "modificado": visita.get("modificado"),
            "estado_inventario": estado,
            "captura_local": visita.get("captura_local"),
            "origen_ids": visita.get("origen_ids") or [],
        }
        detalle_visitas.append({"participante": part, **fila})
        por_persona.setdefault(part, []).append(fila)

    for part, visitas in por_persona.items():
        encolar(session, centro_id, protocolo, part, visitas, ahora=ahora)

    consulta = InventarioAlphaConsulta(
        centro_id=centro_id,
        protocolo=protocolo,
        protocolo_alpha_id=protocolo_alpha_id,
        participante=participante_filtro,
        alcance="paciente" if participante_filtro else "protocolo",
        consultado_en=ahora,
        procedencia=str(payload.get("procedencia") or "extension_alpha"),
        paginas_leidas=paginas,
        page_size=page_size,
        corte=corte,
        total_alpha=total_alpha,
        filas_leidas=filas_leidas or len({d["participante"] for d in detalle_visitas}),
        denominador_confiable=denominador,
        participantes=len(por_persona),
        visitas=len(detalle_visitas),
        futuras=contadores.get("futura", 0),
        registradas=contadores.get("registrada", 0),
        capturadas=contadores.get("capturada", 0),
        parciales=contadores.get("parcial", 0),
        sin_mediciones_aplicables=contadores.get("sin_mediciones_aplicables", 0),
        desconocidas=contadores.get("desconocido", 0),
        detalle={
            "nota": "Cobertura de extracción/inventario, no cumplimiento del protocolo.",
            "paginacion": {
                "page_size": page_size,
                "paginas_leidas": paginas,
                "filas_leidas": filas_leidas,
                "total_alpha": total_alpha,
                "corte": corte,
                "denominador_confiable": denominador,
            },
            "visitas": detalle_visitas[:5000],
            "url_listado": payload.get("url_listado"),
        },
        usuario_id=usuario_id,
    )
    session.add(consulta)
    session.flush()
    if protocolo_alpha_id and str(protocolo_alpha_id).isdigit():
        from .catalogo_alpha import registrar as registrar_catalogo

        registrar_catalogo(
            session,
            centro_id,
            codigo=protocolo,
            alpha_id=str(protocolo_alpha_id),
            etiqueta=protocolo_recibido or protocolo,
            participantes=len(por_persona),
            visitas=len(detalle_visitas),
            ahora=ahora,
        )
    return serializar_consulta(consulta)


def serializar_consulta(c: InventarioAlphaConsulta) -> dict:
    return {
        "id": c.id,
        "centro_id": c.centro_id,
        "protocolo": c.protocolo,
        "protocolo_alpha_id": c.protocolo_alpha_id,
        "participante": c.participante,
        "alcance": c.alcance,
        "consultado_en": c.consultado_en.isoformat() if c.consultado_en else None,
        "procedencia": c.procedencia,
        "paginacion": {
            "paginas_leidas": c.paginas_leidas,
            "page_size": c.page_size,
            "filas_leidas": c.filas_leidas,
            "total_alpha": c.total_alpha,
            "corte": c.corte,
            "denominador_confiable": c.denominador_confiable,
        },
        "resumen": {
            "participantes": c.participantes,
            "visitas": c.visitas,
            "futuras": c.futuras,
            "registradas": c.registradas,
            "capturadas": c.capturadas,
            "parciales": c.parciales,
            "sin_mediciones_aplicables": c.sin_mediciones_aplicables,
            "desconocidas": c.desconocidas,
        },
        "nota": "Inventario ≠ cumplimiento protocolar. Denominador solo si paginación completa.",
    }


def ultimo_inventario(session: Session, centro_id: int, protocolo: str = "", participante: str = "") -> dict | None:
    consulta = select(InventarioAlphaConsulta).where(InventarioAlphaConsulta.centro_id == centro_id)
    if protocolo.strip():
        etiquetas = resolver_protocolo(session, centro_id, protocolo).aliases
        consulta = consulta.where(InventarioAlphaConsulta.protocolo.in_(list(etiquetas) or [protocolo.strip()]))
    if participante.strip():
        consulta = consulta.where(
            (InventarioAlphaConsulta.participante == participante.strip())
            | (InventarioAlphaConsulta.participante.is_(None))
        )
    consulta = consulta.order_by(InventarioAlphaConsulta.consultado_en.desc()).limit(1)
    fila = session.scalar(consulta)
    return serializar_consulta(fila) if fila else None


def cobertura_vs_inventario(
    session: Session,
    centro_id: int,
    protocolo: str = "",
    participante: str = "",
) -> dict:
    """Une inventario (denominador autorizado) con cobertura de captura local."""
    inv = ultimo_inventario(session, centro_id, protocolo, participante)
    cob = cobertura(session, centro_id, protocolo, participante)
    return {
        "inventario": inv,
        "captura": cob,
        "interpretacion": (
            "La cobertura mide extracción/captura frente al inventario autorizado; "
            "no mide cumplimiento del protocolo."
        ),
        "denominador_confiable": bool(inv and inv["paginacion"]["denominador_confiable"]),
    }
