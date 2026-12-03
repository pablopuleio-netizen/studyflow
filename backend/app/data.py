from datetime import date

from .models import Alert, Procedure, Visit


COMMON = [
    Procedure(id="ae", name="Evaluación de eventos adversos", result_hint="Hallazgos / sin cambios"),
    Procedure(id="meds", name="Revisión de medicación concomitante", result_hint="Cambios / sin cambios"),
    Procedure(id="vitals", name="Signos vitales", result_hint="TA / FC / otros"),
]

VISITS = [
    Visit(
        id="demo-1",
        date=date(2026, 11, 18),
        protocol="EASi-HF 1378-0020",
        participant_id="ARG005-030",
        participant_name="Paciente demostración 1",
        visit="V10",
        physician="Gaby",
        modality="Presencial",
        status="Lista para imprimir",
        window_status="Dentro de ventana",
        calendar_source="EASI",
        procedures=COMMON + [
            Procedure(id="hcru", name="HCRU", result_hint="Completo / observaciones"),
            Procedure(id="endpoint", name="Evaluación de eventos de desenlace", result_hint="Sin eventos / detallar"),
            Procedure(
                id="steroid",
                name="Subestudio opcional de monitorización de corticosteroides - sólo si el participante está enrolado",
                result_hint="Aplica / No aplica",
                conditional=True,
            ),
        ],
        alerts=[
            Alert(level="warning", message="Calendar menciona REMIS; verificar porque no modifica la modalidad protocolar."),
        ],
    ),
    Visit(
        id="demo-2",
        date=date(2026, 11, 18),
        protocol="MARITIME-2 20210184",
        participant_id="ARG001-312",
        participant_name="Paciente demostración 2",
        visit="V19 / Semana 64",
        physician="Pablo",
        modality="Presencial",
        status="Revisada",
        window_status="Dentro de ventana",
        calendar_source="MARITIME -2/184",
        procedures=COMMON + [
            Procedure(id="weight", name="Peso corporal", result_hint="kg"),
            Procedure(id="lab", name="Laboratorio protocolar", result_hint="Muestras obtenidas / incidencia"),
        ],
    ),
    Visit(
        id="demo-3",
        date=date(2026, 11, 18),
        protocol="ZENITH",
        participant_id="ARG061-018",
        participant_name="Paciente demostración 3",
        visit="Mes 3 / Día 85",
        physician="Pablo",
        modality="Presencial",
        status="Pendiente",
        window_status="Pendiente de validar",
        calendar_source="ZENITH",
        procedures=COMMON + [
            Procedure(id="lab", name="Laboratorio", result_hint="Muestras obtenidas / resultado"),
            Procedure(id="preg", name="Test de embarazo", result_hint="Negativo / Positivo / N/A", conditional=True),
        ],
        alerts=[Alert(level="critical", message="Falta vincular la matriz protocolar validada para confirmar ventana y procedimientos.")],
    ),
]

