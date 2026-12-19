"""Histórico clínico a partir de capturas del extractor de Alpha.

El extractor no entrega la visita sola: hay que tener el formulario abierto.
Esta importación no llama a Alpha y no guarda la evolución en texto libre.
Solo persiste claves: PA/FC con hora, peso/talla/cintura, inicio de FCI y EA si es Sí.
"""

from datetime import date, datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .fuente_datos import clasificar_fuente, filtro_fuentes_clinicas
from .models import ColaCaptura, MedicionHistorica, MedicionHistoricaRevision
from .protocolo_identidad import (
    ProtocoloResuelto,
    candidatos_origen_id,
    dedupe_mediciones_lectura,
    etiquetas_equivalentes,
    normalizar_toma,
    origen_id_canonico,
    resolver_protocolo,
)

ANTROPOMETRIA = {
    "peso": ("peso", "kg"),
    "talla": ("talla", "cm"),
    "altura": ("talla", "cm"),
    "imc": ("imc", "kg/m2"),
    "cintura": ("cintura", "cm"),
    "circunferencia de cintura": ("cintura", "cm"),
}


def _plano(texto: str) -> str:
    import unicodedata

    base = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in base if unicodedata.category(c) != "Mn").lower().strip()


def _numero(valor) -> str | None:
    texto = str(valor or "").replace(",", ".").strip()
    if not texto:
        return None
    try:
        float(texto)
    except ValueError:
        return None
    return texto


def _clave_vital(etiqueta: str) -> str | None:
    plano = _plano(etiqueta)
    if plano == "hora" or plano.startswith("hora "):
        return "hora"
    if "sistol" in plano:
        return "sistolica"
    if "diastol" in plano:
        return "diastolica"
    if plano == "fc" or plano.startswith("fc ") or "frecuencia" in plano:
        return "fc"
    return None


def _tomas_de_campos(campos: list) -> list[dict]:
    grupos: list[dict] = []
    actual: dict | None = None
    for campo in campos:
        clave = _clave_vital(str(campo.get("etiqueta") or ""))
        if clave is None or campo.get("guardado") is False:
            continue
        if actual is None or clave in actual or clave == "hora":
            if actual:
                grupos.append(actual)
            actual = {}
        actual[clave] = campo
    if actual:
        grupos.append(actual)
    tomas = []
    for grupo in grupos:
        if not any(grupo.get(nombre) for nombre in ("sistolica", "diastolica", "fc", "hora")):
            continue
        tomas.append({
            "numero": len(tomas) + 1,
            "hora": (grupo.get("hora") or {}).get("valor"),
            "sistolica": (grupo.get("sistolica") or {}).get("valor"),
            "diastolica": (grupo.get("diastolica") or {}).get("valor"),
            "fc": (grupo.get("fc") or {}).get("valor"),
            "ids": [str((grupo.get(nombre) or {}).get("id") or "") for nombre in ("hora", "sistolica", "diastolica", "fc")],
            "guardado": True,
        })
    return tomas


def _antropometria(etiqueta: str) -> tuple[str, str] | None:
    plano = _plano(etiqueta)
    if plano.startswith("peso"):
        return ("peso", "kg")
    if plano.startswith("talla") or plano.startswith("altura"):
        return ("talla", "cm")
    if plano.startswith("imc"):
        return ("imc", "kg/m2")
    if "cintura" in plano:
        return ("cintura", "cm")
    return None


def _hora(valor) -> str | None:
    texto = str(valor or "")
    if "T" in texto:
        texto = texto.split("T", 1)[1]
    coincidencia = texto.strip()
    if len(coincidencia) >= 5 and coincidencia[2] == ":":
        return coincidencia[:5]
    return None


def _consentimiento(formulario: dict) -> list[dict]:
    """Solo horario de inicio de FCI. El fin y el reconsentimiento en evolución no entran."""
    nombre = str(formulario.get("nombre") or "")
    if "consentimiento" not in _plano(nombre) and "fci" not in _plano(nombre):
        return []
    for campo in formulario.get("campos") or []:
        if campo.get("guardado") is False or not campo.get("id"):
            continue
        etiqueta = _plano(str(campo.get("etiqueta") or ""))
        if "horario de inicio" not in etiqueta:
            continue
        hora = _hora(campo.get("valor"))
        if hora is None:
            continue
        return [{
            "variable": "consentimiento_inicio",
            "toma": None,
            "valor": hora,
            "valor_original": str(campo.get("valor") if campo.get("valor") is not None else hora)[:80],
            "unidad": None,
            "unidad_original": None,
            "unidad_canonica": None,
            "disponibilidad": "si",
            "posicion": None,
            "hora": hora,
            "seccion": nombre,
            "referencia_alpha": str(campo["id"]),
            "formulario_alpha_id": str(formulario.get("id") or "")[:80] or None,
        }]
    return []


def _enriquecer_medicion(item: dict) -> dict:
    """Completa campos de calidad si la pieza viene de heurística antigua."""
    unidad = item.get("unidad_canonica") or item.get("unidad") or _UNIDADES.get(item["variable"])
    item.setdefault("valor_original", str(item.get("valor") or "")[:80])
    item.setdefault("unidad_original", item.get("unidad") or unidad)
    item.setdefault("unidad_canonica", unidad)
    item.setdefault("unidad", unidad)
    item.setdefault("disponibilidad", "si")
    item.setdefault("posicion", None)
    item.setdefault("formulario_alpha_id", None)
    return item


def _afirmativo(valor) -> bool | None:
    texto = _plano(str(valor if valor is not None else ""))
    if texto in {"si", "true", "yes", "1"}:
        return True
    if texto in {"no", "false", "0"}:
        return False
    return None


def _eventos_adversos(formulario: dict) -> list[dict]:
    """Persiste EA=Sí, EA=No o ND si el campo existe. Sin campo ≠ ausencia de EA."""
    nombre = str(formulario.get("nombre") or "")
    if "eventos adversos" not in _plano(nombre) and "evento adverso" not in _plano(nombre):
        return []
    for campo in formulario.get("campos") or []:
        if campo.get("guardado") is False or not campo.get("id"):
            continue
        etiqueta = _plano(str(campo.get("etiqueta") or ""))
        if not any(pista in etiqueta for pista in ("activo", "hubo", "present", "refiere", "nuevo", "tuvo", "evento")):
            continue
        valor, disponibilidad = _valor_y_disponibilidad("eventos_adversos", campo.get("valor"))
        if valor is None or disponibilidad is None:
            continue
        return [{
            "variable": "eventos_adversos",
            "toma": None,
            "valor": valor,
            "valor_original": str(campo.get("valor") if campo.get("valor") is not None else valor)[:80],
            "unidad": None,
            "unidad_original": None,
            "unidad_canonica": None,
            "disponibilidad": disponibilidad,
            "posicion": None,
            "hora": None,
            "seccion": nombre,
            "referencia_alpha": str(campo["id"])[:80],
            "formulario_alpha_id": str(formulario.get("id") or formulario.get("formulario_id") or "")[:80] or None,
        }]
    return []


