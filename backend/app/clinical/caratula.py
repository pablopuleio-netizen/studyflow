"""Carátula de visita. Las filas salen de Drive; Alpha solo verifica la correspondencia.

Calendar aporta el encabezado y las indicaciones del turno. Una indicación que
ya está en Drive no se repite. Una que agrega o contradice queda pendiente de
conciliación. Ver docs/fuentes-documentos.md.
"""

import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .auditoria import roles_de
from .models import (
    Campo,
    CaratulaConfig,
    CaratulaEmitida,
    CaratulaProcedimiento,
    CaratulaVinculo,
    AsignacionProtocoloCita,
    GuiaDrive,
    GuiaCobertura,
    Formulario,
    MatrizVersion,
    Protocolo,
)

ROLES = {"coordinador", "investigador", "administrador"}
_RUIDO = {"hacer", "tambien", "también", "revisar", "para", "esta", "este", "visita", "del", "los", "las", "con", "una", "uno", "que"}


def _piezas(texto: str) -> set[str]:
    limpio = "".join(caracter if caracter.isalnum() else " " for caracter in texto.casefold())
    return {pieza for pieza in limpio.split() if pieza not in _RUIDO and (len(pieza) >= 4 or pieza in {"ecg", "imc", "fsh"})}


def conciliar(procedimientos: list[str], indicaciones: list[str]) -> list[str]:
    """Devuelve las indicaciones de Calendar que no coinciden con un procedimiento de Drive."""
    pendientes = []
    for indicacion in indicaciones:
        texto = indicacion.strip()
        if not texto:
            continue
        piezas = _piezas(texto)
        coincide = any(piezas & _piezas(nombre) for nombre in procedimientos)
        if not coincide:
            pendientes.append(texto)
    return pendientes


def _indice_secuencia(filas: list[str], fragmento: str) -> int | None:
    piezas = _piezas(fragmento)
    if not piezas:
        return None
    for indice, nombre in enumerate(filas):
        if piezas <= _piezas(nombre):
            return indice
    return None


def aplicar_secuencia(filas: list[str], reglas: list[str]) -> list[str]:
    """Mueve una fila antes de otra si la regla aprobada lo dice. El resto conserva su orden."""
    resultado = list(filas)
    for regla in reglas:
        texto = regla.casefold()
        if " antes de " not in texto:
            continue
        origen_txt, destino_txt = texto.split(" antes de ", 1)
        origen = _indice_secuencia(resultado, origen_txt)
        destino = _indice_secuencia(resultado, destino_txt)
        if origen is None or destino is None or origen == destino:
            continue
        fila = resultado.pop(origen)
        destino = _indice_secuencia(resultado, destino_txt)
        if destino is None:
            resultado.append(fila)
        else:
            resultado.insert(destino, fila)
    return resultado


def ordenar_ejecucion(filas: list[str], reglas: list[str]) -> list[str]:
    """El consentimiento va primero. Las reglas aprobadas solo reordenan lo que sigue."""
    consentimiento = [fila for fila in filas if "consentimiento" in fila.casefold()]
    resto = [fila for fila in filas if fila not in consentimiento]
    return consentimiento + aplicar_secuencia(resto, reglas)


def alias_visita_exacto(visita: str) -> str | None:
    """Conserva sufijo y «?» (V8B, V8B?). No reduce a V8."""
    hallazgo = re.search(r"\b(?:visita|v)\s*(\d+)([a-z])?(\?)?(?!\w)", visita or "", re.IGNORECASE)
    if hallazgo is None:
        return None
    letra = (hallazgo.group(2) or "").upper()
    duda = hallazgo.group(3) or ""
    return f"V{int(hallazgo.group(1))}{letra}{duda}"


def numero_visita(visita: str) -> str | None:
    """Número base de visita para rangos (V19B → V19). V y «visita» son sinónimos."""
    exacto = alias_visita_exacto(visita)
    if exacto is None:
        return None
    digitos = re.search(r"\d+", exacto)
    if digitos is None:
        return None
    return f"V{int(digitos.group(0))}"


def visita_con_sufijo_o_duda(visita: str) -> bool:
    exacto = alias_visita_exacto(visita) or ""
    return bool(re.search(r"[A-Z]\??$|\?$", exacto))


def visita_sin_esquema_esperado(visita: str) -> bool:
    """RETEST o repetición de laboratorio suelen no tener sección asociada en ESQUEMAS."""
    texto = (visita or "").casefold()
    if re.search(r"\bre[\s-]*test\b|\bretest\b", texto):
        return True
    if re.search(r"repeti\w*.{0,20}laborat|laborat\w*.{0,20}repeti|repite?\s+lab(?:oratorio)?\b", texto):
        return True
    return False


def visita_no_programada(visita: str) -> bool:
    """UNSCH / visita no programada / turno de procedimiento sin sección de protocolo."""
    texto = (visita or "").casefold()
    return bool(re.search(r"visita\s+no\s+programada|\bunsch(?:eduled)?\b|turno\s+de\s+procedimiento", texto))


def visita_extension_inicio(visita: str) -> bool:
    """Inicio de extensión (V1) — no usa la V1 de selección del protocolo base."""
    return bool(re.search(r"(?i)\bextensi[oó]n\b", visita or ""))


def visita_cierre_semana(visita: str) -> str | None:
    """«W72 · Cierre» / «Semana 72 · Cierre» → etiqueta temporal Semana N para la guía."""
    if not re.search(r"(?i)\bcierre\b", visita or ""):
        return None
    hallazgo = re.search(r"(?i)\b(?:semana|week|w)\s*(\d+)\b", visita or "")
    if hallazgo is None:
        return None
    return f"Semana {int(hallazgo.group(1))}"


def _mismo_protocolo_codigo(codigo_calendario: str, codigo_guia: str) -> bool:
    a = (codigo_calendario or "").strip().casefold()
    b = (codigo_guia or "").strip().casefold()
    if not a or not b:
        return False
    if a == b:
        return True
    ca = _codigo_catalogo(codigo_calendario).casefold()
    cb = _codigo_catalogo(codigo_guia).casefold()
    if ca == cb:
        return True
    return b.startswith(a) or a.startswith(b)


def _ficha_guia(session: Session, config: CaratulaConfig) -> dict:
    version = session.get(MatrizVersion, config.matriz_version_id)
    protocolo = session.get(Protocolo, config.protocolo_id)
    return {
        "config_id": config.id,
        "documento": protocolo.codigo if protocolo else "Guía Drive",
        "version": f"{version.titulo} · versión {version.numero}" if version else "",
        "seccion": config.alias,
        "estado_guia": config.estado,
    }


SECCION_MARITIME_V3 = [
    "EAS .",
    "Efectos adv del dispositivo.",
    "CONSULTA, PESO, IMC, CINTURA,  Signos vitales, asesorar estilo de vida saludable.",
    "Medic concomitante. Evaluación de hipoglucemias. Criterios de valoración.",
    "Solo prueba embarazo orina en fértiles.",
    "IWRS/DISPENSA.   SACAR FOTO AL KIT",
    "Se aclimata la jeringa FUERA DE LA CAJA 30 minutos.",
    "Revisión de diario de glucemia.",
    "ROTAR ZONA APLICACIÓN",
]


