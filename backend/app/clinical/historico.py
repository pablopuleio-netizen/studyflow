"""Histórico clínico a partir de capturas del extractor de Alpha.

El extractor no entrega la visita sola: hay que tener el formulario abierto.
Esta importación no llama a Alpha y no guarda la evolución en texto libre.
"""

import zlib
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ColaCaptura, MedicionHistorica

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
    nombre = str(formulario.get("nombre") or "")
    if "consentimiento" not in _plano(nombre):
        return []
    salida = []
    for campo in formulario.get("campos") or []:
        if campo.get("guardado") is False or not campo.get("id"):
            continue
        etiqueta = _plano(str(campo.get("etiqueta") or ""))
        if "horario de inicio" in etiqueta:
            variable = "consentimiento_inicio"
        elif "horario de fin" in etiqueta:
            variable = "consentimiento_fin"
        else:
            continue
        hora = _hora(campo.get("valor"))
        if hora is None or any(item["variable"] == variable for item in salida):
            continue
        salida.append({
            "variable": variable,
            "toma": None,
            "valor": hora,
            "unidad": None,
            "hora": hora,
            "seccion": nombre,
            "referencia_alpha": str(campo["id"]),
        })
    return salida


def _afirmativo(valor) -> bool | None:
    texto = _plano(str(valor if valor is not None else ""))
    if texto in {"si", "true", "yes", "1"}:
        return True
    if texto in {"no", "false", "0"}:
        return False
    return None


def _horarios(formulario: dict) -> list[dict]:
    nombre = str(formulario.get("nombre") or "")
    salida = []
    vistos: set[str] = set()
    for campo in formulario.get("campos") or []:
        if campo.get("guardado") is False or not campo.get("id"):
            continue
        etiqueta = str(campo.get("etiqueta") or "").strip()
        plano = _plano(etiqueta)
        if "hora" not in plano and "horario" not in plano:
            continue
        hora = _hora(campo.get("valor"))
        if hora is None or str(campo["id"]) in vistos:
            continue
        vistos.add(str(campo["id"]))
        salida.append({
            "variable": "horario",
            "toma": None,
            "valor": hora,
            "unidad": None,
            "hora": hora,
            "seccion": f"{nombre} · {etiqueta}"[:80],
            "referencia_alpha": str(campo["id"]),
        })
    return salida


def _eventos_adversos(formulario: dict) -> list[dict]:
    nombre = str(formulario.get("nombre") or "")
    if "eventos adversos" not in _plano(nombre):
        return []
    decision = None
    referencia = ""
    for campo in formulario.get("campos") or []:
        if campo.get("guardado") is False or not campo.get("id"):
            continue
        etiqueta = _plano(str(campo.get("etiqueta") or ""))
        estado = _afirmativo(campo.get("valor"))
        if estado is None or not any(pista in etiqueta for pista in ("activo", "hubo", "present", "refiere", "nuevo", "evento")):
            continue
        decision = estado
        referencia = str(campo["id"])
        if "activo" in etiqueta:
            break
    if decision is None:
        decision = True
        referencia = referencia or str(nombre)
    return [{
        "variable": "eventos_adversos",
        "toma": None,
        "valor": "Activo" if decision else "No",
        "unidad": None,
        "hora": None,
        "seccion": nombre,
        "referencia_alpha": referencia[:80],
    }]


def mediciones_de_captura(captura: dict) -> list[dict]:
    """Traduce los formularios que ya arma el extractor. Ignora la evolución libre."""
    salida = []
    for formulario in captura.get("formularios") or []:
        salida.extend(_consentimiento(formulario))
        salida.extend(_horarios(formulario))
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
                salida.append({
                    "variable": variable,
                    "toma": toma,
                    "valor": valor,
                    "unidad": campo.get("unidad") or unidad,
                    "hora": None,
                    "seccion": str(formulario.get("nombre") or ""),
                    "referencia_alpha": str(campo["id"]),
                })
        if "signos vitales" in nombre:
            tomas = list(formulario.get("tomas") or []) or _tomas_de_campos(formulario.get("campos") or [])
            for toma in tomas:
                numero = int(toma.get("numero") or 0)
                ids = list(toma.get("ids") or [])
                hora = str(toma.get("hora") or "") or None
                if hora and "T" in hora:
                    hora = hora.split("T", 1)[1][:5]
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
                    salida.append({
                        "variable": variable,
                        "toma": numero,
                        "valor": valor,
                        "unidad": unidad,
                        "hora": hora,
                        "seccion": str(formulario.get("nombre") or ""),
                        "referencia_alpha": referencia,
                    })
    for item in salida:
        if item["variable"] == "horario":
            item["toma"] = zlib.crc32(item["referencia_alpha"].encode()) % 1_000_000 or 1
    return salida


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


