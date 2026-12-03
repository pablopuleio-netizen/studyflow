"""Estado de Drive. El consentimiento lo abre el navegador de la persona."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from .client import completar_autorizacion, enlace_de_consentimiento, estado

router = APIRouter(prefix="/api/drive", tags=["drive"])


@router.get("/status")
def status():
    return estado()


@router.post("/conectar")
def conectar_drive():
    try:
        return {"url": enlace_de_consentimiento()}
    except Exception as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/callback", response_class=HTMLResponse)
def callback(code: str = "", state: str = "", error: str = ""):
    if error:
        return HTMLResponse(f"<p>Google no autorizó Drive: {error}. Volvé a StudyFlow.</p>")
    try:
        completar_autorizacion(code, state)
    except Exception as fallo:
        return HTMLResponse(f"<p>No se pudo guardar la autorización de Drive: {fallo}. Volvé a StudyFlow.</p>", status_code=400)
    return HTMLResponse("<p>Drive quedó autorizado. Volvé a la pestaña de StudyFlow y recargá Carátulas.</p>")