_UNIDADES = {
    "peso": "kg",
    "talla": "cm",
    "cintura": "cm",
    "pa_sistolica": "mmHg",
    "pa_diastolica": "mmHg",
    "fc": "lpm",
}


def _indice_mapa(mapa_campos: list[dict]) -> dict[str, dict]:
    """Primera aparición por campo_id.

    El mapa Alpha puede listar el mismo UUID en varias plantillas de visita;
    quedarse con la última inflaba `toma` (1→4→7→10) y duplicaba al reimportar.
    """
    indice: dict[str, dict] = {}
    for item in mapa_campos or []:
        cid = str(item.get("campo_id") or "").strip()
        if cid and cid not in indice:
            indice[cid] = item
    return indice


def _valor_y_disponibilidad(variable: str, crudo) -> tuple[str | None, str | None]:
    """Devuelve (valor_canonico, disponibilidad). None/None = no emitir fila."""
    if variable == "eventos_adversos":
        estado = _afirmativo(crudo)
        if estado is True:
            return "Si", "si"
        if estado is False:
            return "No", "no"
        texto = str(crudo if crudo is not None else "").strip()
        if not texto:
            return "ND", "nd"
        return None, None
    if variable in {"consentimiento_inicio", "hora"}:
        hora = _hora(crudo)
        return (hora, "si") if hora else (None, None)
    numero = _numero(crudo)
    if numero is None:
        if str(crudo if crudo is not None else "").strip() == "":
            return None, None
        return None, None
    return numero, "si"


def _valor_para_variable(variable: str, crudo) -> str | None:
    valor, _disp = _valor_y_disponibilidad(variable, crudo)
    return valor


def mediciones_por_mapa(captura: dict, mapa_campos: list[dict]) -> list[dict]:
    """Prioriza campo_id del mapa de studyflow_alpha."""
    indice = _indice_mapa(mapa_campos)
    if not indice:
        return []
    salida: list[dict] = []
    vistos: set[str] = set()

    def emitir(meta: dict, valor_crudo, seccion: str, referencia: str, *, unidad_origen=None, posicion=None, formulario_id=None) -> None:
        if referencia in vistos:
            return
        variable = meta["variable"]
        valor, disponibilidad = _valor_y_disponibilidad(variable, valor_crudo)
        if valor is None or disponibilidad is None:
            return
        if variable == "hora":
            # La hora de signos se adjunta a PA/FC; no se persiste sola.
            return
        vistos.add(referencia)
        unidad_canonica = _UNIDADES.get(variable)
        salida.append({
            "variable": variable,
            "toma": meta.get("toma"),
            "valor": valor,
            "valor_original": str(valor_crudo if valor_crudo is not None else valor)[:80],
            "unidad": unidad_canonica,
            "unidad_original": (str(unidad_origen).strip()[:24] if unidad_origen else None) or unidad_canonica,
            "unidad_canonica": unidad_canonica,
            "disponibilidad": disponibilidad,
            "posicion": (str(posicion).strip()[:40] if posicion else None),
            "hora": valor if variable == "consentimiento_inicio" else None,
            "seccion": seccion or str(meta.get("formulario") or ""),
            "referencia_alpha": referencia[:80],
            "formulario_alpha_id": (str(formulario_id)[:80] if formulario_id else None) or (
                str(meta.get("formulario_id"))[:80] if meta.get("formulario_id") is not None else None
            ),
            "formulario_mapa": str(meta.get("formulario") or ""),
            "toma_mapa": meta.get("toma"),
        })

    for formulario in captura.get("formularios") or []:
        nombre = str(formulario.get("nombre") or "")
        form_id = formulario.get("id") or formulario.get("formulario_id")
        for campo in formulario.get("campos") or []:
            if campo.get("guardado") is False or not campo.get("id"):
                continue
            cid = str(campo["id"])
            meta = indice.get(cid)
            if meta is None:
                continue
            emitir(
                meta,
                campo.get("valor"),
                nombre,
                cid,
                unidad_origen=campo.get("unidad"),
                posicion=campo.get("posicion"),
                formulario_id=form_id,
            )
        for toma in formulario.get("tomas") or []:
            if toma.get("guardado") is False:
                continue
            ids = [str(x) for x in (toma.get("ids") or [])]
            numero_toma = int(toma.get("numero") or 0) or None
            crudos = {
                "hora": toma.get("hora"),
                "pa_sistolica": toma.get("sistolica"),
                "pa_diastolica": toma.get("diastolica"),
                "fc": toma.get("fc"),
            }
            hora_toma = _hora(toma.get("hora"))
            for cid in ids:
                meta = indice.get(cid)
                if meta is None:
                    continue
                variable = meta["variable"]
                # La captura trae el índice real de toma; el mapa global puede inflarlo.
                meta_toma = dict(meta)
                if numero_toma and variable in {"pa_sistolica", "pa_diastolica", "fc", "hora"}:
                    meta_toma["toma"] = numero_toma
                emitir(
                    meta_toma,
                    crudos.get(variable, toma.get(variable)),
                    nombre,
                    cid,
                    posicion=toma.get("posicion"),
                    formulario_id=form_id,
                )
                if variable in {"pa_sistolica", "pa_diastolica", "fc"} and hora_toma:
                    for item in salida:
                        if item["referencia_alpha"] == cid and not item.get("hora"):
                            item["hora"] = hora_toma

    # Adjuntar hora de la misma toma/formulario del mapa a PA/FC.
    horas: dict[tuple, str] = {}
    for meta in mapa_campos:
        if meta.get("variable") != "hora" or not meta.get("campo_id"):
            continue
        for formulario in captura.get("formularios") or []:
            for campo in formulario.get("campos") or []:
                if str(campo.get("id") or "") != str(meta["campo_id"]):
                    continue
                hora = _hora(campo.get("valor"))
                if hora:
                    horas[(str(meta.get("formulario") or ""), meta.get("toma"))] = hora
            for toma in formulario.get("tomas") or []:
                ids = [str(x) for x in (toma.get("ids") or [])]
                if str(meta["campo_id"]) in ids:
                    hora = _hora(toma.get("hora"))
                    if hora:
                        horas[(str(meta.get("formulario") or ""), meta.get("toma"))] = hora
                # También indexar por el número de toma de la captura.
                numero = int(toma.get("numero") or 0) or None
                if numero:
                    hora = _hora(toma.get("hora"))
                    if hora:
                        horas[(str(formulario.get("nombre") or ""), numero)] = hora
    for item in salida:
        if item["variable"] in {"pa_sistolica", "pa_diastolica", "fc"}:
            item["hora"] = (
                item.get("hora")
                or horas.get((item.get("formulario_mapa") or "", item.get("toma_mapa")))
                or horas.get((item.get("seccion") or "", item.get("toma")))
            )
        item.pop("formulario_mapa", None)
        item.pop("toma_mapa", None)
    return salida