def asegurar_guias_drive(session: Session, centro_id: int) -> None:
    """Registra la sección ya leída. No vuelve a escribir en Drive."""
    archivo = "1CzBmJ2oxvl03HC0Za1hHu09oATvz_aby"
    existe = session.scalar(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.archivo_id == archivo, GuiaDrive.seccion == "SEMANA 2 = V3"))
    if existe is not None:
        if not existe.operativa or existe.visita_desde is None:
            existe.operativa = True
            existe.visita_desde = 3
            existe.visita_hasta = 3
            session.flush()
    else:
        session.add(GuiaDrive(
            centro_id=centro_id,
            archivo_id=archivo,
            codigo_protocolo="MARITIME HF 0227",
            nombre="Protocolo MARITIME HF 0227 esquema de visitas.docx",
            enlace=f"https://drive.google.com/file/d/{archivo}/view",
            seccion="SEMANA 2 = V3",
            alias_visita="V3",
            visita_desde=3,
            visita_hasta=3,
            modificado="2026-10-21T13:09:50.266Z",
            version_declarada="",
            estado="borrador",
            operativa=True,
            procedimientos=[{"orden": indice, "nombre": texto, "condicion": "en fértiles" if "fértiles" in texto.casefold() else ""} for indice, texto in enumerate(SECCION_MARITIME_V3, start=1)],
            creado_en=datetime.now(timezone.utc),
        ))
        session.flush()
    import json
    from pathlib import Path
    catalogo = json.loads(Path(__file__).with_name("catalogo_operativo.json").read_text(encoding="utf-8"))
    for item in catalogo:
        ya = session.scalar(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.archivo_id == item["archivo"], GuiaDrive.seccion == item["seccion"]))
        if ya is not None:
            continue
        session.add(GuiaDrive(
            centro_id=centro_id,
            archivo_id=item["archivo"],
            codigo_protocolo=item["codigo"],
            nombre=item["nombre"],
            enlace=f"https://drive.google.com/file/d/{item['archivo']}/view",
            seccion=item["seccion"],
            alias_visita=item["alias"],
            visita_desde=item["desde"],
            visita_hasta=item["hasta"],
            modificado=item["modificado"],
            version_declarada="",
            estado="borrador",
            operativa=True,
            procedimientos=[{"orden": indice, "nombre": texto, "condicion": "en fértiles" if "fértiles" in texto.casefold() else ""} for indice, texto in enumerate(item["lineas"], start=1)],
            creado_en=datetime.now(timezone.utc),
        ))
    session.flush()


def _ficha_drive(guia: GuiaDrive) -> dict:
    return {
        "config_id": f"drive-{guia.id}",
        "documento": guia.nombre,
        "version": guia.version_declarada or "Versión sin declarar",
        "seccion": guia.seccion,
        "estado_guia": guia.estado,
        "enlace": guia.enlace,
        "modificado": guia.modificado,
        "resumen": [item["nombre"] for item in guia.procedimientos],
    }


def protocolo_respaldado(session: Session, centro_id: int, codigo_calendario: str, protocolo_id: int) -> bool:
    """Código canónico, alias ya confirmado o el mismo identificador guardado en la guía de Drive."""
    protocolo = session.get(Protocolo, protocolo_id)
    if protocolo is None or protocolo.centro_id != centro_id:
        return False
    codigo = (codigo_calendario or "").strip().casefold()
    if not codigo:
        return False
    if codigo == protocolo.codigo.strip().casefold():
        return True
    alias = session.scalars(select(CaratulaVinculo).where(
        CaratulaVinculo.centro_id == centro_id,
        CaratulaVinculo.protocolo_id == protocolo_id,
    )).all()
    return any(item.codigo_calendario.strip().casefold() == codigo for item in alias)


def candidatos_guia(session: Session, centro_id: int, codigo_calendario: str, numero: str | None) -> list[dict]:
    if not numero:
        return []
    asegurar_guias_drive(session, centro_id)
    orden = int(numero[1:])
    configs = session.scalars(select(CaratulaConfig).where(CaratulaConfig.centro_id == centro_id)).all()
    fichas = [
        _ficha_guia(session, config)
        for config in configs
        if config.alias.strip().casefold() == numero.casefold() and protocolo_respaldado(session, centro_id, codigo_calendario, config.protocolo_id)
    ]
    vistos = {str(item["config_id"]) for item in fichas}
    for guia in session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id)).all():
        if not _mismo_protocolo_codigo(codigo_calendario, guia.codigo_protocolo):
            continue
        if guia.alias_visita.casefold() != numero.casefold() and not _cubre_visita(guia, orden):
            continue
        ficha = _ficha_drive(guia)
        if ficha["config_id"] in vistos:
            continue
        fichas.append(ficha)
        vistos.add(ficha["config_id"])
    return fichas


def _orden_seccion_guia(guia: GuiaDrive) -> int:
    if guia.visita_desde is not None:
        return int(guia.visita_desde)
    hallazgo = re.search(r"\b(?:visita|v)\s*(\d+)[a-z]?\b", f"{guia.alias_visita} {guia.seccion}", re.IGNORECASE)
    return int(hallazgo.group(1)) if hallazgo else 10**9


def buscar_en_archivos(session: Session, centro_id: int, codigo: str, visita: str) -> dict:
    """Consulta las guías ya importadas. No lista ni escribe archivos de Drive."""
    asegurar_guias_drive(session, centro_id)
    if visita_no_programada(visita):
        return {
            "encontrados": [],
            "cercanos": [],
            "motivo": "Procedimientos sin guía",
            "ultimo_recurso": False,
            "sin_esquema_esperado": True,
        }
    if visita_sin_esquema_esperado(visita):
        return {
            "encontrados": [],
            "cercanos": [],
            "motivo": "RETEST o repetición de laboratorio: no suele tener sección asociada en ESQUEMAS.",
            "ultimo_recurso": True,
            "sin_esquema_esperado": True,
        }
    numero = numero_visita(visita)
    texto = (codigo or "").strip()
    guias = session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id)).all()
    del_protocolo = [guia for guia in guias if _mismo_protocolo_codigo(texto, guia.codigo_protocolo)]
    if not del_protocolo:
        archivo = _archivo_confirmado(texto)
        if archivo:
            del_protocolo = [guia for guia in guias if guia.archivo_id == archivo]
    if not del_protocolo:
        return {"encontrados": [], "cercanos": [], "motivo": "No hay un archivo de procedimientos importado para este protocolo.", "ultimo_recurso": True}
    if numero is None:
        return {
            "encontrados": [_ficha_drive(guia) for guia in del_protocolo],
            "cercanos": [],
            "motivo": "Elegí la sección que corresponde a esta cita.",
            "ultimo_recurso": True,
        }
    orden = int(numero[1:])
    de_la_visita = [
        guia for guia in del_protocolo
        if guia.alias_visita.casefold() == numero.casefold() or _cubre_visita(guia, orden)
    ]
    if de_la_visita:
        return {"encontrados": [_ficha_drive(guia) for guia in de_la_visita], "cercanos": [], "motivo": "", "ultimo_recurso": False}
    cercanos = sorted(del_protocolo, key=lambda guia: (abs(_orden_seccion_guia(guia) - orden), _orden_seccion_guia(guia), guia.seccion))
    return {
        "encontrados": [],
        "cercanos": [_ficha_drive(guia) for guia in cercanos[:12]],
        "motivo": f"No hay sección exacta para {numero}. Elegí una sección cercana del mismo protocolo o usá último recurso en la visita.",
        "ultimo_recurso": True,
    }


