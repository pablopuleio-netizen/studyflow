"""Reconoce respuestas JSON de Alpha por su estructura y las traduce al paquete interno.

No completa estados, unidades ni etapas numéricas: esas correspondencias no están confirmadas.
"""

from .alpha_import import ImportacionRechazada
from .catalog import CATALOGOS_SELECTOR, TIPOS_DE_CAMPO

CLAVES_PERSONALES = {
    "email",
    "mail",
    "phone",
    "telefono",
    "teléfono",
    "cookie",
    "cookies",
    "authorization",
    "accesstoken",
    "refreshtoken",
    "password",
    "fullname",
    "patientfullname",
    "medicalrecordnumber",
}

OFFSET_UNIDAD = {0: "dia", 1: "semana", 2: "mes"}
ESTADOS_NUMERICOS = {0: "borrador", 1: "vigente", 2: "historica"}
CATALOGO_POR_SYNC = {
    "RouteOfAdministration": "RoutesOfAdministration",
    "Unit": "Units",
    "Frequency": "Frequencies",
    "Intensity": "Intensity",
    "Relationwithdrug": "RelationWithDrugs",
    "Action": "Actions",
}


def preparar_paquete(documento: dict) -> dict:
    if not isinstance(documento, dict):
        raise ImportacionRechazada("la exportación tiene que ser un objeto")
    _rechazar_personales(documento)
    if _es_paquete_interno(documento):
        return documento
    piezas = documento.get("documentos") if isinstance(documento.get("documentos"), list) else [documento]
    protocolo = None
    hojas: dict[int, dict] = {}
    catalogos = []
    errores = []
    for pieza in piezas:
        if not isinstance(pieza, dict):
            errores.append("un documento no es un objeto")
            continue
        clase = _clasificar(pieza)
        if clase == "captura_interfaz":
            errores.append("el archivo es una captura de pantalla, no la definición administrativa de Alpha")
        elif clase == "ejecucion":
            errores.append("el archivo es una visita ejecutada y no se importa")
        elif clase == "protocolo":
            protocolo = _protocolo(pieza)
        elif clase == "hojas":
            for hoja in _hojas(pieza):
                hojas[hoja["codigo_logico"]] = hoja
        elif clase == "formularios":
            _unir_formularios(hojas, pieza, errores)
        elif clase == "catalogos":
            catalogos.extend(_catalogos(pieza))
        else:
            errores.append("no se reconoció la estructura del documento: " + ", ".join(sorted(pieza.keys())[:12]))
    if errores:
        raise ImportacionRechazada("; ".join(errores))
    if protocolo is None:
        raise ImportacionRechazada("falta el objeto del protocolo")
    if not hojas:
        raise ImportacionRechazada("faltan las hojas de visita")
    return {
        "protocolo": protocolo,
        "numero_de_centro": protocolo.pop("numero_de_centro", None),
        "matrices": list(hojas.values()),
        "catalogos": catalogos,
    }


def _es_paquete_interno(documento: dict) -> bool:
    protocolo = documento.get("protocolo")
    return isinstance(protocolo, dict) and "codigo" in protocolo and isinstance(documento.get("matrices"), list)


def _clasificar(pieza: dict) -> str:
    if "formularios" in pieza and "campos" in (pieza.get("formularios") or [{}])[0]:
        return "captura_interfaz"
    if any(clave in pieza for clave in ("visitTracking", "patientFullName", "medicalRecordNumber")):
        return "ejecucion"
    if "forms" in pieza or "_Fields" in pieza or (isinstance(pieza.get("fields"), list) and pieza["fields"] and "_t" in pieza["fields"][0]):
        return "formularios"
    if "visitsTemplates" in pieza or "crossVersionId" in pieza or _filas_hoja(pieza):
        return "hojas"
    if any(codigo in pieza for codigo in CATALOGOS_SELECTOR):
        return "catalogos"
    if "id" in pieza and any(clave in pieza for clave in ("protocolNumber", "code", "codigo")):
        return "protocolo"
    return "desconocido"


