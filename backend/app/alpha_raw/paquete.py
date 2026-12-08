"""Clasifica y valida un paquete administrativo de Alpha sin importarlo a clinical."""

from __future__ import annotations

# Credenciales: rechazan el paquete entero.
CLAVES_CREDENCIALES = {
    "cookie",
    "cookies",
    "authorization",
    "accesstoken",
    "refreshtoken",
    "password",
}

# Datos personales de equipo/contacto en la definición admin: se borran y se guarda el resto.
# fullName aparece en investigators del protocolo; no es visita de paciente.
CLAVES_A_SANITIZAR = {
    "email",
    "mail",
    "phone",
    "telefono",
    "teléfono",
    "fullname",
    "patientfullname",
    "medicalrecordnumber",
}


class PaqueteRechazado(ValueError):
    pass


def documentos_de(payload: dict) -> list[dict]:
    if not isinstance(payload, dict):
        raise PaqueteRechazado("la exportación tiene que ser un objeto")
    if isinstance(payload.get("documentos"), list):
        piezas = payload["documentos"]
    else:
        piezas = [payload]
    if not piezas:
        raise PaqueteRechazado("faltan documentos")
    return piezas


def clasificar(pieza: dict) -> str:
    if not isinstance(pieza, dict):
        raise PaqueteRechazado("un documento no es un objeto")
    if "formularios" in pieza and isinstance(pieza.get("formularios"), list):
        primero = (pieza["formularios"] or [{}])[0]
        if isinstance(primero, dict) and "campos" in primero:
            raise PaqueteRechazado("el archivo es una captura de pantalla, no la definición administrativa de Alpha")
    if any(clave in pieza for clave in ("visitTracking", "patientFullName", "medicalRecordNumber", "numberInProtocol")):
        raise PaqueteRechazado("el archivo es una visita ejecutada y no se guarda en extracción de estructura")
    if "forms" in pieza or "_Fields" in pieza or (
        isinstance(pieza.get("fields"), list) and pieza["fields"] and isinstance(pieza["fields"][0], dict) and "_t" in pieza["fields"][0]
    ):
        return "formularios"
    if "visitsTemplates" in pieza or _es_listado_hojas(pieza) or ("crossVersionId" in pieza and "version" in pieza):
        return "hojas"
    if any(
        codigo in pieza
        for codigo in (
            "RoutesOfAdministration",
            "Units",
            "Frequencies",
            "Intensity",
            "Actions",
            "RelationWithDrugs",
        )
    ):
        return "catalogos"
    if "id" in pieza and any(clave in pieza for clave in ("protocolNumber", "code", "codigo")):
        return "protocolo"
    return "otro"


def _es_listado_hojas(pieza: dict) -> bool:
    filas = pieza.get("data") or pieza.get("items") or []
    return bool(filas) and isinstance(filas[0], dict) and "crossVersionId" in filas[0]


def rechazar_credenciales(valor) -> None:
    if isinstance(valor, dict):
        for clave, contenido in valor.items():
            if str(clave).lower() in CLAVES_CREDENCIALES:
                raise PaqueteRechazado(f"el archivo trae una credencial: {clave}")
            rechazar_credenciales(contenido)
    elif isinstance(valor, list):
        for item in valor:
            rechazar_credenciales(item)


def sanitizar_personales(valor):
    """Quita claves personales y deja la estructura administrativa."""
    if isinstance(valor, dict):
        salida = {}
        for clave, contenido in valor.items():
            if str(clave).lower() in CLAVES_A_SANITIZAR:
                continue
            salida[clave] = sanitizar_personales(contenido)
        return salida
    if isinstance(valor, list):
        return [sanitizar_personales(item) for item in valor]
    return valor


def meta_protocolo(piezas: list[dict]) -> tuple[int, str, str | None]:
    for pieza in piezas:
        if clasificar(pieza) != "protocolo":
            continue
        codigo = pieza.get("protocolNumber") or pieza.get("code") or pieza.get("codigo")
        if codigo is None or pieza.get("id") is None:
            raise PaqueteRechazado("el protocolo no trae id y código")
        centro = pieza.get("centerNumber")
        return int(pieza["id"]), str(codigo), None if centro is None else str(centro)
    raise PaqueteRechazado("falta el objeto del protocolo")


def resumen_paquete(piezas: list[dict]) -> dict:
    hojas = 0
    formularios = 0
    campos = 0
    catalogos = 0
    tipos: dict[str, int] = {}
    for pieza in piezas:
        tipo = clasificar(pieza)
        tipos[tipo] = tipos.get(tipo, 0) + 1
        if tipo == "hojas":
            filas = pieza.get("visitsTemplates") or pieza.get("data") or pieza.get("items") or ([pieza] if "crossVersionId" in pieza else [])
            hojas += len(filas)
        elif tipo == "formularios":
            forms = pieza.get("forms") or ([pieza] if "fields" in pieza or "_Fields" in pieza else [])
            formularios += len(forms)
            for form in forms:
                lista = form.get("fields") or []
                campos += len(lista) if isinstance(lista, list) else 0
        elif tipo == "catalogos":
            for codigo in (
                "RoutesOfAdministration",
                "Units",
                "Frequencies",
                "Intensity",
                "Actions",
                "RelationWithDrugs",
            ):
                if codigo in pieza:
                    catalogos += 1
    return {
        "documentos": len(piezas),
        "por_tipo": tipos,
        "hojas": hojas,
        "formularios": formularios,
        "campos": campos,
        "catalogos": catalogos,
    }


def validar_paquete(payload: dict) -> tuple[list[dict], dict, tuple[int, str, str | None]]:
    piezas = documentos_de(payload)
    rechazar_credenciales(piezas)
    piezas = [sanitizar_personales(pieza) for pieza in piezas]
    tipadas = [(clasificar(pieza), pieza) for pieza in piezas]
    if not any(tipo == "protocolo" for tipo, _ in tipadas):
        raise PaqueteRechazado("falta el objeto del protocolo")
    if not any(tipo == "hojas" for tipo, _ in tipadas):
        raise PaqueteRechazado("faltan las hojas de visita")
    meta = meta_protocolo(piezas)
    resumen = resumen_paquete(piezas)
    return piezas, resumen, meta


def clave_externa(tipo: str, pieza: dict) -> str | None:
    if tipo == "protocolo":
        return None if pieza.get("id") is None else str(pieza["id"])
    if tipo == "formularios":
        visit = pieza.get("visitId")
        if visit is not None:
            return str(visit)
        forms = pieza.get("forms") or []
        if forms and forms[0].get("id") is not None:
            return str(forms[0]["id"])
    if tipo == "hojas":
        filas = pieza.get("data") or pieza.get("visitsTemplates") or []
        if filas and filas[0].get("crossVersionId") is not None:
            return str(filas[0]["crossVersionId"])
        if pieza.get("crossVersionId") is not None:
            return str(pieza["crossVersionId"])
    return None