def cobertura_pares(session: Session, centro_id: int, pares: list[dict]) -> list[dict]:
    salida = []
    for par in pares:
        codigo = str(par.get("protocolo") or "").strip()
        visita = str(par.get("visita") or "")
        numero = numero_visita(visita)
        guia = guia_jornada(session, centro_id, codigo, visita)
        seleccion = None
        if numero:
            fila = session.scalar(select(GuiaCobertura).where(
                GuiaCobertura.centro_id == centro_id,
                GuiaCobertura.codigo_calendario == codigo,
                GuiaCobertura.alias_visita == numero,
            ))
            if fila is not None:
                referencia = f"drive-{fila.guia_drive_id}" if fila.guia_drive_id is not None else fila.config_id
                seleccion = {"config_id": referencia, "documento": fila.documento, "version": fila.version_etiqueta, "seccion": fila.seccion}
        salida.append({
            "protocolo": codigo,
            "visita": visita,
            "cantidad": int(par.get("cantidad") or 0),
            "estado": guia["motivo"] or "vinculada",
            "procedimientos": guia["procedimientos"],
            "auditoria": guia["auditoria"],
            "candidatos": candidatos_guia(session, centro_id, codigo, numero),
            "seleccion": seleccion,
        })
    return salida


def confirmar_cobertura(session: Session, centro_id: int, usuario_id: int, codigo: str, visita: str, config_id: int | str) -> dict:
    numero = numero_visita(visita)
    if numero is None:
        raise ValueError("la visita no tiene un número V explícito")
    if str(config_id).startswith("drive-"):
        origen = session.get(GuiaDrive, int(str(config_id).split("-", 1)[1]))
        if origen is None or origen.centro_id != centro_id:
            raise ValueError("esa guía no corresponde a la visita")
        archivo = _archivo_confirmado(codigo)
        if not _mismo_protocolo_codigo(codigo, origen.codigo_protocolo) and not (archivo and origen.archivo_id == archivo):
            raise ValueError("el protocolo de Calendar no coincide con el código, el alias ni el documento de Drive")
        ficha = _ficha_drive(origen)
        config = None
    else:
        config = session.get(CaratulaConfig, int(config_id))
        if config is None or config.centro_id != centro_id:
            raise ValueError("esa guía no corresponde a la visita")
        if not protocolo_respaldado(session, centro_id, codigo, config.protocolo_id):
            raise ValueError("el protocolo de Calendar no coincide con el código, el alias ni el documento de Drive")
        ficha = _ficha_guia(session, config)
    fila = session.scalar(select(GuiaCobertura).where(
        GuiaCobertura.centro_id == centro_id,
        GuiaCobertura.codigo_calendario == codigo.strip(),
        GuiaCobertura.alias_visita == numero,
    ))
    if fila is None:
        fila = GuiaCobertura(
            centro_id=centro_id,
            codigo_calendario=codigo.strip(),
            alias_visita=numero,
            config_id=None if config is None else config.id,
            guia_drive_id=None if config is not None else int(str(config_id).split("-", 1)[1]),
            protocolo_id=None if config is None else config.protocolo_id,
            documento=ficha["documento"],
            version_etiqueta=ficha["version"],
            seccion=ficha["seccion"],
            usuario_id=usuario_id,
            registrada_en=datetime.now(timezone.utc),
        )
        session.add(fila)
    else:
        fila.config_id = None if config is None else config.id
        fila.guia_drive_id = None if config is not None else int(str(config_id).split("-", 1)[1])
        fila.protocolo_id = None if config is None else config.protocolo_id
        fila.documento = ficha["documento"]
        fila.version_etiqueta = ficha["version"]
        fila.seccion = ficha["seccion"]
        fila.usuario_id = usuario_id
        fila.registrada_en = datetime.now(timezone.utc)
    session.flush()
    return guia_jornada(session, centro_id, codigo.strip(), visita)


def secciones_operativas(session: Session, centro_id: int, codigo: str) -> list[dict]:
    from app.clinical.catalogo_sync import _es_guia_nota

    asegurar_guias_drive(session, centro_id)
    texto = (codigo or "").strip().casefold()
    vistas = []
    vistos = set()
    for guia in session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.operativa.is_(True))).all():
        if _es_guia_nota(guia):
            continue
        propio = guia.codigo_protocolo.strip()
        if propio.casefold() != texto and not propio.casefold().startswith(texto):
            continue
        clave = (propio, guia.alias_visita)
        if clave in vistos:
            continue
        vistos.add(clave)
        vistas.append({"codigo": propio, "alias": guia.alias_visita, "seccion": guia.seccion})
    return vistas


def resolver_cita(session: Session, centro_id: int, usuario_id: int, cita_id: str, fecha: str, codigo: str, visita: str) -> dict:
    """Guarda la decisión para esta cita. No crea un alias global ni escribe Calendar."""
    fila = session.scalar(select(AsignacionProtocoloCita).where(
        AsignacionProtocoloCita.centro_id == centro_id,
        AsignacionProtocoloCita.cita_id == cita_id,
    ))
    cambio = {"en": datetime.now(timezone.utc).isoformat(), "usuario_id": usuario_id, "codigo": codigo, "visita": visita}
    if fila is None:
        fila = AsignacionProtocoloCita(
            centro_id=centro_id,
            cita_id=cita_id,
            fecha=fecha,
            protocolo_id=None,
            codigo_operativo=codigo,
            visita_asignada=visita,
            usuario_id=usuario_id,
            registrada_en=datetime.now(timezone.utc),
            cambios=[cambio],
        )
        session.add(fila)
    else:
        if codigo:
            fila.codigo_operativo = codigo
        if visita:
            fila.visita_asignada = visita
        fila.usuario_id = usuario_id
        fila.registrada_en = datetime.now(timezone.utc)
        fila.cambios = [*(fila.cambios or []), cambio]
    session.flush()
    return {"cita_id": cita_id, "codigo": fila.codigo_operativo, "visita": fila.visita_asignada}


def asignar_protocolo_cita(session: Session, centro_id: int, usuario_id: int, cita_id: str, fecha: str, protocolo_id: int) -> dict:
    protocolo = session.get(Protocolo, protocolo_id)
    if protocolo is None or protocolo.centro_id != centro_id:
        raise ValueError("el protocolo no está en el catálogo del centro")
    fila = session.scalar(select(AsignacionProtocoloCita).where(
        AsignacionProtocoloCita.centro_id == centro_id,
        AsignacionProtocoloCita.cita_id == cita_id,
    ))
    cambio = {"en": datetime.now(timezone.utc).isoformat(), "usuario_id": usuario_id, "protocolo_id": protocolo_id, "codigo": protocolo.codigo}
    if fila is None:
        fila = AsignacionProtocoloCita(
            centro_id=centro_id,
            cita_id=cita_id,
            fecha=fecha,
            protocolo_id=protocolo_id,
            usuario_id=usuario_id,
            registrada_en=datetime.now(timezone.utc),
            cambios=[cambio],
        )
        session.add(fila)
    else:
        fila.protocolo_id = protocolo_id
        fila.usuario_id = usuario_id
        fila.registrada_en = datetime.now(timezone.utc)
        fila.cambios = [*(fila.cambios or []), cambio]
    session.flush()
    guia = guia_jornada(session, centro_id, protocolo.codigo, "V1")
    return {"cita_id": cita_id, "codigo": protocolo.codigo, "estado": guia["motivo"] or "vinculada", "procedimientos": guia["procedimientos"], "auditoria": guia["auditoria"]}