def importar_capturas(session: Session, centro_id: int, paquetes: list[dict], ahora: datetime | None = None, usuario_id: int | None = None) -> dict:
    ahora = ahora or datetime.now(timezone.utc)
    creados = 0
    actualizados = 0
    omitidos = 0
    for paquete in paquetes:
        protocolo = str(paquete.get("protocolo") or "").strip()
        participante = str(paquete.get("participante") or "").strip()
        visita = str(paquete.get("visita") or "").strip()
        visita_origen = str(paquete.get("visita_id") or paquete.get("crossVersionId") or visita).strip()
        if not protocolo or not participante or not visita or not visita_origen:
            raise ValueError("cada captura necesita protocolo, participante, visita y visita_id")
        fecha = date.fromisoformat(paquete["fecha"]) if paquete.get("fecha") else None
        basal = paquete.get("basal") is True
        observado = _momento(paquete.get("observado_en"), ahora)
        captura = paquete.get("captura") or paquete
        for medicion in mediciones_de_captura(captura):
            origen = "|".join([protocolo, participante, visita_origen, medicion["variable"], str(medicion["toma"] or 0)])
            fila = session.scalar(
                select(MedicionHistorica).where(MedicionHistorica.centro_id == centro_id, MedicionHistorica.origen_id == origen)
            )
            if fila is not None and fila.observado_en is not None and _momento(observado, observado) < _momento(fila.observado_en, fila.observado_en):
                omitidos += 1
                continue
            if fila is None:
                fila = MedicionHistorica(centro_id=centro_id, origen_id=origen, importado_en=ahora)
                session.add(fila)
                creados += 1
            else:
                actualizados += 1
            fila.protocolo = protocolo
            fila.participante = participante
            fila.visita = visita
            fila.visita_origen = visita_origen
            fila.fecha = fecha
            fila.es_basal = basal
            fila.variable = medicion["variable"]
            fila.toma = medicion["toma"]
            fila.valor = medicion["valor"]
            fila.unidad = medicion["unidad"]
            fila.hora = medicion["hora"]
            fila.seccion = medicion["seccion"]
            fila.referencia_alpha = medicion["referencia_alpha"]
            fila.capturado_por = paquete.get("capturado_por") or usuario_id
            fila.observado_en = observado
            fila.importado_en = ahora
    session.flush()
    return {"creados": creados, "actualizados": actualizados, "omitidos": omitidos}


def _orden(visita: str, fecha: date | None, origen: str) -> tuple:
    numero = 10**6
    texto = visita.upper().replace(" ", "")
    if texto.startswith("V") and texto[1:].isdigit():
        numero = int(texto[1:])
    return (fecha or date.min, numero, origen)


def opciones(session: Session, centro_id: int, protocolo: str = "") -> dict:
    pares: set[tuple[str, str]] = set()
    for modelo in (MedicionHistorica, ColaCaptura):
        for prot, part in session.execute(
            select(modelo.protocolo, modelo.participante).where(modelo.centro_id == centro_id)
        ):
            if prot and part:
                pares.add((str(prot), str(part)))
    filtro = protocolo.strip()
    participantes = [
        {"participante": part, "protocolo": prot}
        for prot, part in sorted(pares)
        if not filtro or prot == filtro
    ]
    return {"protocolos": sorted({prot for prot, _ in pares}), "participantes": participantes}


def consultar(session: Session, centro_id: int, participante: str, protocolo: str) -> dict:
    filas = list(session.scalars(
        select(MedicionHistorica).where(
            MedicionHistorica.centro_id == centro_id,
            MedicionHistorica.participante == participante,
            MedicionHistorica.protocolo == protocolo,
        )
    ))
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
                "unidad": fila.unidad,
                "hora": fila.hora,
                "seccion": fila.seccion,
                "anterior": anteriores.get(clave),
                "basal": basales.get(clave),
                "referencia_alpha": fila.referencia_alpha,
            })
            anteriores[clave] = fila.valor
        visitas.append({
            "visita": muestra.visita,
            "visita_id": muestra.visita_origen,
            "fecha": muestra.fecha.isoformat() if muestra.fecha else None,
            "basal": muestra.es_basal,
            "captura": _estado_captura(grupos[origen], None),
            "mediciones": mediciones,
        })
    for fila in _filas_cola(session, centro_id, protocolo, participante):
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
    return {"participante": participante, "protocolo": protocolo, "visitas": visitas}


def _estado_captura(filas: list[MedicionHistorica], cola: ColaCaptura | None) -> str:
    if not filas:
        return "sin_mediciones"
    if cola is not None and cola.estado == "parcial":
        return "parcial"
    secciones = " ".join(_plano(fila.seccion or "") for fila in filas)
    if "antropometr" not in secciones or "signos vitales" not in secciones:
        return "parcial"
    return "completa"


def _filas_cola(session: Session, centro_id: int, protocolo: str, participante: str) -> list[ColaCaptura]:
    return list(session.scalars(
        select(ColaCaptura).where(
            ColaCaptura.centro_id == centro_id,
            ColaCaptura.protocolo == protocolo,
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
    existentes = _filas_cola(session, centro_id, protocolo, participante)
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
                centro_id=centro_id, protocolo=protocolo, participante=participante,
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
