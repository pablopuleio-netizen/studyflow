"""Importa solo estructura de protocolo y matrices. Rechaza datos de personas y de ejecución."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .catalog import CATALOGOS_SELECTOR, TIPOS_DE_CAMPO
from .models import (
    Campo,
    CatalogoItem,
    CatalogoSelector,
    Centro,
    CondicionDestino,
    CondicionGrupo,
    Etapa,
    Formulario,
    Importacion,
    MatrizVersion,
    MatrizVisita,
    PlantillaReutilizable,
    Protocolo,
    ProtocoloCentro,
    ReferenciaExterna,
)

CLAVES_PROHIBIDAS = {
    "participant",
    "participants",
    "paciente",
    "pacientes",
    "patient",
    "patients",
    "visittracking",
    "visitaejecutada",
    "visitas_ejecutadas",
    "respuesta",
    "respuestas",
    "evolucion",
    "evoluciones",
    "evolution",
    "evolutions",
    "adjunto",
    "adjuntos",
    "attachment",
    "attachments",
    "practitioneruserid",
    "medicalrecordnumber",
    "patientfullname",
}

FALTANTES_SI_NO_HAY_FORMULARIOS = (
    "definiciones de formularios y campos: no vinieron en el archivo de origen",
    "UUID, etiquetas y condiciones de V1 versión 5: no están guardados en StudyFlow",
    "ítems de los catálogos RoutesOfAdministration, Units, Frequencies, Intensity, Actions y RelationWithDrugs",
    "plantillas reutilizables: son otra entidad y no se copian como formularios de la hoja",
    "procedimientos previstos de la carátula",
)


class ImportacionRechazada(ValueError):
    pass


def _prohibidas(valor, camino: str = "") -> list[str]:
    halladas = []
    if isinstance(valor, dict):
        for clave, contenido in valor.items():
            if str(clave).lower() in CLAVES_PROHIBIDAS:
                halladas.append(f"{camino}{clave}")
            halladas.extend(_prohibidas(contenido, f"{camino}{clave}."))
    elif isinstance(valor, list):
        for indice, item in enumerate(valor):
            halladas.extend(_prohibidas(item, f"{camino}[{indice}]."))
    return halladas


def importar_estructura(session: Session, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ImportacionRechazada("la estructura tiene que ser un objeto")
    prohibidas = _prohibidas(payload)
    if prohibidas:
        raise ImportacionRechazada("la importación no acepta datos de personas ni de visitas ejecutadas: " + ", ".join(prohibidas))
    protocolo_in = payload.get("protocolo") or {}
    codigo = protocolo_in.get("codigo")
    titulo = protocolo_in.get("titulo")
    if not codigo or not titulo:
        raise ImportacionRechazada("faltan codigo y titulo del protocolo")
    ahora = datetime.now(timezone.utc)
    centro_in = payload.get("centro") or (payload.get("centros") or [None])[0]
    if not centro_in or not centro_in.get("codigo"):
        raise ImportacionRechazada("la importación tiene que indicar el centro")
    for otro in payload.get("centros") or []:
        if otro.get("codigo") != centro_in["codigo"]:
            raise ImportacionRechazada("un protocolo no se comparte entre centros")
    centro = session.scalar(select(Centro).where(Centro.codigo == centro_in["codigo"]))
    if centro is None:
        centro = Centro(codigo=centro_in["codigo"], nombre=centro_in.get("nombre") or centro_in["codigo"], creado_en=ahora)
        session.add(centro)
        session.flush()
    protocolo = session.scalar(select(Protocolo).where(Protocolo.centro_id == centro.id, Protocolo.codigo == codigo))
    if protocolo is None:
        protocolo = Protocolo(
            centro_id=centro.id,
            codigo=codigo,
            titulo=titulo,
            titulo_completo=protocolo_in.get("titulo_completo"),
            fase=protocolo_in.get("fase"),
            estado=protocolo_in.get("estado") or "borrador",
            referencia_origen=None if protocolo_in.get("referencia_origen") is None else str(protocolo_in["referencia_origen"]),
            creado_en=ahora,
        )
        session.add(protocolo)
        session.flush()
        _registrar_referencia(session, centro.id, "protocolo", protocolo.id, protocolo.referencia_origen, ahora)
    numero = str((payload.get("centros") or [{"numero_de_centro": ""}])[0].get("numero_de_centro") or centro_in.get("numero_de_centro") or "")
    enlace = session.scalar(select(ProtocoloCentro).where(ProtocoloCentro.protocolo_id == protocolo.id, ProtocoloCentro.centro_id == centro.id))
    if enlace is None:
        enlace = ProtocoloCentro(
            protocolo_id=protocolo.id,
            centro_id=centro.id,
            numero_de_centro=numero,
            estado="activo",
            creado_en=ahora,
        )
        session.add(enlace)
        session.flush()
    centros = [enlace.id]
    matrices = []
    omitidas = []
    for hoja in payload.get("matrices") or []:
        matriz = session.scalar(
            select(MatrizVisita).where(MatrizVisita.protocolo_id == protocolo.id, MatrizVisita.codigo_logico == int(hoja["codigo_logico"]))
        )
        if matriz is None:
            matriz = MatrizVisita(protocolo_id=protocolo.id, codigo_logico=int(hoja["codigo_logico"]), orden=int(hoja["orden"]), creado_en=ahora)
            session.add(matriz)
            session.flush()
            _registrar_referencia(session, centro.id, "matriz_visita", matriz.id, str(matriz.codigo_logico), ahora)
        creadas = []
        for version in hoja.get("versiones") or []:
            etapa = session.scalar(select(Etapa).where(Etapa.codigo == version["etapa"]))
            if etapa is None:
                raise ImportacionRechazada(f"etapa desconocida: {version['etapa']}")
            existe = session.scalar(
                select(MatrizVersion).where(MatrizVersion.matriz_visita_id == matriz.id, MatrizVersion.numero == int(version["numero"]))
            )
            if existe is not None:
                omitidas.append({"matriz": matriz.codigo_logico, "numero": existe.numero, "motivo": "la versión ya existe y no se modifica"})
                continue
            estado_pedido = version.get("estado") or "historica"
            fila = MatrizVersion(
                matriz_visita_id=matriz.id,
                numero=int(version["numero"]),
                estado="borrador",
                titulo=version["titulo"],
                etapa_id=etapa.id,
                orden=int(version.get("orden") or hoja["orden"]),
                tipo_de_visita=version.get("tipo_de_visita") or "presencial",
                es_basal=bool(version.get("es_basal") or False),
                offset_cantidad=int(version["offset_cantidad"]),
                offset_unidad=version["offset_unidad"],
                offset_desde=version.get("offset_desde"),
                ventana_menos=int(version.get("ventana_menos") or 0),
                ventana_mas=int(version.get("ventana_mas") or 0),
                notas=version.get("notas") or "",
                referencia_origen=None if version.get("referencia_origen") is None else str(version["referencia_origen"]),
                creado_en=ahora,
            )
            session.add(fila)
            session.flush()
            _registrar_referencia(session, centro.id, "matriz_version", fila.id, fila.referencia_origen, ahora)
            _cargar_formularios(session, centro.id, fila, version.get("formularios") or [], ahora)
            if estado_pedido != "borrador":
                fila.estado = estado_pedido
                session.flush()
            creadas.append(fila.id)
        matrices.append({"codigo_logico": matriz.codigo_logico, "versiones": creadas})
    for plantilla in payload.get("plantillas_reutilizables") or []:
        session.add(
            PlantillaReutilizable(
                protocolo_id=protocolo.id,
                titulo=plantilla["titulo"],
                tipo=plantilla.get("tipo") or "",
                referencia_origen=None if plantilla.get("referencia_origen") is None else str(plantilla["referencia_origen"]),
            )
        )
    _cargar_catalogos(session, payload.get("catalogos") or [])
    session.add(
        Importacion(
            centro_id=centro.id,
            sistema="alpha",
            estado="registrada",
            iniciada_en=ahora,
            finalizada_en=ahora,
            resumen={"protocolo_id": protocolo.id, "matrices": len(matrices)},
        )
    )
    session.flush()
    hubo_formularios = any((version.get("formularios") for hoja in payload.get("matrices") or [] for version in hoja.get("versiones") or []))
    return {
        "protocolo_id": protocolo.id,
        "centros": centros,
        "matrices": matrices,
        "omitidos": omitidas,
        "referencias_rotas": session.info.get("referencias_rotas", []),
        "campos_duplicados": session.info.get("campos_duplicados", []),
        "faltantes": [] if hubo_formularios else list(FALTANTES_SI_NO_HAY_FORMULARIOS),
    }


def _registrar_referencia(session: Session, centro_id: int, tipo: str, entidad_id: int, id_externo: str | None, ahora: datetime) -> None:
    if not id_externo:
        return
    existe = session.scalar(
        select(ReferenciaExterna).where(
            ReferenciaExterna.centro_id == centro_id,
            ReferenciaExterna.sistema == "alpha",
            ReferenciaExterna.tipo == tipo,
            ReferenciaExterna.id_externo == id_externo,
        )
    )
    if existe is None:
        session.add(
            ReferenciaExterna(
                centro_id=centro_id,
                sistema="alpha",
                tipo=tipo,
                id_externo=id_externo,
                entidad=tipo,
                entidad_id=entidad_id,
                creado_en=ahora,
            )
        )


def _cargar_catalogos(session: Session, catalogos: list) -> None:
    for item in catalogos:
        if item["codigo"] not in CATALOGOS_SELECTOR:
            raise ImportacionRechazada(f"catálogo no reconocido: {item['codigo']}")
        catalogo = session.scalar(select(CatalogoSelector).where(CatalogoSelector.codigo == item["codigo"]))
        if catalogo is None:
            raise ImportacionRechazada(f"catálogo no está dado de alta: {item['codigo']}")
        for opcion in item.get("items") or []:
            existe = session.scalar(
                select(CatalogoItem).where(CatalogoItem.catalogo_id == catalogo.id, CatalogoItem.codigo == str(opcion["codigo"]))
            )
            if existe is None:
                session.add(CatalogoItem(catalogo_id=catalogo.id, codigo=str(opcion["codigo"]), titulo=opcion["titulo"]))


def _cargar_formularios(session: Session, centro_id: int, version: MatrizVersion, formularios: list, ahora: datetime) -> None:
    for formulario in formularios:
        fila = Formulario(
            matriz_version_id=version.id,
            orden=int(formulario["orden"]),
            titulo=formulario["titulo"],
            tipo=formulario.get("tipo") or "",
            referencia_origen=None if formulario.get("referencia_origen") is None else str(formulario["referencia_origen"]),
            creado_en=ahora,
        )
        session.add(fila)
        session.flush()
        _registrar_referencia(session, centro_id, "formulario", fila.id, fila.referencia_origen, ahora)
        claves: dict[str, Campo] = {}
        pendientes: list[tuple[Campo, list]] = []
        for campo in formulario.get("campos") or []:
            _cargar_campo(session, fila, None, campo, claves, pendientes)
        for origen, destinos in pendientes:
            if not destinos:
                continue
            grupo = CondicionGrupo(campo_origen_id=origen.id, combinador="and", efecto="ocultar", operador="es_no")
            session.add(grupo)
            session.flush()
            for destino in destinos:
                campo_destino = claves.get(destino)
                if campo_destino is None:
                    session.info.setdefault("referencias_rotas", []).append(destino)
                    continue
                session.add(CondicionDestino(grupo_id=grupo.id, campo_destino_id=campo_destino.id))


def _cargar_campo(session: Session, formulario: Formulario, padre: Campo | None, datos: dict, claves: dict, pendientes: list) -> None:
    if datos.get("value") not in (None, ""):
        raise ImportacionRechazada("un campo de definición no puede traer un valor respondido")
    clave = datos.get("clave_estable") or datos.get("id")
    if clave and str(clave) in claves:
        session.info.setdefault("campos_duplicados", []).append(str(clave))
        return
    if not clave and padre is None:
        raise ImportacionRechazada("cada campo de primer nivel necesita su UUID")
    tipo = datos.get("tipo") or datos.get("_t")
    if tipo not in TIPOS_DE_CAMPO:
        raise ImportacionRechazada(f"tipo de campo no soportado: {tipo}")
    if datos.get("catalogo") and datos["catalogo"] not in CATALOGOS_SELECTOR:
        raise ImportacionRechazada(f"catálogo no reconocido: {datos['catalogo']}")
    campo = Campo(
        formulario_id=formulario.id,
        campo_padre_id=None if padre is None else padre.id,
        clave_estable=None if not clave else str(clave),
        tipo=tipo,
        etiqueta=datos.get("etiqueta") or "",
        nombre=datos.get("nombre") or "",
        orden=int(datos["orden"]),
        obligatorio=bool(datos.get("obligatorio") or False),
        opciones=datos.get("opciones"),
        placeholder=datos.get("placeholder") or "",
        nota=datos.get("nota") or "",
        sync_to=datos.get("sync_to") or "",
        components_type=datos.get("components_type"),
        snomed_expression=datos.get("snomed_expression"),
        catalogo_codigo=datos.get("catalogo"),
    )
    session.add(campo)
    session.flush()
    if campo.clave_estable:
        claves[campo.clave_estable] = campo
    pendientes.append((campo, list(datos.get("oculta_si_no") or [])))
    for hijo in datos.get("campos") or []:
        _cargar_campo(session, formulario, campo, hijo, claves, pendientes)