def _protocolo(pieza: dict) -> dict:
    codigo = pieza.get("protocolNumber") or pieza.get("code") or pieza.get("codigo")
    titulo = pieza.get("title") or pieza.get("titulo") or pieza.get("fullTitle")
    if not codigo or not titulo:
        raise ImportacionRechazada("el protocolo no trae código y título en campos reconocidos")
    fase = pieza.get("phase")
    if isinstance(fase, dict):
        fase = fase.get("title") or fase.get("code")
    return {
        "codigo": str(codigo),
        "titulo": str(titulo),
        "titulo_completo": pieza.get("fullTitle"),
        "fase": None if fase is None else str(fase),
        "referencia_origen": str(pieza.get("id")),
        "numero_de_centro": None if pieza.get("centerNumber") is None else str(pieza.get("centerNumber")),
    }


def _filas_hoja(pieza: dict) -> list:
    if isinstance(pieza.get("visitsTemplates"), list):
        return pieza["visitsTemplates"]
    if isinstance(pieza.get("data"), list) and pieza["data"] and isinstance(pieza["data"][0], dict) and "crossVersionId" in pieza["data"][0]:
        return pieza["data"]
    if isinstance(pieza.get("items"), list) and pieza["items"] and "crossVersionId" in pieza["items"][0]:
        return pieza["items"]
    if "crossVersionId" in pieza and "version" in pieza:
        return [pieza]
    return []


def _hojas(pieza: dict) -> list[dict]:
    grupos: dict[int, dict] = {}
    for fila in _filas_hoja(pieza):
        codigo = int(fila["crossVersionId"])
        hoja = grupos.setdefault(codigo, {"codigo_logico": codigo, "orden": int(fila.get("order") or fila.get("orden") or 0), "versiones": []})
        version = _version(fila)
        if any(item["numero"] == version["numero"] for item in hoja["versiones"]):
            continue
        hoja["versiones"].append(version)
    return list(grupos.values())


def _version(fila: dict) -> dict:
    estado = fila.get("stateName") or fila.get("estado")
    if isinstance(estado, str):
        estado = {"activa": "vigente", "vigente": "vigente", "historial": "historica", "histórica": "historica", "borrador": "borrador"}.get(estado.strip().lower())
    elif isinstance(fila.get("state"), int):
        estado = ESTADOS_NUMERICOS.get(fila["state"])
    if estado is None:
        raise ImportacionRechazada(f"la versión {fila.get('version')} (id {fila.get('id')}) no trae un estado reconocido")
    if isinstance(fila.get("offsetType"), int):
        unidad = OFFSET_UNIDAD.get(fila["offsetType"])
    else:
        unidad = fila.get("offsetUnit") or fila.get("offset_unidad")
    if unidad not in ("dia", "semana", "mes"):
        raise ImportacionRechazada(f"la versión {fila.get('version')} no trae la unidad del offset")
    titulo = fila.get("title") or fila.get("name") or fila.get("titulo") or ""
    etapa = fila.get("stageName") or fila.get("etapa")
    if not isinstance(etapa, str):
        texto = str(titulo).casefold()
        if "selección" in texto or "seleccion" in texto:
            etapa = "seleccion"
        elif "randomización" in texto or "randomizacion" in texto:
            etapa = "randomizacion"
    if not isinstance(etapa, str):
        raise ImportacionRechazada(f"la versión {fila.get('version')} no trae el nombre de la etapa")
    return {
        "numero": int(fila["version"]),
        "estado": estado,
        "titulo": titulo,
        "etapa": etapa,
        "orden": int(fila.get("order") or 0),
        "offset_cantidad": int(fila.get("offset") if fila.get("offset") is not None else fila.get("offset_cantidad")),
        "offset_unidad": unidad,
        "ventana_menos": int(fila.get("windowNeg") or 0),
        "ventana_mas": int(fila.get("windowPos") or 0),
        "es_basal": bool(fila.get("baseline") or False),
        "tipo_de_visita": "sin_etiqueta" if isinstance(fila.get("type"), int) else (fila.get("tipo_de_visita") or "presencial"),
        "referencia_origen": str(fila.get("id")),
        "formularios": [_formulario(item) for item in fila.get("forms") or []],
    }