def _mediciones_heuristicas(captura: dict) -> list[dict]:
    """Fallback por etiqueta cuando no hay mapa o no cubre el campo."""
    salida = []
    consentimientos: list[dict] = []
    for formulario in captura.get("formularios") or []:
        consentimientos.extend(_consentimiento(formulario))
        salida.extend(_eventos_adversos(formulario))
        nombre = _plano(str(formulario.get("nombre") or ""))
        if "antropometr" in nombre:
            cinturas = 0
            for campo in formulario.get("campos") or []:
                par = _antropometria(str(campo.get("etiqueta") or ""))
                valor = _numero(campo.get("valor"))
                if par is None or valor is None or not campo.get("id") or campo.get("guardado") is False:
                    continue
                variable, unidad = par
                toma = None
                if variable == "cintura":
                    cinturas += 1
                    toma = cinturas
                salida.append(_enriquecer_medicion({
                    "variable": variable,
                    "toma": toma,
                    "valor": valor,
                    "valor_original": str(campo.get("valor") if campo.get("valor") is not None else valor)[:80],
                    "unidad": campo.get("unidad") or unidad,
                    "unidad_original": campo.get("unidad") or unidad,
                    "unidad_canonica": unidad,
                    "disponibilidad": "si",
                    "posicion": (str(campo.get("posicion")).strip()[:40] if campo.get("posicion") else None),
                    "hora": None,
                    "seccion": str(formulario.get("nombre") or ""),
                    "referencia_alpha": str(campo["id"]),
                    "formulario_alpha_id": str(formulario.get("id") or "")[:80] or None,
                }))
        if "signos vitales" in nombre:
            tomas = list(formulario.get("tomas") or []) or _tomas_de_campos(formulario.get("campos") or [])
            for toma in tomas:
                numero = int(toma.get("numero") or 0)
                ids = list(toma.get("ids") or [])
                hora = str(toma.get("hora") or "") or None
                if hora and "T" in hora:
                    hora = hora.split("T", 1)[1][:5]
                posicion = (str(toma.get("posicion")).strip()[:40] if toma.get("posicion") else None)
                piezas = (
                    ("pa_sistolica", toma.get("sistolica"), "mmHg", 1),
                    ("pa_diastolica", toma.get("diastolica"), "mmHg", 2),
                    ("fc", toma.get("fc"), "lpm", 3),
                )
                for variable, crudo, unidad, indice in piezas:
                    valor = _numero(crudo)
                    if valor is None or numero < 1:
                        continue
                    referencia = str(ids[indice]) if len(ids) > indice else f"toma-{numero}-{variable}"
                    if toma.get("guardado") is False:
                        continue
                    salida.append(_enriquecer_medicion({
                        "variable": variable,
                        "toma": numero,
                        "valor": valor,
                        "valor_original": str(crudo if crudo is not None else valor)[:80],
                        "unidad": unidad,
                        "unidad_original": unidad,
                        "unidad_canonica": unidad,
                        "disponibilidad": "si",
                        "posicion": posicion,
                        "hora": hora,
                        "seccion": str(formulario.get("nombre") or ""),
                        "referencia_alpha": referencia,
                        "formulario_alpha_id": str(formulario.get("id") or "")[:80] or None,
                    }))
    for indice, item in enumerate(consentimientos, start=1):
        item["toma"] = indice
        salida.append(_enriquecer_medicion(item))
    return [_enriquecer_medicion(item) for item in salida]


def mediciones_de_captura(captura: dict, mapa_campos: list[dict] | None = None) -> list[dict]:
    """Traduce la captura. Si hay mapa Alpha, prioriza campo_id; completa con heurística."""
    if not mapa_campos:
        return _mediciones_heuristicas(captura)
    por_mapa = mediciones_por_mapa(captura, mapa_campos)
    refs = {item["referencia_alpha"] for item in por_mapa}
    unicas = {
        item["variable"]
        for item in por_mapa
        if item["variable"] in {"peso", "talla", "eventos_adversos"}
    }
    salida = list(por_mapa)
    for item in _mediciones_heuristicas(captura):
        if item["referencia_alpha"] in refs:
            continue
        if item["variable"] in unicas:
            continue
        salida.append(item)
        refs.add(item["referencia_alpha"])
    return [_enriquecer_medicion(item) for item in salida]


def cargar_mapa_campos(protocolo: str) -> list[dict] | None:
    """Lee studyflow_alpha. Si no hay base o protocolo, None (se usa heurística)."""
    try:
        from app.alpha_raw.database import SessionLocal as AlphaSession
        from app.alpha_raw.mapa_claves import resolver_mapa
    except Exception:
        return None
    try:
        session = AlphaSession()
    except Exception:
        return None
    try:
        mapa = resolver_mapa(session, protocolo)
        if not mapa:
            return None
        return list(mapa.get("campos") or [])
    except Exception:
        return None
    finally:
        session.close()


def _momento(valor: str | datetime | None, respaldo: datetime) -> datetime:
    if isinstance(valor, datetime):
        momento = valor
    elif valor:
        momento = datetime.fromisoformat(str(valor))
    else:
        momento = respaldo
    if momento.tzinfo is not None:
        momento = momento.astimezone(timezone.utc).replace(tzinfo=None)
    return momento


def _rol_visita(paquete: dict, basal: bool) -> str:
    """Solo con evidencia explícita. No inventa screening/basal por nombre de visita."""
    rol = str(paquete.get("rol_visita") or "").strip().lower()
    if rol in {"screening", "basal", "seguimiento", "telefonica"}:
        return rol
    if basal or paquete.get("basal") is True:
        return "basal"
    return "desconocido"