def asignaciones_cita(session: Session, centro_id: int, fecha: str) -> list[dict]:
    filas = session.scalars(select(AsignacionProtocoloCita).where(
        AsignacionProtocoloCita.centro_id == centro_id,
        AsignacionProtocoloCita.fecha == fecha,
    )).all()
    salida = []
    for fila in filas:
        protocolo = session.get(Protocolo, fila.protocolo_id) if fila.protocolo_id else None
        salida.append({"cita_id": fila.cita_id, "codigo": (fila.codigo_operativo or (protocolo.codigo if protocolo else "")), "visita": fila.visita_asignada or "", "cambios": len(fila.cambios or [])})
    return salida


def _cargado(guia: GuiaDrive, companeras: list[GuiaDrive] | None = None) -> dict:
    titulos = []
    for item in [guia, *(companeras or [])]:
        if item.seccion not in titulos:
            titulos.append(item.seccion)
    return {
        "etiqueta": "Cargado desde Drive",
        "enlace": guia.enlace,
        "seccion": " · ".join(titulos),
        "version": guia.version_declarada or "Versión sin declarar",
        "modificado": guia.modificado,
    }


def _vinculos_esquema() -> list[dict]:
    import json
    from pathlib import Path
    return json.loads((Path(__file__).resolve().parents[2] / "config" / "vinculos_esquema.json").read_text(encoding="utf-8")).get("protocolos") or []


def _codigo_catalogo(codigo: str) -> str:
    """MK sin aclaración es MK 015. EASI sin número es siempre 0020. 037 identifica el estudio nuevo del catálogo."""
    return {
        "mk": "MK 015",
        "037": "MK 037-00",
        "easi": "EASI-BIPI 0020",
        "easi 0020": "EASI-BIPI 0020",
    }.get(codigo.strip().casefold(), codigo.strip())


def _archivo_confirmado(codigo: str) -> str:
    """ID de Drive confirmado para el código o su alias. No reemplaza una cobertura manual."""
    texto = (codigo or "").strip().casefold()
    canon = _codigo_catalogo(codigo).casefold()
    for item in _vinculos_esquema():
        nombres = {str(item.get("codigo") or "").strip().casefold(), str(item.get("alias") or "").strip().casefold()}
        if texto in nombres or canon in nombres:
            return str(item.get("archivo") or "")
    return ""


def _firma_procedimientos(guia: GuiaDrive) -> tuple:
    return tuple((str(item.get("nombre") or "").casefold(), str(item.get("condicion") or "").casefold()) for item in (guia.procedimientos or []))


def _cubre_visita(guia: GuiaDrive, orden: int) -> bool:
    if guia.visita_desde is not None and guia.visita_hasta is not None and guia.visita_desde <= orden <= guia.visita_hasta:
        return True
    texto = f"{guia.alias_visita or ''} {guia.seccion or ''}"
    # V y «visita» son el mismo marcador de número de visita.
    mencionados = {int(numero) for numero in re.findall(r"\b(?:visita|v)\s*(\d+)[a-z]?\b", texto, flags=re.IGNORECASE)}
    return orden in mencionados


def _etiquetas_ambiguas(session: Session, centro_id: int, codigo: str) -> str:
    texto = codigo.strip()
    asegurar_guias_drive(session, centro_id)
    codigos = sorted({guia.codigo_protocolo for guia in session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.operativa.is_(True))).all() if guia.codigo_protocolo.casefold().startswith(texto.casefold()) and guia.codigo_protocolo.casefold() != texto.casefold()})
    if len(codigos) > 1:
        return f"La etiqueta {texto} coincide con más de un protocolo: {', '.join(codigos)}. Falta el código completo."
    return ""


def _operativas(session: Session, centro_id: int, codigo: str, numero: str) -> list[GuiaDrive]:
    from app.clinical.catalogo_sync import _es_guia_nota

    asegurar_guias_drive(session, centro_id)
    busqueda = {(codigo or "").strip().casefold(), _codigo_catalogo(codigo).casefold()}
    archivo = _archivo_confirmado(codigo)
    orden = int(numero[1:])
    encontradas = [
        guia for guia in session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.operativa.is_(True))).all()
        if not _es_guia_nota(guia)
        and _cubre_visita(guia, orden)
        and (guia.codigo_protocolo.strip().casefold() in busqueda or (archivo and guia.archivo_id == archivo))
    ]
    del_archivo = [guia for guia in encontradas if archivo and guia.archivo_id == archivo]
    return del_archivo or encontradas


def _sin_acento(texto: str) -> str:
    return (texto or "").replace("í", "i").replace("Í", "I")


def _titulo_guia(guia: GuiaDrive) -> str:
    return _sin_acento(f"{guia.alias_visita} {guia.seccion}").casefold()


def _marcas_explicitas(visita: str) -> list[tuple[str, int]]:
    """W≡week/semana y D≡day/día al leer marcas temporales de Calendar."""
    texto = _sin_acento(visita or "")
    marcas = []
    for tipo, patron in (
        ("semana", r"(?:semana|week|w)"),
        ("dia", r"(?:dia|day|d)"),
        ("mes", r"(?:mes|month)"),
    ):
        for hallazgo in re.finditer(rf"\b{patron}\s*(\d+)\b", texto, re.IGNORECASE):
            marcas.append((tipo, int(hallazgo.group(1))))
    return marcas


def _guias_por_marca(guias: list[GuiaDrive], marca: tuple[str, int]) -> list[GuiaDrive]:
    tipo, numero = marca
    if tipo == "semana":
        patron = re.compile(rf"\b(?:semana|week|w)\s*{numero}\b", re.IGNORECASE)
    elif tipo == "dia":
        patron = re.compile(rf"\b(?:dia|day|d)\s*{numero}\b", re.IGNORECASE)
    else:
        patron = re.compile(rf"\b{tipo}\s*{numero}\b", re.IGNORECASE)
    return [guia for guia in guias if patron.search(_titulo_guia(guia))]


def _rama_pedida(visita: str) -> str:
    texto = _sin_acento(visita or "").casefold()
    abierta = "rama abierta" in texto
    ciega = "rama ciega" in texto or "ramas ciegas" in texto
    if abierta and not ciega:
        return "abierta"
    if ciega and not abierta:
        return "ciega"
    return ""


def _por_rama(guias: list[GuiaDrive], visita: str) -> list[GuiaDrive] | str:
    rama = _rama_pedida(visita)
    if not rama:
        return guias
    propias = [guia for guia in guias if rama in _sin_acento(guia.seccion).casefold()]
    if guias and not propias:
        return "Falta confirmar la rama."
    return propias


