import os
from datetime import date

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .calendar.google_client import NOT_CONNECTED, CalendarNotConnected, default_client
from .alpha_raw.api import router as alpha_raw_router
from .clinical.atencion_api import router as clinical_atencion_router
from .clinical.auditoria_api import router as clinical_auditoria_router
from .clinical.auditoria_clinica_api import router as clinical_auditoria_clinica_router
from .clinical.calendar_write_api import router as clinical_calendar_write_router
from .clinical.caratula_api import router as clinical_caratula_router
from .cuenta_google.api import router as cuenta_google_router
from .clinical.ejecucion_api import router as clinical_ejecucion_router
from .clinical.estadisticas_api import router as clinical_estadisticas_router
from .clinical.historico_api import router as clinical_historico_router
from .clinical.sincronizacion_api import router as clinical_sincronizacion_router
from .clinical.laboratorio_api import router as clinical_laboratorio_router
from .clinical.laboratorio_historico_api import router as clinical_laboratorio_historico_router
from .clinical.llegada_api import router as clinical_llegada_router
from .clinical.sesion_api import router as sesion_router
from .clinical.matrices import router as clinical_matrices_router
from .clinical.status import router as clinical_status_router
from .drive import router as drive_router
from .models import CalendarSyncResponse, DayAgenda, Visit

app = FastAPI(title="CEMEDIC StudyFlow API", version="0.1.0")

origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
app.include_router(sesion_router)
app.include_router(alpha_raw_router)
app.include_router(clinical_status_router)
app.include_router(clinical_matrices_router)
app.include_router(clinical_ejecucion_router)
app.include_router(clinical_historico_router)
app.include_router(clinical_estadisticas_router)
app.include_router(clinical_sincronizacion_router)
app.include_router(clinical_laboratorio_router)
app.include_router(clinical_laboratorio_historico_router)
app.include_router(clinical_llegada_router)
app.include_router(clinical_atencion_router)
app.include_router(clinical_auditoria_router)
app.include_router(clinical_auditoria_clinica_router)
app.include_router(clinical_caratula_router)
app.include_router(clinical_calendar_write_router)
app.include_router(cuenta_google_router)
app.include_router(drive_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


def _aplicar_jornadas_agenda(day: date, visits: list[Visit]) -> None:
    """Conserva vínculo e ID de extensión al releer o sincronizar Calendar."""
    try:
        from sqlalchemy import select

        from .clinical.database import SessionLocal, fijar_centro
        from .clinical.jornada import aplicar_vinculos_a_visitas
        from .clinical.models import Centro

        session = SessionLocal()
        try:
            centro = session.scalar(select(Centro).where(Centro.codigo == "82687"))
            if centro is None:
                return
            fijar_centro(session, centro.id)
            aplicar_vinculos_a_visitas(session, centro.id, day.isoformat(), visits)
            session.commit()
        finally:
            session.close()
    except Exception:
        return


@app.get("/api/agenda", response_model=DayAgenda)
def agenda(day: date = date(2026, 11, 18)):
    from .calendar.agenda_store import load_agenda, save_agenda
    from .calendar.google_client import sync_interval_minutes

    stored = load_agenda(default_client().audit_dir, day)
    if stored is None:
        return DayAgenda(date=day, visits=[], sync_interval_minutes=sync_interval_minutes())
    _aplicar_jornadas_agenda(day, stored.visits)
    stored.sync_interval_minutes = sync_interval_minutes()
    try:
        save_agenda(default_client().audit_dir, stored)
    except Exception:
        pass
    return stored


@app.get("/api/calendar/status")
def calendar_status():
    return {"connected": default_client().connected()}


@app.get("/api/calendar/calendars")
def calendar_calendars():
    try:
        return {"calendars": default_client().list_calendars()}
    except CalendarNotConnected:
        return {"calendars": []}


def _refrescar_catalogo() -> list[str]:
    """Lee la carpeta operativa. Un fallo de Drive no borra la agenda ni el catálogo ya cargado."""
    try:
        from sqlalchemy import select

        from .clinical.catalogo_sync import refrescar_catalogo_operativo
        from .clinical.database import SessionLocal, fijar_centro
        from .clinical.models import Centro

        session = SessionLocal()
        try:
            centro = session.scalar(select(Centro).where(Centro.codigo == "82687"))
            if centro is None:
                return []
            fijar_centro(session, centro.id)
            from .clinical.caratula import asegurar_guias_drive
            asegurar_guias_drive(session, centro.id)
            resultado = refrescar_catalogo_operativo(session, centro.id)
            session.commit()
            return list(resultado.get("avisos") or [])
        finally:
            session.close()
    except Exception:
        return ["No se pudo leer el catálogo de Drive. Se conserva la última copia válida."]


@app.post("/api/calendar/sync", response_model=CalendarSyncResponse)
def calendar_sync(day: date):
    try:
        result = default_client().sync_day(day)
    except CalendarNotConnected:
        return CalendarSyncResponse(date=day, visits=[], connected=False, message=NOT_CONNECTED)
    avisos = _refrescar_catalogo()
    from .clinical.screening import cruzar, leer

    screening = leer()
    if screening.get("aviso"):
        avisos.append(screening["aviso"])
    _aplicar_jornadas_agenda(day, result.visits)
    for visita in result.visits:
        cruce = cruzar(visita.protocol, visita.participant_id, screening)
        visita.screening_estado = cruce["estado"]
        visita.screening_detalle = cruce["detalle"]
        visita.screening_nacimiento = cruce.get("nacimiento") or ""
        visita.screening_telefono = cruce.get("telefono") or ""
    for item in result.coordination:
        cruce = cruzar(item.protocol, item.participant_id, screening)
        if cruce["estado"] == "ambigua":
            item.screening = cruce["detalle"]
    if avisos and result.sync_status not in {"en_curso", "error"}:
        from .calendar.agenda_store import load_agenda, save_agenda

        guardada = load_agenda(default_client().audit_dir, result.day)
        if guardada is not None:
            guardada.errors = [*(guardada.errors or []), *[aviso for aviso in avisos if aviso not in (guardada.errors or [])]]
            save_agenda(default_client().audit_dir, guardada)
    return CalendarSyncResponse(
        date=result.day,
        visits=result.visits,
        connected=result.connected,
        coordination=result.coordination,
        message=result.message,
        last_sync=result.last_sync,
        sync_status=result.sync_status,
        errors=[*(result.errors or []), *avisos],
        sync_interval_minutes=15,
    )


@app.post("/api/calendar/reprocess", response_model=CalendarSyncResponse)
def calendar_reprocess(day: date):
    result = default_client().reprocess_saved_day(day)
    return CalendarSyncResponse(
        date=result.day,
        visits=result.visits,
        connected=result.connected,
        coordination=result.coordination,
        message=result.message,
        last_sync=result.last_sync,
        sync_status=result.sync_status,
        errors=result.errors or [],
        sync_interval_minutes=15,
    )


@app.get("/api/visits/{visit_id}", response_model=Visit)
def visit_detail(visit_id: str):
    raise HTTPException(status_code=404, detail="Visita no encontrada")


_estatico = os.getenv("STUDYFLOW_STATIC")
if _estatico:
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=_estatico, html=True), name="pantalla")