def _firma_contenido(fila: MedicionHistorica | dict) -> tuple:
    """Valor clínico comparable sin índice de toma (para match por referencia Alpha)."""
    if isinstance(fila, dict):
        return (
            str(fila.get("valor") or ""),
            str(fila.get("unidad_canonica") or fila.get("unidad") or ""),
            str(fila.get("hora") or ""),
            str(fila.get("posicion") or ""),
            str(fila.get("disponibilidad") or "si"),
        )
    return (
        str(fila.valor or ""),
        str(fila.unidad_canonica or fila.unidad or ""),
        str(fila.hora or ""),
        str(fila.posicion or ""),
        str(fila.disponibilidad or "si"),
    )


def _firma_medicion(fila: MedicionHistorica | dict) -> tuple:
    if isinstance(fila, dict):
        return _firma_contenido(fila) + (normalizar_toma(fila.get("toma")),)
    return _firma_contenido(fila) + (normalizar_toma(fila.toma),)


def _filtro_toma_equivalente(toma):
    """None y 0 coinciden en búsqueda; el resto exige igualdad exacta."""
    if normalizar_toma(toma) == 0:
        return or_(MedicionHistorica.toma.is_(None), MedicionHistorica.toma == 0)
    return MedicionHistorica.toma == int(toma)


def _snapshot_revision(fila: MedicionHistorica, ahora: datetime, actor_id: int | None) -> MedicionHistoricaRevision:
    return MedicionHistoricaRevision(
        centro_id=fila.centro_id,
        medicion_id=fila.id,
        origen_id=fila.origen_id,
        protocolo=fila.protocolo,
        participante=fila.participante,
        visita=fila.visita,
        visita_origen=fila.visita_origen,
        variable=fila.variable,
        toma=fila.toma,
        valor=fila.valor,
        valor_original=fila.valor_original,
        unidad=fila.unidad,
        unidad_original=fila.unidad_original,
        unidad_canonica=fila.unidad_canonica,
        hora=fila.hora,
        posicion=fila.posicion,
        disponibilidad=fila.disponibilidad or "si",
        referencia_alpha=fila.referencia_alpha,
        formulario_alpha_id=fila.formulario_alpha_id,
        seccion=fila.seccion,
        fecha_clinica=fila.fecha_clinica or fila.fecha,
        registrado_en_alpha=fila.registrado_en_alpha,
        observado_en=fila.observado_en,
        importado_en=fila.importado_en,
        capturado_por=fila.capturado_por,
        reemplazado_en=ahora,
        reemplazado_por=actor_id,
    )


def _buscar_fila_por_origenes(session: Session, centro_id: int, origenes: list[str]) -> MedicionHistorica | None:
    if not origenes:
        return None
    filas = list(
        session.scalars(
            select(MedicionHistorica).where(
                MedicionHistorica.centro_id == centro_id,
                MedicionHistorica.origen_id.in_(origenes),
            )
        )
    )
    if not filas:
        return None
    orden = {oid: idx for idx, oid in enumerate(origenes)}
    filas.sort(key=lambda f: (orden.get(f.origen_id, 10_000), f.id))
    return filas[0]


def _etiquetas_identidad(identidad: ProtocoloResuelto) -> set[str]:
    return {
        e
        for e in {
            identidad.codigo_canonico,
            identidad.etiqueta_recibida,
            *(identidad.aliases or ()),
        }
        if e
    }


def _preferir_fila_canonica(filas: list[MedicionHistorica], identidad: ProtocoloResuelto) -> MedicionHistorica | None:
    if not filas:
        return None
    filas = sorted(
        filas,
        key=lambda f: (
            0 if f.protocolo == identidad.codigo_canonico else 1,
            -(f.importado_en.timestamp() if f.importado_en else 0),
            f.id,
        ),
    )
    return filas[0]


def _buscar_fila_semantica(
    session: Session,
    centro_id: int,
    identidad: ProtocoloResuelto,
    participante: str,
    visita_origen: str,
    variable: str,
    toma,
) -> MedicionHistorica | None:
    """Fallback cuando origen_id no matchea: misma medición lógica bajo alias del protocolo."""
    etiquetas = _etiquetas_identidad(identidad)
    if not etiquetas:
        return None
    filas = list(
        session.scalars(
            select(MedicionHistorica).where(
                MedicionHistorica.centro_id == centro_id,
                MedicionHistorica.participante == participante,
                MedicionHistorica.visita_origen == str(visita_origen),
                MedicionHistorica.variable == variable,
                MedicionHistorica.protocolo.in_(sorted(etiquetas)),
                _filtro_toma_equivalente(toma),
            )
        )
    )
    return _preferir_fila_canonica(filas, identidad)


def _buscar_fila_por_referencia(
    session: Session,
    centro_id: int,
    identidad: ProtocoloResuelto,
    participante: str,
    visita_origen: str,
    referencia_alpha: str | None,
) -> MedicionHistorica | None:
    """Último recurso: mismo campo Alpha en la misma visita, aunque `toma` del mapa discrepe."""
    ref = str(referencia_alpha or "").strip()
    if not ref or ref.startswith("toma-"):
        return None
    etiquetas = _etiquetas_identidad(identidad)
    if not etiquetas:
        return None
    filas = list(
        session.scalars(
            select(MedicionHistorica).where(
                MedicionHistorica.centro_id == centro_id,
                MedicionHistorica.participante == participante,
                MedicionHistorica.visita_origen == str(visita_origen),
                MedicionHistorica.referencia_alpha == ref,
                MedicionHistorica.protocolo.in_(sorted(etiquetas)),
            )
        )
    )
    return _preferir_fila_canonica(filas, identidad)


