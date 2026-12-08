import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ExtraccionCorrida, ExtraccionDocumento
from .paquete import clave_externa, clasificar, validar_paquete


def huella_documentos(filas: list[tuple[str, str | None, dict]]) -> str:
    """Huella estable del contenido (orden independiente)."""
    piezas = [
        {
            "tipo": tipo,
            "clave": clave or "",
            "payload": payload,
        }
        for tipo, clave, payload in filas
    ]
    piezas.sort(key=lambda item: (item["tipo"], item["clave"], json.dumps(item["payload"], sort_keys=True, default=str)))
    crudo = json.dumps(piezas, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(crudo.encode("utf-8")).hexdigest()


def _respuesta_corrida(corrida: ExtraccionCorrida, *, reutilizada: bool) -> dict:
    return {
        "id": corrida.id,
        "protocolo_alpha_id": corrida.protocolo_alpha_id,
        "codigo_protocolo": corrida.codigo_protocolo,
        "centro_alpha": corrida.centro_alpha,
        "capturado_en": corrida.capturado_en.isoformat() if corrida.capturado_en else None,
        "estado": corrida.estado,
        "resumen": corrida.resumen,
        "reutilizada": reutilizada,
    }


def guardar_estructura(
    session: Session,
    payload: dict,
    *,
    usuario_studyflow_id: int | None,
    origen: str = "extension",
) -> dict:
    piezas, resumen, (protocolo_id, codigo, centro) = validar_paquete(payload)
    preparadas = []
    for pieza in piezas:
        tipo = clasificar(pieza)
        preparadas.append((tipo, clave_externa(tipo, pieza), pieza))
    huella = huella_documentos(preparadas)

    previa = session.scalar(
        select(ExtraccionCorrida)
        .where(ExtraccionCorrida.protocolo_alpha_id == protocolo_id)
        .order_by(ExtraccionCorrida.capturado_en.desc(), ExtraccionCorrida.id.desc())
        .limit(1)
    )
    if previa is not None:
        docs = session.scalars(
            select(ExtraccionDocumento).where(ExtraccionDocumento.corrida_id == previa.id)
        ).all()
        huella_previa = huella_documentos([(doc.tipo, doc.clave_externa, doc.payload or {}) for doc in docs])
        if huella == huella_previa:
            return _respuesta_corrida(previa, reutilizada=True)

    ahora = datetime.now(timezone.utc)
    corrida = ExtraccionCorrida(
        protocolo_alpha_id=protocolo_id,
        codigo_protocolo=codigo,
        centro_alpha=centro,
        origen=origen or "extension",
        capturado_en=ahora,
        usuario_studyflow_id=usuario_studyflow_id,
        estado="ok",
        resumen=resumen,
        error=None,
    )
    session.add(corrida)
    session.flush()
    for tipo, clave, pieza in preparadas:
        session.add(
            ExtraccionDocumento(
                corrida_id=corrida.id,
                tipo=tipo,
                clave_externa=clave,
                payload=pieza,
            )
        )
    session.flush()
    return _respuesta_corrida(corrida, reutilizada=False)


def listar_corridas(session: Session, protocolo: str | None = None) -> list[dict]:
    consulta = select(ExtraccionCorrida).order_by(ExtraccionCorrida.capturado_en.desc())
    if protocolo:
        texto = protocolo.strip()
        if texto.isdigit():
            consulta = consulta.where(ExtraccionCorrida.protocolo_alpha_id == int(texto))
        else:
            consulta = consulta.where(ExtraccionCorrida.codigo_protocolo == texto)
    filas = session.scalars(consulta.limit(100)).all()
    return [
        {
            "id": fila.id,
            "protocolo_alpha_id": fila.protocolo_alpha_id,
            "codigo_protocolo": fila.codigo_protocolo,
            "centro_alpha": fila.centro_alpha,
            "origen": fila.origen,
            "capturado_en": fila.capturado_en.isoformat() if fila.capturado_en else None,
            "usuario_studyflow_id": fila.usuario_studyflow_id,
            "estado": fila.estado,
            "resumen": fila.resumen or {},
            "error": fila.error,
        }
        for fila in filas
    ]


def detalle_corrida(session: Session, corrida_id: int) -> dict | None:
    fila = session.get(ExtraccionCorrida, corrida_id)
    if fila is None:
        return None
    docs = session.scalars(select(ExtraccionDocumento).where(ExtraccionDocumento.corrida_id == fila.id)).all()
    return {
        "id": fila.id,
        "protocolo_alpha_id": fila.protocolo_alpha_id,
        "codigo_protocolo": fila.codigo_protocolo,
        "centro_alpha": fila.centro_alpha,
        "origen": fila.origen,
        "capturado_en": fila.capturado_en.isoformat() if fila.capturado_en else None,
        "usuario_studyflow_id": fila.usuario_studyflow_id,
        "estado": fila.estado,
        "resumen": fila.resumen or {},
        "error": fila.error,
        "documentos": [
            {
                "id": doc.id,
                "tipo": doc.tipo,
                "clave_externa": doc.clave_externa,
            }
            for doc in docs
        ],
    }


def descargar_corrida(session: Session, corrida_id: int) -> dict | None:
    fila = session.get(ExtraccionCorrida, corrida_id)
    if fila is None:
        return None
    docs = session.scalars(select(ExtraccionDocumento).where(ExtraccionDocumento.corrida_id == fila.id)).all()
    return {"documentos": [doc.payload for doc in docs]}
