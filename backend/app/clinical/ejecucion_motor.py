"""Ejecución de una visita sobre una copia de la definición. No lee Alpha."""

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    Adjunto,
    Campo,
    CondicionDestino,
    CondicionGrupo,
    EventoAuditoria,
    Evolucion,
    FilaRepetible,
    Formulario,
    MatrizVersion,
    MatrizVisita,
    Participante,
    Protocolo,
    Respuesta,
    VisitaEjecucion,
)

TIPOS_VALOR = {
    "IntegerField": int,
    "DecimalField": (int, float),
    "BooleanField": bool,
    "YesNoField": bool,
    "DateField": str,
    "TimeField": str,
    "SingleLineField": str,
    "MultiLineField": str,
    "TextField": str,
    "RadioField": str,
    "SelectField": str,
    "SelectAsyncField": str,
    "FileUploadField": str,
    "SnomedField": str,
}


def es_no(valor) -> bool:
    return valor is False or valor in ("no", "No", "NO")


def campos_visibles(definicion: dict, valores: dict) -> set[str]:
    ocultos = set()
    for formulario in definicion.get("formularios") or []:
        claves = {campo["clave"] for campo in formulario.get("campos") or []}
        for condicion in formulario.get("condiciones") or []:
            if condicion["origen"] not in claves:
                continue
            if es_no(valores.get(condicion["origen"])):
                for destino in condicion["destinos"]:
                    if destino in claves:
                        ocultos.add(destino)
    return {campo["clave"] for formulario in definicion.get("formularios") or [] for campo in _planos(formulario.get("campos") or [])} - ocultos


def _planos(campos: list) -> list[dict]:
    salida = []
    for campo in campos:
        salida.append(campo)
        salida.extend(_planos(campo.get("campos") or []))
    return salida


def validar_filas(definicion: dict, guardadas) -> list[str]:
    errores = []
    por_fila: dict[tuple[str, int], object] = {}
    for item in guardadas:
        por_fila[(item.clave_estable, item.fila)] = item.valor
    for formulario in definicion.get("formularios") or []:
        for campo in formulario.get("campos") or []:
            if campo.get("tipo") != "ArrayField":
                continue
            ordenes = {fila for (clave, fila) in por_fila if clave == campo["clave"] or any(hijo["clave"] == clave for hijo in campo.get("campos") or [])}
            ordenes.discard(0)
            for orden in ordenes:
                for hijo in campo.get("campos") or []:
                    if not hijo.get("obligatorio") or hijo["tipo"] in ("DividerField", "TextField"):
                        continue
                    if por_fila.get((hijo["clave"], orden)) in (None, ""):
                        errores.append(f"{hijo['clave']}:{orden}")
    return errores


def validar_cierre(definicion: dict, valores: dict) -> list[str]:
    visibles = campos_visibles(definicion, valores)
    errores = []
    for campo in _planos([c for f in definicion.get("formularios") or [] for c in f.get("campos") or []]):
        if campo["clave"] not in visibles or not campo.get("obligatorio"):
            continue
        if campo["tipo"] in ("DividerField", "TextField", "BMIField", "ArrayField"):
            continue
        if campo.get("campos"):
            continue
        if valores.get(campo["clave"]) in (None, ""):
            errores.append(campo["clave"])
    return errores


def validar_tipo(campo: dict, valor) -> None:
    if valor in (None, ""):
        return
    esperado = TIPOS_VALOR.get(campo["tipo"])
    if esperado and not isinstance(valor, esperado):
        raise HTTPException(status_code=422, detail=f"tipo inválido para {campo['clave']}")