def _unir_formularios(hojas: dict, pieza: dict, errores: list) -> None:
    forms = pieza.get("forms") or ([pieza] if "fields" in pieza or "_Fields" in pieza else [])
    if not forms:
        errores.append("el documento de formularios no trae forms")
        return
    visit_id = pieza.get("visitId") or forms[0].get("visitId")
    destino = None
    for hoja in hojas.values():
        for version in hoja["versiones"]:
            if version["referencia_origen"] == str(visit_id) or str(hoja["codigo_logico"]) == str(visit_id):
                destino = version
    if destino is None:
        errores.append(f"los formularios apuntan a la visita {visit_id}, que no está entre las hojas reconocidas")
        return
    destino["formularios"] = [_formulario(item) for item in forms]


def _formulario(item: dict) -> dict:
    campos = item.get("fields")
    if campos is None and isinstance(item.get("_Fields"), str):
        raise ImportacionRechazada("el formulario trae _Fields como texto y no el arreglo fields ya interpretado")
    return {
        "orden": int(item.get("order") or item.get("orden") or 0),
        "titulo": item.get("title") or item.get("name") or item.get("titulo") or "",
        "tipo": item.get("type") or item.get("formType") or "",
        "referencia_origen": None if item.get("id") is None else str(item.get("id")),
        "campos": [_campo(campo) for campo in campos or []],
    }


def _campo(campo: dict) -> dict:
    tipo = campo.get("_t") or campo.get("tipo")
    if tipo not in TIPOS_DE_CAMPO:
        raise ImportacionRechazada(f"tipo de campo no soportado: {tipo}")
    if campo.get("value") not in (None, ""):
        raise ImportacionRechazada("la definición trae un valor respondido")
    hijos = campo.get("template") or campo.get("componentTemplate") or []
    return {
        "clave_estable": campo.get("id"),
        "tipo": tipo,
        "etiqueta": campo.get("label") or "",
        "nombre": campo.get("name") or "",
        "orden": int(campo.get("order") or 0),
        "obligatorio": bool(campo.get("required") or False),
        "opciones": campo.get("options"),
        "placeholder": campo.get("placeholder") or "",
        "nota": campo.get("note") or "",
        "sync_to": campo.get("syncTo") or "",
        "components_type": campo.get("componentsType"),
        "snomed_expression": campo.get("snomedExpression"),
        "catalogo": CATALOGO_POR_SYNC.get(campo.get("syncTo")) if isinstance(campo.get("masterData"), dict) else (campo.get("catalog") or campo.get("masterData") if isinstance(campo.get("masterData"), str) else None),
        "oculta_si_no": list(campo.get("conditional") or []),
        "campos": [_campo(hijo) for hijo in hijos],
    }


def _catalogos(pieza: dict) -> list[dict]:
    salida = []
    for codigo in CATALOGOS_SELECTOR:
        if codigo not in pieza:
            continue
        items = []
        for item in pieza[codigo] or []:
            if "code" not in item or "title" not in item:
                raise ImportacionRechazada(f"un ítem de {codigo} no trae code y title")
            items.append({"codigo": str(item["code"]), "titulo": item["title"]})
        salida.append({"codigo": codigo, "items": items})
    return salida


def _rechazar_personales(valor) -> None:
    if isinstance(valor, dict):
        for clave, contenido in valor.items():
            if str(clave).lower() in CLAVES_PERSONALES:
                raise ImportacionRechazada(f"el archivo trae un dato personal o una credencial: {clave}")
            _rechazar_personales(contenido)
    elif isinstance(valor, list):
        for item in valor:
            _rechazar_personales(item)