def importar_capturas(session: Session, centro_id: int, paquetes: list[dict], ahora: datetime | None = None, usuario_id: int | None = None) -> dict:
    ahora = ahora or datetime.now(timezone.utc)
    creados = 0
    actualizados = 0
    omitidos = 0
    revisiones = 0
    sin_cambio = 0
    conflictos = 0
    mapas_por_protocolo: dict[str, list[dict]] = {}
    catalogo_lote: dict[str, dict] = {}
    for paquete in paquetes:
        protocolo_alpha = str(paquete.get("protocolo_alpha_id") or "").strip()
        protocolo_recibido = str(paquete.get("protocolo") or "").strip()
        etiqueta_alpha = str(paquete.get("protocolo_etiqueta_alpha") or "").strip()
        # Resolver por Alpha ID canónico; no usar nombres de patrocinador como código.
        clave_resolver = protocolo_alpha or protocolo_recibido
        participante = str(paquete.get("participante") or "").strip()
        visita = str(paquete.get("visita") or "").strip()
        visita_origen = str(paquete.get("visita_id") or paquete.get("crossVersionId") or visita).strip()
        if not clave_resolver or not participante or not visita or not visita_origen:
            raise ValueError("cada captura necesita protocolo, participante, visita y visita_id")
        identidad = resolver_protocolo(session, centro_id, clave_resolver)
        protocolo = identidad.codigo_canonico
        # Etiqueta original (Amgen Inc., etc.) como metadata; si el "protocolo" era sponsor, conservarlo.
        if not etiqueta_alpha and protocolo_recibido and protocolo_recibido != protocolo and not protocolo_recibido.isdigit():
            etiqueta_alpha = protocolo_recibido
        if not etiqueta_alpha:
            etiqueta_alpha = identidad.etiqueta_recibida if identidad.etiqueta_recibida != protocolo else ""
        if protocolo_alpha.isdigit():
            codigo_cat = protocolo_recibido if protocolo_recibido and not protocolo_recibido.isdigit() else protocolo
            catalogo_lote[protocolo_alpha] = {
                "codigo": codigo_cat,
                "etiqueta": etiqueta_alpha or codigo_cat,
            }
        fecha = date.fromisoformat(paquete["fecha"]) if paquete.get("fecha") else None
        basal = paquete.get("basal") is True
        rol = _rol_visita(paquete, basal)
        observado = _momento(paquete.get("observado_en"), ahora)
        registrado_alpha = None
        if paquete.get("registrado_en_alpha") or paquete.get("modificado_en_alpha"):
            registrado_alpha = _momento(paquete.get("registrado_en_alpha") or paquete.get("modificado_en_alpha"), ahora)
        captura = paquete.get("captura") or paquete
        actor = paquete.get("capturado_por") or usuario_id
        # Capturas vía API/extractor se asumen alpha salvo señal explícita o semilla.
        fuente = clasificar_fuente(
            fuente_explicita=paquete.get("fuente"),
            participante=participante,
            protocolo=protocolo_recibido or clave_resolver,
            visita_origen=visita_origen,
            origen_captura=paquete.get("origen_captura") or "alpha",
        )
        clave_mapa = protocolo
        if clave_mapa not in mapas_por_protocolo:
            mapas_por_protocolo[clave_mapa] = (
                cargar_mapa_campos(protocolo)
                or cargar_mapa_campos(protocolo_recibido)
                or cargar_mapa_campos(protocolo_alpha)
                or []
            )
        for medicion in mediciones_de_captura(captura, mapas_por_protocolo[clave_mapa]):
            origen_canon = origen_id_canonico(
                protocolo, participante, visita_origen, medicion["variable"], medicion["toma"]
            )
            candidatos = candidatos_origen_id(
                identidad, participante, visita_origen, medicion["variable"], medicion["toma"]
            )
            if origen_canon not in candidatos:
                candidatos.insert(0, origen_canon)
            fila = _buscar_fila_por_origenes(session, centro_id, candidatos)
            via_referencia = False
            if fila is None:
                # Misma medición lógica bajo alias, aunque origen_id no coincida.
                fila = _buscar_fila_semantica(
                    session,
                    centro_id,
                    identidad,
                    participante,
                    visita_origen,
                    medicion["variable"],
                    medicion["toma"],
                )
            if fila is None:
                # Mapa inflado / toma distinta: mismo campo Alpha en la visita.
                fila = _buscar_fila_por_referencia(
                    session,
                    centro_id,
                    identidad,
                    participante,
                    visita_origen,
                    medicion.get("referencia_alpha"),
                )
                via_referencia = fila is not None
            if fila is not None and fila.observado_en is not None and _momento(observado, observado) < _momento(fila.observado_en, fila.observado_en):
                omitidos += 1
                continue
            misma_firma = _firma_medicion(fila) == _firma_medicion(medicion) if fila is not None else False
            mismo_contenido = (
                via_referencia and fila is not None and _firma_contenido(fila) == _firma_contenido(medicion)
            )
            if fila is not None and (misma_firma or mismo_contenido):
                fila.importado_en = ahora
                fila.observado_en = observado
                fila.capturado_por = actor
                if etiqueta_alpha:
                    fila.protocolo_etiqueta_alpha = etiqueta_alpha
                fila.fuente = fuente
                if fila.protocolo_id is None and identidad.protocolo_id is not None:
                    fila.protocolo_id = identidad.protocolo_id
                if fila.fecha_clinica is None and fecha is not None:
                    fila.fecha_clinica = fecha
                if not fila.unidad_canonica and (medicion.get("unidad_canonica") or medicion.get("unidad")):
                    fila.unidad_canonica = medicion.get("unidad_canonica") or medicion.get("unidad")
                if fila.valor_original is None:
                    fila.valor_original = medicion.get("valor_original") or fila.valor
                if registrado_alpha is not None:
                    fila.registrado_en_alpha = registrado_alpha
                # No reescribir toma/origen_id si solo coincidió por referencia Alpha.
                sin_cambio += 1
                continue

            if fila is None:
                fila = MedicionHistorica(
                    centro_id=centro_id,
                    origen_id=origen_canon,
                    protocolo=protocolo,
                    protocolo_etiqueta_alpha=etiqueta_alpha or None,
                    protocolo_id=identidad.protocolo_id,
                    participante=participante,
                    visita=visita,
                    visita_origen=visita_origen,
                    variable=medicion["variable"],
                    valor=medicion["valor"],
                    referencia_alpha=medicion["referencia_alpha"],
                    disponibilidad=medicion.get("disponibilidad") or "si",
                    rol_visita=rol,
                    fuente=fuente,
                    importado_en=ahora,
                )
                session.add(fila)
                creados += 1
            else:
                # Si ya hay otra fila alias con valor distinto, no sobrescribir en silencio.
                toma_hermanas = fila.toma if via_referencia else medicion["toma"]
                q_hermanas = select(MedicionHistorica).where(
                    MedicionHistorica.centro_id == centro_id,
                    MedicionHistorica.participante == participante,
                    MedicionHistorica.visita_origen == visita_origen,
                    MedicionHistorica.variable == medicion["variable"],
                    _filtro_toma_equivalente(toma_hermanas),
                )
                hermanas = [f for f in session.scalars(q_hermanas) if f.id != fila.id]
                if any(str(h.valor) != str(medicion["valor"]) for h in hermanas):
                    conflictos += 1
                    omitidos += 1
                    continue
                session.add(_snapshot_revision(fila, ahora, actor))
                session.flush()
                revisiones += 1
                actualizados += 1

            fila.protocolo = protocolo
            if etiqueta_alpha:
                fila.protocolo_etiqueta_alpha = etiqueta_alpha
            fila.protocolo_id = identidad.protocolo_id
            fila.participante = participante
            fila.visita = visita
            fila.visita_origen = visita_origen
            fila.fecha = fecha
            fila.fecha_clinica = fecha
            fila.registrado_en_alpha = registrado_alpha
            fila.es_basal = basal
            fila.rol_visita = rol
            fila.variable = medicion["variable"]
            if not via_referencia:
                fila.toma = medicion["toma"]
            fila.valor = medicion["valor"]
            fila.valor_original = medicion.get("valor_original")
            fila.unidad = medicion.get("unidad_canonica") or medicion.get("unidad")
            fila.unidad_original = medicion.get("unidad_original")
            fila.unidad_canonica = medicion.get("unidad_canonica") or medicion.get("unidad")
            fila.hora = medicion.get("hora")
            fila.posicion = medicion.get("posicion")
            fila.disponibilidad = medicion.get("disponibilidad") or "si"
            fila.seccion = medicion.get("seccion")
            fila.referencia_alpha = medicion["referencia_alpha"]
            fila.formulario_alpha_id = medicion.get("formulario_alpha_id")
            fila.fuente = fuente
            fila.capturado_por = actor
            fila.observado_en = observado
            fila.importado_en = ahora
            # No reescribir origen_id de filas legacy (evita colisión con gemelas alias).
            if not via_referencia and fila.origen_id not in candidatos:
                fila.origen_id = origen_canon
    if catalogo_lote:
        from .catalogo_alpha import registrar as registrar_catalogo

        for alpha_id, item in catalogo_lote.items():
            registrar_catalogo(
                session,
                centro_id,
                codigo=item["codigo"],
                alpha_id=alpha_id,
                etiqueta=item["etiqueta"],
                ahora=ahora,
            )
    session.flush()
    return {
        "creados": creados,
        "actualizados": actualizados,
        "omitidos": omitidos,
        "revisiones": revisiones,
        "sin_cambio": sin_cambio,
        "conflictos": conflictos,
    }