def copiar_definicion(session: Session, version_id: int) -> dict:
    formularios = session.scalars(select(Formulario).where(Formulario.matriz_version_id == version_id).order_by(Formulario.orden)).all()
    ids = [formulario.id for formulario in formularios]
    campos = session.scalars(select(Campo).where(Campo.formulario_id.in_(ids))).all() if ids else []
    campo_ids = [campo.id for campo in campos]
    grupos = session.scalars(select(CondicionGrupo).where(CondicionGrupo.campo_origen_id.in_(campo_ids))).all() if campo_ids else []
    grupo_ids = [grupo.id for grupo in grupos]
    destinos = session.scalars(select(CondicionDestino).where(CondicionDestino.grupo_id.in_(grupo_ids))).all() if grupo_ids else []
    por_id = {campo.id: campo for campo in campos}
    destinos_por_grupo: dict[int, list] = {}
    for destino in destinos:
        destinos_por_grupo.setdefault(destino.grupo_id, []).append(destino)
    grupos_por_campo: dict[int, list] = {}
    for grupo in grupos:
        grupos_por_campo.setdefault(grupo.campo_origen_id, []).append(grupo)
    campos_por_formulario: dict[int, list] = {}
    for campo in campos:
        campos_por_formulario.setdefault(campo.formulario_id, []).append(campo)
    salida = []
    for formulario in formularios:
        propios = campos_por_formulario.get(formulario.id, [])
        nodos = {}
        for campo in propios:
            clave = campo.clave_estable or f"orden-{campo.id}"
            nodos[campo.id] = {
                "clave": clave,
                "tipo": campo.tipo,
                "etiqueta": campo.etiqueta,
                "orden": campo.orden,
                "obligatorio": campo.obligatorio,
                "opciones": campo.opciones,
                "placeholder": campo.placeholder,
                "sync_to": campo.sync_to,
                "catalogo": campo.catalogo_codigo,
                "campos": [],
            }
        raices = []
        for campo in propios:
            nodo = nodos[campo.id]
            if campo.campo_padre_id and campo.campo_padre_id in nodos:
                nodos[campo.campo_padre_id]["campos"].append(nodo)
            else:
                raices.append(nodo)
        condiciones = []
        pendientes = []
        for campo in propios:
            for grupo in grupos_por_campo.get(campo.id, []):
                destinos_clave = []
                for destino in destinos_por_grupo.get(grupo.id, []):
                    referido = por_id.get(destino.campo_destino_id)
                    if referido and referido.clave_estable and referido.formulario_id == formulario.id:
                        destinos_clave.append(referido.clave_estable)
                    else:
                        pendientes.append(str(destino.campo_destino_id))
                if campo.clave_estable:
                    condiciones.append({"origen": campo.clave_estable, "destinos": destinos_clave})
        raices.sort(key=lambda item: item["orden"])
        for nodo in raices:
            nodo["campos"].sort(key=lambda item: item["orden"])
        salida.append({
            "orden": formulario.orden,
            "titulo": formulario.titulo,
            "campos": raices,
            "condiciones": condiciones,
            "pendientes": pendientes,
        })
    return {"formularios": salida}


def abrir_visita(session: Session, participante_id: int, matriz_version_id: int, usuario_id: int) -> VisitaEjecucion:
    participante = session.get(Participante, participante_id)
    version = session.get(MatrizVersion, matriz_version_id)
    if participante is None or version is None:
        raise HTTPException(status_code=404, detail="no se encontró el participante o la versión")
    hoja = session.get(MatrizVisita, version.matriz_visita_id)
    protocolo = session.get(Protocolo, hoja.protocolo_id)
    if protocolo.centro_id != participante.centro_id:
        raise HTTPException(status_code=403, detail="la versión pertenece a otro centro")
    ahora = datetime.now(timezone.utc)
    visita = VisitaEjecucion(
        centro_id=participante.centro_id,
        participante_id=participante.id,
        matriz_version_id=version.id,
        estado="borrador",
        definicion=copiar_definicion(session, version.id),
        creado_en=ahora,
        creado_por=usuario_id,
    )
    session.add(visita)
    session.flush()
    _auditar(session, visita, usuario_id, "apertura", None)
    return visita