def _seccion_temporal(session: Session, centro_id: int, codigo: str, visita: str) -> list[GuiaDrive] | str | None:
    """Devuelve las secciones equivalentes, un motivo si hay contradicción, o None si no hay marca útil."""
    if _etiquetas_ambiguas(session, centro_id, codigo):
        return None
    marcas = _marcas_explicitas(visita)
    if not marcas:
        return None
    from app.clinical.catalogo_sync import _es_guia_nota

    asegurar_guias_drive(session, centro_id)
    busqueda = {codigo.strip().casefold(), _codigo_catalogo(codigo).casefold()}
    archivo = _archivo_confirmado(codigo)
    propias = [
        guia for guia in session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.operativa.is_(True))).all()
        if not _es_guia_nota(guia)
        and (guia.codigo_protocolo.strip().casefold() in busqueda or (archivo and guia.archivo_id == archivo))
    ]
    del_archivo = [guia for guia in propias if archivo and guia.archivo_id == archivo]
    propias = del_archivo or propias
    if not propias:
        return None
    encontradas: list[GuiaDrive] = []
    for marca in marcas:
        coinciden = _guias_por_marca(propias, marca)
        de_la_rama = _por_rama(coinciden, visita)
        if isinstance(de_la_rama, str):
            return de_la_rama
        firmas = {_firma_procedimientos(guia) for guia in de_la_rama}
        if len(firmas) > 1:
            nombres = "; ".join(guia.seccion for guia in de_la_rama[:8])
            return f"Falta confirmar la rama. {nombres}."
        encontradas.extend(de_la_rama)
    if len({_firma_procedimientos(guia) for guia in encontradas}) > 1:
        nombres = "; ".join(guia.seccion for guia in encontradas[:8])
        return f"La semana, el día o el mes de Calendar apuntan a secciones distintas: {nombres}."
    if encontradas:
        return encontradas
    return None


def _guia_extension(session: Session, centro_id: int, original: str, codigo: str, visita: str, emitir) -> dict:
    """Resuelve Extensión · V1 sin caer en la V1 de selección del protocolo base."""
    numero = numero_visita(visita) or "V1"
    if session is None:
        return emitir(
            "Visita de extensión sin guía",
            [],
            f"Inicio de extensión ({numero}): falta el esquema de extensión vinculado en Drive.",
        )
    from app.clinical.catalogo_sync import _es_guia_nota

    asegurar_guias_drive(session, centro_id)
    candidatas = [
        guia
        for guia in session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.operativa.is_(True))).all()
        if not _es_guia_nota(guia)
        and re.search(r"(?i)extensi", f"{guia.codigo_protocolo} {guia.nombre} {guia.seccion}")
        and (
            guia.alias_visita.strip().casefold() == numero.casefold()
            or re.search(rf"(?i)\b(?:visita|v)\s*{re.escape(numero.lstrip('Vv'))}\b", guia.seccion or "")
            or re.search(r"(?i)visita\s*1\s+es\s+la\s+semana", guia.seccion or "")
        )
    ]
    # Prefer guides tied to the same Maritime family when several exist.
    if len(candidatas) > 1 and re.search(r"(?i)maritime", original or codigo or ""):
        afin = [guia for guia in candidatas if re.search(r"(?i)maritime", f"{guia.codigo_protocolo} {guia.nombre}")]
        if afin:
            candidatas = afin
    if len({_firma_procedimientos(guia) for guia in candidatas}) == 1 and candidatas:
        candidatas = candidatas[:1]
    if len(candidatas) == 1:
        origen = candidatas[0]
        return emitir("", origen.procedimientos, f"Cargado desde Drive. Extensión · Sección {origen.seccion}.", _cargado(origen))
    if len(candidatas) > 1:
        secciones = "; ".join(guia.seccion for guia in candidatas[:8])
        return emitir("Varios documentos posibles", [], f"Hay secciones de extensión distintas: {secciones}.")
    return emitir(
        "Visita de extensión sin guía",
        [],
        f"Inicio de extensión ({numero}): no hay sección de extensión vinculada en Drive para {original or codigo}.",
    )