def _orden(visita: str, fecha: date | None, origen: str) -> tuple:
    numero = 10**6
    texto = visita.upper().replace(" ", "")
    if texto.startswith("V") and texto[1:].isdigit():
        numero = int(texto[1:])
    return (fecha or date.min, numero, origen)


def cobertura(
    session: Session,
    centro_id: int,
    protocolo: str = "",
    participante: str = "",
    *,
    incluir_no_clinicos: bool = False,
) -> dict:
    """Cobertura de captura. Ausencia de fila ≠ EA=No."""
    proto = protocolo.strip()
    part = participante.strip()
    fuentes_ok = filtro_fuentes_clinicas(incluir_no_clinicos)
    identidad = resolver_protocolo(session, centro_id, proto) if proto else None
    etiquetas = list(identidad.aliases) if identidad else []
    canon = identidad.codigo_canonico if identidad else None
    consulta_m = select(MedicionHistorica).where(MedicionHistorica.centro_id == centro_id)
    consulta_c = select(ColaCaptura).where(ColaCaptura.centro_id == centro_id)
    if etiquetas:
        consulta_m = consulta_m.where(MedicionHistorica.protocolo.in_(etiquetas))
        consulta_c = consulta_c.where(ColaCaptura.protocolo.in_(etiquetas))
    if part:
        consulta_m = consulta_m.where(MedicionHistorica.participante == part)
        consulta_c = consulta_c.where(ColaCaptura.participante == part)
    if not incluir_no_clinicos:
        consulta_m = consulta_m.where(MedicionHistorica.fuente.in_(list(fuentes_ok)))
    mediciones_raw = list(session.scalars(consulta_m))
    mediciones, _conflictos = dedupe_mediciones_lectura(mediciones_raw, canon=canon)
    colas = [
        c for c in session.scalars(consulta_c)
        if incluir_no_clinicos
        or clasificar_fuente(participante=c.participante, protocolo=c.protocolo, visita_origen=c.visita_origen)
        in fuentes_ok
    ]

    por_clave: dict[tuple[str, str], dict] = {}
    for fila in colas:
        prot_c = resolver_protocolo(session, centro_id, fila.protocolo).codigo_canonico
        clave = (prot_c, fila.participante)
        bloque = por_clave.setdefault(clave, {"protocolo": prot_c, "participante": fila.participante, "visitas": {}})
        bloque["visitas"][fila.visita_origen] = {
            "visita": fila.visita,
            "visita_id": fila.visita_origen,
            "fecha": fila.fecha.isoformat() if fila.fecha else None,
            "estado_cola": fila.estado,
            "captura": "sin_mediciones",
            "variables": 0,
            "con_ea_si": False,
            "con_ea_no": False,
            "con_ea_nd": False,
        }
    grupos: dict[tuple[str, str, str], list[MedicionHistorica]] = {}
    for fila in mediciones:
        prot_c = resolver_protocolo(session, centro_id, fila.protocolo).codigo_canonico
        grupos.setdefault((prot_c, fila.participante, fila.visita_origen), []).append(fila)
    for (prot, participante_codigo, origen), filas in grupos.items():
        clave = (prot, participante_codigo)
        bloque = por_clave.setdefault(clave, {"protocolo": prot, "participante": participante_codigo, "visitas": {}})
        muestra = filas[0]
        estado = _estado_captura(filas, None)
        ea = [f for f in filas if f.variable == "eventos_adversos"]
        visita = bloque["visitas"].get(origen) or {
            "visita": muestra.visita,
            "visita_id": origen,
            "fecha": (muestra.fecha_clinica or muestra.fecha).isoformat() if (muestra.fecha_clinica or muestra.fecha) else None,
            "estado_cola": None,
        }
        visita.update({
            "captura": estado,
            "variables": len({(f.variable, f.toma) for f in filas}),
            "con_ea_si": any((f.disponibilidad or "") == "si" and str(f.valor).lower() in {"si", "sí"} for f in ea),
            "con_ea_no": any((f.disponibilidad or "") == "no" for f in ea),
            "con_ea_nd": any((f.disponibilidad or "") == "nd" for f in ea),
            "ultima_importacion": max((f.importado_en for f in filas if f.importado_en), default=None),
        })
        if visita["ultima_importacion"] is not None:
            visita["ultima_importacion"] = visita["ultima_importacion"].isoformat()
        bloque["visitas"][origen] = visita

    pacientes = []
    for bloque in sorted(por_clave.values(), key=lambda item: (item["protocolo"], item["participante"])):
        visitas = list(bloque["visitas"].values())
        pacientes.append({
            "protocolo": bloque["protocolo"],
            "participante": bloque["participante"],
            "visitas_total": len(visitas),
            "completas": sum(1 for v in visitas if v.get("captura") == "completa"),
            "parciales": sum(1 for v in visitas if v.get("captura") == "parcial"),
            "sin_mediciones": sum(1 for v in visitas if v.get("captura") == "sin_mediciones"),
            "visitas": sorted(visitas, key=lambda v: v.get("visita_id") or ""),
        })
    return {
        "centro_id": centro_id,
        "protocolo": (canon or proto) or None,
        "participante": part or None,
        "pacientes": pacientes,
        "resumen": {
            "pacientes": len(pacientes),
            "visitas": sum(p["visitas_total"] for p in pacientes),
            "completas": sum(p["completas"] for p in pacientes),
            "parciales": sum(p["parciales"] for p in pacientes),
            "sin_mediciones": sum(p["sin_mediciones"] for p in pacientes),
        },
    }