def guardar_respuestas(session: Session, visita_id: int, usuario_id: int, respuestas: list[dict], filas: list[dict]) -> VisitaEjecucion:
    visita = session.get(VisitaEjecucion, visita_id)
    if visita is None:
        raise HTTPException(status_code=404, detail="visita no encontrada")
    if visita.estado != "borrador":
        raise HTTPException(status_code=409, detail="la visita ya no se puede modificar")
    indice = {campo["clave"]: campo for campo in _planos([c for f in visita.definicion.get("formularios") or [] for c in f.get("campos") or []])}
    ahora = datetime.now(timezone.utc)
    for item in respuestas:
        campo = indice.get(item["clave"])
        if campo is None:
            raise HTTPException(status_code=422, detail="la respuesta no pertenece a esta visita")
        validar_tipo(campo, item.get("valor"))
        fila = int(item.get("fila") or 0)
        actual = session.scalar(
            select(Respuesta).where(Respuesta.visita_id == visita.id, Respuesta.clave_estable == item["clave"], Respuesta.fila == fila)
        )
        antes = None if actual is None else actual.valor
        if actual is None:
            actual = Respuesta(
                centro_id=visita.centro_id,
                visita_id=visita.id,
                clave_estable=item["clave"],
                fila=fila,
                valor=item.get("valor"),
                modificado_en=ahora,
                modificado_por=usuario_id,
            )
            session.add(actual)
        else:
            actual.valor = item.get("valor")
            actual.modificado_en = ahora
            actual.modificado_por = usuario_id
        _auditar(session, visita, usuario_id, "respuesta", {"clave": item["clave"], "antes": antes, "despues": item.get("valor")})
    for item in filas:
        existe = session.scalar(
            select(FilaRepetible).where(
                FilaRepetible.visita_id == visita.id,
                FilaRepetible.clave_arreglo == item["clave"],
                FilaRepetible.orden == int(item["orden"]),
            )
        )
        if existe is None:
            session.add(FilaRepetible(centro_id=visita.centro_id, visita_id=visita.id, clave_arreglo=item["clave"], orden=int(item["orden"])))
    deseadas = {(item["clave"], int(item["orden"])) for item in filas}
    hijas = _hijas_de_arreglo(visita.definicion)
    for fila in session.scalars(select(FilaRepetible).where(FilaRepetible.visita_id == visita.id)).all():
        if (fila.clave_arreglo, fila.orden) not in deseadas:
            session.delete(fila)
    for respuesta in session.scalars(select(Respuesta).where(Respuesta.visita_id == visita.id, Respuesta.fila > 0)).all():
        padre = hijas.get(respuesta.clave_estable)
        if padre and (padre, respuesta.fila) not in deseadas:
            session.delete(respuesta)
    visita.modificado_en = ahora
    return visita


def _hijas_de_arreglo(definicion: dict) -> dict[str, str]:
    relacion = {}
    for formulario in definicion.get("formularios") or []:
        for campo in formulario.get("campos") or []:
            if campo.get("tipo") == "ArrayField":
                for hijo in campo.get("campos") or []:
                    relacion[hijo["clave"]] = campo["clave"]
    return relacion


def cerrar_visita(session: Session, visita_id: int, usuario_id: int) -> VisitaEjecucion:
    visita = session.get(VisitaEjecucion, visita_id)
    if visita is None:
        raise HTTPException(status_code=404, detail="visita no encontrada")
    if visita.estado != "borrador":
        raise HTTPException(status_code=409, detail="la visita ya está cerrada")
    guardadas = session.scalars(select(Respuesta).where(Respuesta.visita_id == visita.id)).all()
    valores = {item.clave_estable: item.valor for item in guardadas}
    faltan = validar_cierre(visita.definicion, valores)
    faltan.extend(validar_filas(visita.definicion, guardadas))
    if faltan:
        raise HTTPException(status_code=422, detail={"obligatorios": faltan})
    visita.estado = "completa"
    visita.modificado_en = datetime.now(timezone.utc)
    _auditar(session, visita, usuario_id, "cierre", None)
    return visita


def _auditar(session: Session, visita: VisitaEjecucion, usuario_id: int, accion: str, despues) -> None:
    session.add(
        EventoAuditoria(
            entidad="visita_ejecucion",
            entidad_id=str(visita.id or ""),
            accion=accion,
            ocurrido_en=datetime.now(timezone.utc),
            actor_id=usuario_id,
            centro_id=visita.centro_id,
            despues=despues,
        )
    )