def guia_jornada(session: Session, centro_id: int, protocolo: str, visita: str) -> dict:
    """Vincula una visita de Calendar con la sección única de la carpeta operativa. No escribe en Drive ni consulta Alpha."""
    original = (protocolo or "").strip()
    codigo = _codigo_catalogo(original)
    visita_mostrar = visita
    cierre_semana = visita_cierre_semana(visita)
    if cierre_semana:
        # Cierre W72 → busca Semana 72 (= V21), no un número V del rótulo «Cierre».
        visita = cierre_semana

    def emitir(motivo: str, procedimientos: list, auditoria: str, cargado: dict | None = None, visita_local: str | None = None) -> dict:
        return _guia(motivo, procedimientos, auditoria, cargado, visita_mostrar if visita_local is None else visita_local, codigo=original)

    if visita_sin_esquema_esperado(visita_mostrar):
        return emitir("Sin esquema esperado", [], "RETEST o repetición de laboratorio: no suele tener sección asociada en ESQUEMAS.")
    if visita_no_programada(visita_mostrar):
        return emitir("Procedimientos sin guía", [], "Visita no programada o turno de procedimiento: no hay sección específica en ESQUEMAS. El motivo de la cita permanece visible.")
    if visita_extension_inicio(visita_mostrar):
        return _guia_extension(session, centro_id, original, codigo, visita_mostrar, emitir)
    exacto = alias_visita_exacto(visita)
    numero = numero_visita(visita)
    if exacto and visita_con_sufijo_o_duda(visita):
        if session is None:
            return emitir(
                "Falta confirmar la visita",
                [],
                f"Calendar indica {exacto}. Se resuelve solo con una sección exacta o un alias confirmado.",
            )
        from app.clinical.catalogo_sync import _es_guia_nota

        asegurar_guias_drive(session, centro_id)
        archivo = _archivo_confirmado(original) or _archivo_confirmado(codigo)
        candidatas_exactas = [
            guia for guia in session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.operativa.is_(True))).all()
            if not _es_guia_nota(guia)
            and (
                guia.alias_visita.strip().casefold() == exacto.casefold()
                or guia.seccion.strip().casefold().rstrip(":") == exacto.casefold()
            )
            and (
                guia.codigo_protocolo.strip().casefold() in {original.casefold(), codigo.casefold(), _codigo_catalogo(original).casefold(), _codigo_catalogo(codigo).casefold()}
                or (archivo and guia.archivo_id == archivo)
            )
        ]
        if len(candidatas_exactas) == 1:
            origen = candidatas_exactas[0]
            return emitir("", origen.procedimientos, f"Cargado desde Drive. Sección {origen.seccion}.", _cargado(origen))
        if len(candidatas_exactas) > 1:
            secciones = "; ".join(guia.seccion for guia in candidatas_exactas[:8])
            return emitir("Varios documentos posibles", [], f"Hay secciones con procedimientos distintos: {secciones}.")
        for clave in {original, codigo, _codigo_catalogo(original), _codigo_catalogo(codigo)}:
            elegida = session.scalar(select(GuiaCobertura).where(
                GuiaCobertura.centro_id == centro_id,
                GuiaCobertura.codigo_calendario == clave,
                GuiaCobertura.alias_visita == exacto,
            ))
            if elegida is not None and elegida.guia_drive_id is not None:
                origen = session.get(GuiaDrive, elegida.guia_drive_id)
                if origen is not None and origen.estado == "aprobada":
                    auditoria = f"Alias confirmado {elegida.codigo_calendario}. Documento {elegida.documento}. Sección {elegida.seccion}."
                    return emitir("", origen.procedimientos, auditoria, None)
        return emitir(
            "Falta confirmar la visita",
            [],
            f"Calendar indica {exacto}. Se resuelve solo con una sección exacta o un alias confirmado.",
        )
    if not numero:
        from app.clinical.catalogo_sync import _es_guia_nota

        asegurar_guias_drive(session, centro_id)
        textuales = [
            guia for guia in session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.operativa.is_(True))).all()
            if not _es_guia_nota(guia)
            and guia.codigo_protocolo.strip().casefold() == codigo.casefold()
            and (guia.alias_visita.casefold() == visita.strip().casefold() or guia.seccion.strip().casefold().rstrip(":") == visita.strip().casefold())
        ]
        if len(textuales) > 1:
            de_la_rama = _por_rama(textuales, visita)
            if isinstance(de_la_rama, str):
                return emitir(de_la_rama, [], de_la_rama)
            textuales = de_la_rama
        if len(textuales) > 1 and len({_firma_procedimientos(guia) for guia in textuales}) == 1:
            origen = textuales[0]
            return emitir("", origen.procedimientos, f"Cargado desde Drive. Sección {_cargado(origen, textuales)['seccion']}.", _cargado(origen, textuales))
        if len(textuales) == 1:
            origen = textuales[0]
            return emitir("", origen.procedimientos, f"Cargado desde Drive. Sección {origen.seccion}.", _cargado(origen))
        if len(textuales) > 1:
            nombres = "; ".join(guia.seccion for guia in textuales[:8])
            return emitir(f"Falta confirmar la rama. {nombres}.", [], f"Falta confirmar la rama. {nombres}.")
        temporal = _seccion_temporal(session, centro_id, codigo, visita)
        if isinstance(temporal, str):
            motivo = temporal if temporal.startswith("Falta confirmar") else "Varios documentos posibles"
            return emitir(motivo, [], temporal)
        if temporal:
            return emitir("", temporal[0].procedimientos, f"Cargado desde Drive. Sección {_cargado(temporal[0], temporal)['seccion']}.", _cargado(temporal[0], temporal))
    if numero:
        elegida = None
        for clave in {original, codigo}:
            elegida = session.scalar(select(GuiaCobertura).where(
                GuiaCobertura.centro_id == centro_id,
                GuiaCobertura.codigo_calendario == clave,
                GuiaCobertura.alias_visita == numero,
            ))
            if elegida is not None:
                break
        if elegida is not None and elegida.guia_drive_id is not None:
            origen = session.get(GuiaDrive, elegida.guia_drive_id)
            if origen is not None and origen.estado == "aprobada":
                auditoria = f"Alias {elegida.codigo_calendario}. Documento {elegida.documento}. Versión {elegida.version_etiqueta}. Sección {elegida.seccion}. Enlace {origen.enlace}. Modificado {origen.modificado}."
                return emitir("", origen.procedimientos, auditoria, None)
        elif elegida is not None:
            config = session.get(CaratulaConfig, elegida.config_id)
            auditoria = f"Alias {elegida.codigo_calendario}. Documento {elegida.documento}. Versión {elegida.version_etiqueta}. Sección {elegida.seccion}."
            if config is None or config.estado != "aprobada":
                return emitir("Guía pendiente de validación", [], auditoria)
            mismas = [item for item in candidatos_guia(session, centro_id, codigo, numero) if item["estado_guia"] == "aprobada"]
            if len(mismas) > 1:
                return emitir("Guía pendiente de validación", [], auditoria + " Hay más de una guía vigente.")
            filas = session.scalars(select(CaratulaProcedimiento).where(
                CaratulaProcedimiento.config_id == config.id,
                CaratulaProcedimiento.fuente == "drive",
            ).order_by(CaratulaProcedimiento.orden)).all()
            return emitir("", [fila.nombre for fila in filas], auditoria)
        operativas = _operativas(session, centro_id, original or codigo, numero)
        if len({_firma_procedimientos(guia) for guia in operativas}) == 1 and operativas:
            operativas = operativas[:1]
        semanas = [marca[1] for marca in _marcas_explicitas(visita) if marca[0] == "semana"]
        temporal = _seccion_temporal(session, centro_id, codigo, visita) if semanas or _marcas_explicitas(visita) else None

        def _semana_en_guia(guia: GuiaDrive) -> bool:
            titulo = _titulo_guia(guia)
            return any(re.search(rf"\b(?:semana|week|w)\s*{numero_semana}\b", titulo, re.IGNORECASE) for numero_semana in semanas)

        if semanas:
            semana_en_alguna = any(_semana_en_guia(guia) for guia in operativas)
            # Una sola sección que ya cubre visita y semana: otra visita con la misma semana no la vuelve ambigua.
            cubierta_unica = len(operativas) == 1 and semana_en_alguna
            if not cubierta_unica:
                if isinstance(temporal, str):
                    return emitir(
                        "Falta confirmar la visita",
                        [],
                        f"Falta confirmar: Calendar indica {numero} y Semana {semanas[0]}. {temporal}",
                    )
                if isinstance(temporal, list) and temporal:
                    firmas_visita = {_firma_procedimientos(guia) for guia in operativas}
                    if not firmas_visita or any(_firma_procedimientos(item) not in firmas_visita for item in temporal):
                        return emitir(
                            "Falta confirmar la visita",
                            [],
                            f"Falta confirmar: Calendar indica {numero} y Semana {semanas[0]}. La semana y la visita apuntan a secciones distintas.",
                        )
                if operativas and not semana_en_alguna and (temporal is None or temporal == []):
                    return emitir(
                        "Falta confirmar la visita",
                        [],
                        f"Falta confirmar: Calendar indica {numero} y Semana {semanas[0]}.",
                    )
        if len(operativas) > 1:
            secciones = "; ".join(guia.seccion for guia in operativas[:8])
            return emitir("Varios documentos posibles", [], f"Hay secciones con procedimientos distintos: {secciones}.")
        if len(operativas) == 1:
            cubierta_unica = bool(semanas) and _semana_en_guia(operativas[0])
            if isinstance(temporal, str) and not cubierta_unica:
                motivo = temporal if temporal.startswith("Falta confirmar") else "Varios documentos posibles"
                return emitir(motivo, [], temporal)
            if (
                isinstance(temporal, list)
                and temporal
                and any(_firma_procedimientos(item) != _firma_procedimientos(operativas[0]) for item in temporal)
                and not cubierta_unica
            ):
                return emitir("Varios documentos posibles", [], "La semana, el día o el mes de Calendar apuntan a secciones distintas.")
            origen = operativas[0]
            return emitir("", origen.procedimientos, f"Cargado desde Drive. Sección {origen.seccion}.", _cargado(origen))
        if not operativas:
            ambiguos = _etiquetas_ambiguas(session, centro_id, codigo)
            if ambiguos:
                return emitir("Protocolo sin vincular", [], ambiguos)
    if not numero:
        if _archivo_confirmado(original):
            return emitir("Falta confirmar la visita", [], "Falta confirmar la visita.")
        if re.search(r"\blaboratorio\b", visita or "", re.IGNORECASE):
            return emitir("Falta confirmar la visita", [], "La cita dice Laboratorio y no tiene una visita numerada.")
        return emitir("Visita sin guía en Drive", [], "La visita no tiene un número V explícito.")
    candidatas = candidatos_guia(session, centro_id, codigo, numero)
    if not candidatas:
        if any(guia.codigo_protocolo.strip().casefold() == codigo.casefold() for guia in session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.operativa.is_(True))).all()):
            return emitir("Visita sin guía en Drive", [], f"El archivo de {codigo} no tiene una sección para {numero}.")
        protocolos = session.scalars(select(Protocolo).where(Protocolo.centro_id == centro_id)).all()
        if any(protocolo_respaldado(session, centro_id, codigo, item.id) for item in protocolos):
            return emitir("Visita sin guía en Drive", [], f"No hay guía de Drive para {codigo} {numero}.")
        return emitir("Protocolo sin vincular", [], "Protocolo sin vincular. No coincide el código, un alias confirmado ni el documento.")
    if len([item for item in candidatas if item["estado_guia"] == "aprobada"]) > 1:
        return emitir("Guía pendiente de validación", [], "Hay más de una guía vigente. La SC tiene que elegir una.")
    guia = candidatas[0]
    auditoria = f"Documento {guia['documento']}. Versión {guia['version']}. Sección {guia['seccion']}. Enlace {guia.get('enlace', '')}. Modificado {guia.get('modificado', '')}."
    if str(guia["config_id"]).startswith("drive-"):
        origen = session.get(GuiaDrive, int(str(guia["config_id"]).split("-", 1)[1]))
        if origen is None or origen.estado != "aprobada":
            return emitir("Guía pendiente de validación", [], auditoria)
        return emitir("", origen.procedimientos, auditoria, None)
    if guia["estado_guia"] != "aprobada":
        return emitir("Guía pendiente de validación", [], auditoria)
    config = session.get(CaratulaConfig, guia["config_id"])
    filas = session.scalars(select(CaratulaProcedimiento).where(
        CaratulaProcedimiento.config_id == config.id,
        CaratulaProcedimiento.fuente == "drive",
    ).order_by(CaratulaProcedimiento.orden)).all() if config else []
    return emitir("", [fila.nombre for fila in filas], auditoria)