def opciones(session: Session, centro_id: int, protocolo: str = "", *, incluir_no_clinicos: bool = False) -> dict:
    pares: set[tuple[str, str]] = set()
    fuentes_ok = filtro_fuentes_clinicas(incluir_no_clinicos)
    consulta_m = select(MedicionHistorica.protocolo, MedicionHistorica.participante, MedicionHistorica.fuente).where(
        MedicionHistorica.centro_id == centro_id
    )
    for prot, part, fuente in session.execute(consulta_m):
        if not prot or not part:
            continue
        if not incluir_no_clinicos and (fuente or "desconocido") not in fuentes_ok:
            continue
        canon = resolver_protocolo(session, centro_id, str(prot)).codigo_canonico
        pares.add((canon, str(part)))
    for prot, part in session.execute(
        select(ColaCaptura.protocolo, ColaCaptura.participante).where(ColaCaptura.centro_id == centro_id)
    ):
        if not prot or not part:
            continue
        if not incluir_no_clinicos and clasificar_fuente(participante=str(part), protocolo=str(prot)) not in fuentes_ok:
            continue
        canon = resolver_protocolo(session, centro_id, str(prot)).codigo_canonico
        pares.add((canon, str(part)))
    filtro = protocolo.strip()
    if filtro:
        etiquetas = set(etiquetas_equivalentes(session, centro_id, filtro))
        etiquetas.add(resolver_protocolo(session, centro_id, filtro).codigo_canonico)
    else:
        etiquetas = set()
    participantes = [
        {"participante": part, "protocolo": prot}
        for prot, part in sorted(pares)
        if not filtro or prot in etiquetas or prot == filtro
    ]
    return {"protocolos": sorted({prot for prot, _ in pares}), "participantes": participantes}


def consultar(session: Session, centro_id: int, participante: str, protocolo: str) -> dict:
    identidad = resolver_protocolo(session, centro_id, protocolo)
    etiquetas = list(identidad.aliases) or [identidad.codigo_canonico]
    filas_raw = list(session.scalars(
        select(MedicionHistorica).where(
            MedicionHistorica.centro_id == centro_id,
            MedicionHistorica.participante == participante,
            MedicionHistorica.protocolo.in_(etiquetas),
        )
    ))
    filas, conflictos = dedupe_mediciones_lectura(filas_raw, canon=identidad.codigo_canonico)
    grupos: dict[str, list[MedicionHistorica]] = {}
    for fila in filas:
        grupos.setdefault(fila.visita_origen, []).append(fila)
    ordenadas = sorted(grupos, key=lambda origen: _orden(grupos[origen][0].visita, grupos[origen][0].fecha, origen))
    basales: dict[tuple, str] = {}
    for origen in ordenadas:
        for fila in grupos[origen]:
            if fila.es_basal:
                basales[(fila.variable, fila.toma)] = fila.valor
    anteriores: dict[tuple, str] = {}
    visitas = []
    for origen in ordenadas:
        muestra = grupos[origen][0]
        mediciones = []
        for fila in sorted(grupos[origen], key=lambda item: (item.variable, item.toma or 0)):
            clave = (fila.variable, fila.toma)
            mediciones.append({
                "variable": fila.variable,
                "toma": fila.toma,
                "valor": fila.valor,
                "valor_original": fila.valor_original,
                "unidad": fila.unidad_canonica or fila.unidad,
                "unidad_original": fila.unidad_original,
                "unidad_canonica": fila.unidad_canonica or fila.unidad,
                "disponibilidad": fila.disponibilidad or "si",
                "posicion": fila.posicion,
                "hora": fila.hora,
                "seccion": fila.seccion,
                "fecha_clinica": (fila.fecha_clinica or fila.fecha).isoformat() if (fila.fecha_clinica or fila.fecha) else None,
                "registrado_en_alpha": fila.registrado_en_alpha.isoformat() if fila.registrado_en_alpha else None,
                "importado_en": fila.importado_en.isoformat() if fila.importado_en else None,
                "rol_visita": fila.rol_visita or "desconocido",
                "anterior": anteriores.get(clave),
                "basal": basales.get(clave),
                "referencia_alpha": fila.referencia_alpha,
                "formulario_alpha_id": fila.formulario_alpha_id,
            })
            anteriores[clave] = fila.valor
        visitas.append({
            "visita": muestra.visita,
            "visita_id": muestra.visita_origen,
            "fecha": muestra.fecha.isoformat() if muestra.fecha else None,
            "fecha_clinica": (muestra.fecha_clinica or muestra.fecha).isoformat() if (muestra.fecha_clinica or muestra.fecha) else None,
            "basal": muestra.es_basal,
            "rol_visita": muestra.rol_visita or "desconocido",
            "captura": _estado_captura(grupos[origen], None),
            "mediciones": mediciones,
        })
    for fila in _filas_cola(session, centro_id, identidad.codigo_canonico, participante):
        if fila.visita_origen in grupos:
            if fila.estado == "parcial":
                for visita in visitas:
                    if visita["visita_id"] == fila.visita_origen:
                        visita["captura"] = "parcial"
            continue
        visitas.append({
            "visita": fila.visita,
            "visita_id": fila.visita_origen,
            "fecha": fila.fecha.isoformat() if fila.fecha else None,
            "basal": False,
            "captura": "sin_mediciones" if fila.estado != "parcial" else "parcial",
            "mediciones": [],
        })
    visitas.sort(key=lambda visita: _orden(visita["visita"], date.fromisoformat(visita["fecha"]) if visita["fecha"] else None, visita["visita_id"]))
    return {
        "participante": participante,
        "protocolo": identidad.codigo_canonico,
        "protocolo_consulta": protocolo,
        "visitas": visitas,
        "conflictos_identidad": conflictos,
    }