def _recorte_por_visita(nombres: list[str], visita: str) -> list[str]:
    """Otra sección del mismo documento, como V801 o ED, no entra si la cita no la nombra."""
    pedidas = {f"V{int(numero)}" for numero in re.findall(r"\b(?:visita|v)\s*(\d+)[a-z]?\b", visita or "", re.IGNORECASE)}
    if re.search(r"\bED\b", visita or "", re.IGNORECASE):
        pedidas.add("ED")
    salida = []
    for nombre in nombres:
        marca = re.match(r"^(V\d+|ED)\b", nombre.strip(), re.IGNORECASE)
        if marca:
            token = marca.group(1).upper()
            if token.startswith("V") and token[1:].isdigit():
                token = f"V{int(token[1:])}"
            if token not in pedidas:
                break
        salida.append(nombre)
    return salida


EASI_1378_0020_REF = "Protocolo 1378-0020 · Enmienda 4.0 (08/10/2025) · §5.2.5.1"
EASI_1378_0020_LOCAL = (
    "Cortisol local: dentro de las 4 horas posteriores al despertar, cuando sea posible. "
    f"El cortisol central sigue incluido en el laboratorio de seguridad. [{EASI_1378_0020_REF}]"
)
EASI_1378_0020_CENTRAL = (
    f"Cortisol sérico incluido en el laboratorio central de seguridad [{EASI_1378_0020_REF}]"
)


def _es_easi_1378_0020(codigo: str) -> bool:
    """Solo EASi-HF Conservado 1378-0020 (EASI 0020 / EASI-BIPI 0020). No 0018/0023/0041."""
    crudo = (codigo or "").strip()
    plano = re.sub(r"[^a-z0-9]+", " ", crudo.casefold())
    if re.search(r"\b(0018|0023|0041)\b", plano):
        return False
    if re.search(r"\b1378\s*0020\b", plano):
        return True
    canon = _codigo_catalogo(crudo).casefold()
    return "easi" in canon and "0020" in canon and not re.search(r"\b(0018|0023|0041)\b", canon)


def _es_prueba_cortisol_horario_fijo(texto: str) -> bool:
    bajo = (texto or "").casefold()
    if "cortisol" not in bajo:
        return False
    return bool(re.search(r"antes\s+de\s+las\s*0?9|0?9\s*:\s*00|0?9\s*hs\b|prueba\s+de\s+cortisol", bajo))


def _es_linea_labo_esquema(texto: str) -> bool:
    return bool(re.match(r"^\s*labo\b", texto or "", re.IGNORECASE))


def _ajustar_nombres_cortisol_easi_0020(codigo: str, visita: str, nombres: list[str]) -> list[str]:
    """Enmienda 4.0 §5.2.5.1: V3/V4 cortisol local+central; V6/V10 cortisol solo en lab central."""
    if not _es_easi_1378_0020(codigo):
        return nombres
    numero = numero_visita(visita)
    if numero in {"V3", "V4"}:
        salida = []
        reemplazada = False
        for nombre in nombres:
            if _es_prueba_cortisol_horario_fijo(nombre):
                if not reemplazada:
                    salida.append(EASI_1378_0020_LOCAL)
                    reemplazada = True
                continue
            salida.append(nombre)
        if not reemplazada:
            salida.append(EASI_1378_0020_LOCAL)
        return salida
    if numero in {"V6", "V10"}:
        salida = []
        lab_ajustado = False
        for nombre in nombres:
            if _es_prueba_cortisol_horario_fijo(nombre):
                continue
            if _es_linea_labo_esquema(nombre) and not lab_ajustado:
                if EASI_1378_0020_CENTRAL.casefold() in nombre.casefold():
                    salida.append(nombre)
                else:
                    salida.append(f"{nombre.rstrip(' .;')} · {EASI_1378_0020_CENTRAL}")
                lab_ajustado = True
                continue
            salida.append(nombre)
        if not lab_ajustado:
            salida.append(f"LABO · {EASI_1378_0020_CENTRAL}")
        return salida
    return nombres


def _guia(motivo: str, procedimientos: list, auditoria: str, cargado: dict | None = None, visita: str = "", codigo: str = "") -> dict:
    crudos = []
    for item in procedimientos or []:
        if isinstance(item, dict):
            if item.get("tipo") in {"nota", "alcance"}:
                continue
            crudos.append((item.get("nombre") or "", item.get("condicion") or ""))
        else:
            crudos.append((str(item), ""))
    nombres = _recorte_por_visita([nombre for nombre, _condicion in crudos], visita) if visita else [nombre for nombre, _condicion in crudos]
    items = [{"nombre": nombre, "condicion": condicion} for nombre, condicion in crudos[: len(nombres)]]
    nombres = _ajustar_nombres_cortisol_easi_0020(codigo, visita, [item["nombre"] for item in items])
    por_nombre = {item["nombre"]: item["condicion"] for item in items}
    items = [{"nombre": nombre, "condicion": por_nombre.get(nombre, "")} for nombre in nombres]
    return {"motivo": motivo, "procedimientos": [item["nombre"] for item in items], "items": items, "auditoria": auditoria, "cargado": cargado}


def orden_visita(visita: str) -> tuple[int, str]:
    numero = numero_visita(visita)
    return (int(numero[1:]) if numero else 10**9, visita.casefold())


def agrupar_jornada(visitas: list[dict]) -> list[dict]:
    """Médico, luego protocolo, luego número de visita. No usa el horario de Calendar."""
    ordenadas = sorted(visitas, key=lambda visita: (visita["medico"].casefold(), visita["protocolo"].casefold(), orden_visita(visita["visita"]), visita["participante"]))
    grupos = []
    for visita in ordenadas:
        medico = next((grupo for grupo in grupos if grupo["medico"] == visita["medico"]), None)
        if medico is None:
            medico = {"medico": visita["medico"], "protocolos": []}
            grupos.append(medico)
        protocolo = next((item for item in medico["protocolos"] if item["protocolo"] == visita["protocolo"]), None)
        if protocolo is None:
            protocolo = {"protocolo": visita["protocolo"], "visitas": []}
            medico["protocolos"].append(protocolo)
        protocolo["visitas"].append(visita)
    return grupos