def _es_visita_telefonica(filas: list[MedicionHistorica]) -> bool:
    """Solo con evidencia en rol o sección; no se infiere por ausencia de antropometría."""
    for fila in filas:
        rol = _plano(fila.rol_visita or "")
        if "telefon" in rol:
            return True
        if "telefon" in _plano(fila.seccion or ""):
            return True
    return False


def _estado_captura(filas: list[MedicionHistorica], cola: ColaCaptura | None) -> str:
    """Cobertura de captura del alcance actual — no cumplimiento protocolar."""
    if not filas:
        return "sin_mediciones"
    if cola is not None and cola.estado == "parcial":
        return "parcial"
    if _es_visita_telefonica(filas):
        # Visita telefónica sin antropometría no se marca incompleta por ese motivo.
        return "completa"
    secciones = " ".join(_plano(fila.seccion or "") for fila in filas)
    if "antropometr" not in secciones or "signos vitales" not in secciones:
        return "parcial"
    return "completa"


def listar_revisiones(session: Session, centro_id: int, medicion_id: int) -> dict:
    """Solo lectura: snapshots append-only de una medición vigente."""
    vigente = session.scalar(
        select(MedicionHistorica).where(
            MedicionHistorica.centro_id == centro_id,
            MedicionHistorica.id == medicion_id,
        )
    )
    if vigente is None:
        return {"medicion_id": medicion_id, "revisiones": []}
    filas = list(session.scalars(
        select(MedicionHistoricaRevision)
        .where(
            MedicionHistoricaRevision.centro_id == centro_id,
            MedicionHistoricaRevision.medicion_id == medicion_id,
        )
        .order_by(MedicionHistoricaRevision.reemplazado_en.desc())
    ))
    return {
        "medicion_id": medicion_id,
        "origen_id": vigente.origen_id,
        "variable": vigente.variable,
        "valor_vigente": vigente.valor,
        "revisiones": [
            {
                "id": r.id,
                "valor": r.valor,
                "valor_original": r.valor_original,
                "unidad": r.unidad_canonica or r.unidad,
                "disponibilidad": r.disponibilidad,
                "hora": r.hora,
                "posicion": r.posicion,
                "fecha_clinica": r.fecha_clinica.isoformat() if r.fecha_clinica else None,
                "importado_en": r.importado_en.isoformat() if r.importado_en else None,
                "reemplazado_en": r.reemplazado_en.isoformat() if r.reemplazado_en else None,
                "referencia_alpha": r.referencia_alpha,
            }
            for r in filas
        ],
    }


def _filas_cola(session: Session, centro_id: int, protocolo: str, participante: str) -> list[ColaCaptura]:
    etiquetas = etiquetas_equivalentes(session, centro_id, protocolo)
    return list(session.scalars(
        select(ColaCaptura).where(
            ColaCaptura.centro_id == centro_id,
            ColaCaptura.protocolo.in_(etiquetas),
            ColaCaptura.participante == participante,
        )
    ))


def progreso(filas: list[ColaCaptura]) -> dict:
    hechas = sum(1 for fila in filas if fila.estado in {"lista", "parcial"})
    return {
        "total": len(filas),
        "capturadas": hechas,
        "texto": f"{hechas} de {len(filas)} visitas capturadas",
        "en_curso": any(fila.estado == "en_curso" for fila in filas),
    }


def encolar(session: Session, centro_id: int, protocolo: str, participante: str, visitas: list[dict], ahora: datetime | None = None) -> dict:
    ahora = ahora or datetime.now(timezone.utc)
    canon = resolver_protocolo(session, centro_id, protocolo).codigo_canonico
    existentes = _filas_cola(session, centro_id, canon, participante)
    if any(fila.estado == "en_curso" for fila in existentes):
        return {"reutilizada": True, **progreso(existentes)}
    por_origen = {fila.visita_origen: fila for fila in existentes}
    for visita in visitas:
        origen = str(visita.get("visita_id") or "").strip()
        nombre = str(visita.get("visita") or origen).strip()
        if not origen:
            continue
        modificado = _momento(visita["modificado"], ahora) if visita.get("modificado") else None
        fecha = date.fromisoformat(visita["fecha"]) if visita.get("fecha") else None
        fila = por_origen.get(origen)
        if fila is None:
            fila = ColaCaptura(
                centro_id=centro_id, protocolo=canon, participante=participante,
                visita=nombre, visita_origen=origen, estado="pendiente", actualizado_en=ahora,
            )
            session.add(fila)
            por_origen[origen] = fila
        elif fila.estado == "lista" and modificado is not None and (fila.modificado is None or modificado > fila.modificado):
            fila.estado = "pendiente"
            fila.ultimo_error = None
        fila.visita = nombre
        fila.fecha = fecha
        fila.modificado = modificado or fila.modificado
        fila.actualizado_en = ahora
    session.flush()
    return {"reutilizada": False, **progreso(list(por_origen.values()))}


def tomar_siguiente(session: Session, centro_id: int, protocolo: str, participante: str, ahora: datetime | None = None) -> dict | None:
    ahora = ahora or datetime.now(timezone.utc)
    filas = [fila for fila in _filas_cola(session, centro_id, protocolo, participante) if fila.estado == "pendiente"]
    if not filas:
        return None
    filas.sort(key=lambda fila: (fila.modificado is not None, fila.modificado or datetime.min, fila.fecha or date.min), reverse=True)
    elegida = filas[0]
    elegida.estado = "en_curso"
    elegida.actualizado_en = ahora
    session.flush()
    return {"visita": elegida.visita, "visita_id": elegida.visita_origen, "fecha": elegida.fecha.isoformat() if elegida.fecha else None}


def cerrar_visita(session: Session, centro_id: int, protocolo: str, participante: str, visita_id: str, estado: str, error: str | None = None, ahora: datetime | None = None) -> dict:
    ahora = ahora or datetime.now(timezone.utc)
    fila = session.scalar(
        select(ColaCaptura).where(
            ColaCaptura.centro_id == centro_id,
            ColaCaptura.protocolo == protocolo,
            ColaCaptura.participante == participante,
            ColaCaptura.visita_origen == str(visita_id),
        )
    )
    if fila is None:
        return progreso(_filas_cola(session, centro_id, protocolo, participante))
    if estado == "error":
        fila.estado = "pendiente"
        fila.ultimo_error = (error or "lectura_fallida")[:200]
    else:
        fila.estado = estado
        fila.ultimo_error = None
    fila.actualizado_en = ahora
    session.flush()
    return progreso(_filas_cola(session, centro_id, protocolo, participante))