def puede_administrar(session: Session, centro_id: int, usuario_id: int) -> bool:
    return bool(roles_de(session, centro_id, usuario_id) & ROLES)


def crear_configuracion(session: Session, centro_id: int, alias: str, matriz_version_id: int, filas: list[dict]) -> CaratulaConfig:
    version = session.get(MatrizVersion, matriz_version_id)
    if version is None:
        raise ValueError("la versión de matriz no existe")
    protocolo_id = version.matriz.protocolo_id
    if not filas:
        raise ValueError("la configuración no tiene procedimientos")
    config = CaratulaConfig(
        centro_id=centro_id,
        protocolo_id=protocolo_id,
        matriz_version_id=version.id,
        alias=alias.strip(),
        estado="borrador",
        creado_en=datetime.now(timezone.utc),
    )
    session.add(config)
    session.flush()
    for indice, fila in enumerate(filas, start=1):
        formulario_id = fila.get("formulario_id")
        formulario = session.get(Formulario, int(formulario_id)) if formulario_id is not None else None
        if formulario_id is not None and (formulario is None or formulario.matriz_version_id != version.id):
            raise ValueError("el formulario no pertenece a esa versión de matriz")
        campo_id = fila.get("campo_id")
        if campo_id is not None:
            campo = session.get(Campo, int(campo_id))
            if formulario is None or campo is None or campo.formulario_id != formulario.id:
                raise ValueError("el campo no pertenece a ese formulario")
        nombre = (fila.get("nombre") or "").strip() or (formulario.titulo if formulario is not None else "")
        if not nombre:
            raise ValueError("el procedimiento no tiene nombre")
        session.add(CaratulaProcedimiento(
            centro_id=centro_id,
            config_id=config.id,
            orden=int(fila.get("orden") or indice),
            formulario_id=formulario.id if formulario is not None else None,
            campo_id=int(campo_id) if campo_id is not None else None,
            nombre=nombre,
            fuente=fila.get("fuente") or "drive",
            categoria=fila.get("categoria") or ("coincide" if formulario is not None else "operativo"),
            condicion=(fila.get("condicion") or "").strip().lower(),
            instrucciones=fila.get("instrucciones") or "",
        ))
    return config


def aprobar(session: Session, centro_id: int, config_id: int) -> CaratulaConfig:
    config = session.get(CaratulaConfig, config_id)
    if config is None or config.centro_id != centro_id:
        raise ValueError("la configuración no existe")
    config.estado = "aprobada"
    config.aprobada_en = datetime.now(timezone.utc)
    return config


def resolver(session: Session, centro_id: int, protocolo: str, participante: str, visita: str, identificador: str, modalidad: str) -> dict:
    faltantes = []
    vinculo = session.scalar(select(CaratulaVinculo).where(CaratulaVinculo.centro_id == centro_id, CaratulaVinculo.codigo_calendario == protocolo))
    if vinculo is None:
        faltantes.append("el protocolo del calendario no está vinculado a un protocolo de StudyFlow")
        return _respuesta(False, faltantes, None, [])
    versiones = session.scalars(select(MatrizVersion).join(MatrizVersion.matriz).where(MatrizVersion.matriz.has(protocolo_id=vinculo.protocolo_id))).all()
    if not versiones:
        faltantes.append("el protocolo no tiene matriz importada")
    if identificador != "alfanumerico" or not participante:
        faltantes.append("el participante no está confirmado")
    texto = (visita or "").strip().casefold()
    aprobadas = session.scalars(select(CaratulaConfig).where(
        CaratulaConfig.centro_id == centro_id,
        CaratulaConfig.protocolo_id == vinculo.protocolo_id,
        CaratulaConfig.estado == "aprobada",
    )).all()
    coincidencias = [item for item in aprobadas if item.alias.strip().casefold() == texto]
    if len(coincidencias) > 1:
        faltantes.append("la visita es ambigua: hay más de una configuración aprobada con ese alias")
    elif len(coincidencias) == 0:
        faltantes.append("no hay una configuración de carátula aprobada para esa visita")
    if faltantes:
        return _respuesta(False, faltantes, None, [])
    config = coincidencias[0]
    version = session.get(MatrizVersion, config.matriz_version_id)
    lineas = _lineas(session, config, modalidad)
    if not lineas:
        faltantes.append("ningún procedimiento de la configuración aplica a esta modalidad")
        return _respuesta(False, faltantes, version, [])
    return _respuesta(True, [], version, lineas, config)


def emitir(session: Session, centro_id: int, protocolo: str, participante: str, visita: str, identificador: str, modalidad: str, medico: str, fecha: str) -> CaratulaEmitida:
    resultado = resolver(session, centro_id, protocolo, participante, visita, identificador, modalidad)
    if not resultado["lista"]:
        raise ValueError("; ".join(resultado["faltantes"]))
    config = resultado["config"]
    version = resultado["version"]
    fila = CaratulaEmitida(
        centro_id=centro_id,
        config_id=config.id,
        matriz_version_id=version.id,
        version_etiqueta=f"{version.titulo} · versión {version.numero}",
        alias=config.alias,
        participante_codigo=participante,
        fecha=fecha,
        modalidad=modalidad,
        medico=medico,
        lineas=resultado["lineas"],
        emitida_en=datetime.now(timezone.utc),
    )
    session.add(fila)
    session.flush()
    return fila


def _lineas(session: Session, config: CaratulaConfig, modalidad: str) -> list[dict]:
    pedida = "telefonica" if "telef" in modalidad.casefold() else "presencial" if "presencial" in modalidad.casefold() else ""
    filas = session.scalars(select(CaratulaProcedimiento).where(CaratulaProcedimiento.config_id == config.id).order_by(CaratulaProcedimiento.orden)).all()
    lineas = []
    for fila in filas:
        if fila.condicion in {"presencial", "telefonica"} and pedida and fila.condicion != pedida:
            continue
        dato = ""
        if fila.campo_id is not None:
            campo = session.get(Campo, fila.campo_id)
            dato = campo.etiqueta if campo is not None else ""
        lineas.append({
            "orden": fila.orden,
            "procedimiento": fila.nombre,
            "condicion": fila.condicion,
            "instrucciones": fila.instrucciones,
            "dato_fuente": dato,
            "fuente": fila.fuente,
            "categoria": fila.categoria,
            "formulario_id": fila.formulario_id,
            "campo_id": fila.campo_id,
        })
    return lineas


def _respuesta(lista: bool, faltantes: list[str], version: MatrizVersion | None, lineas: list[dict], config: CaratulaConfig | None = None) -> dict:
    return {"lista": lista, "faltantes": faltantes, "version": version, "lineas": lineas, "config": config}


def publicar(resultado: dict) -> dict:
    version = resultado.get("version")
    return {
        "lista": resultado["lista"],
        "faltantes": resultado["faltantes"],
        "version": None if version is None else {"id": version.id, "numero": version.numero, "titulo": version.titulo},
        "lineas": resultado["lineas"],
    }


def protocolo_de(session: Session, protocolo_id: int) -> str:
    protocolo = session.get(Protocolo, protocolo_id)
    return protocolo.codigo if protocolo else ""
