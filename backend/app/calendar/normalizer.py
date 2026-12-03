import re
import unicodedata
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .models import NormalizedVisit, RawCalendarEvent
from .registry import resolve_study

ALNUM_ID = re.compile(r"\b[A-Z]{2,5}\d{2,4}-\d{2,4}\b", re.IGNORECASE)
PHONE_CONTEXT = re.compile(r"(?i)(?:\btel(?:efono|teléfono)?\b|\+)\s*$")
VISIT_PATTERNS = (
    (re.compile(r"\bWEEK\s*(\d+)\b", re.IGNORECASE), "Semana {0}"),
    (re.compile(r"\bSEMANA\s*(\d+)\b", re.IGNORECASE), "Semana {0}"),
    (re.compile(r"\bDAY\s*(\d+)\b", re.IGNORECASE), "Día {0}"),
    (re.compile(r"\bD[IÍ]A\s*(\d+)\b", re.IGNORECASE), "Día {0}"),
    (re.compile(r"\bMONTH\s*(\d+)\b", re.IGNORECASE), "Mes {0}"),
    (re.compile(r"\bMES\s*(\d+)\b", re.IGNORECASE), "Mes {0}"),
    (re.compile(r"\bVISITA\s*(\d+[A-Z]?)\b", re.IGNORECASE), "V{0}"),
    (re.compile(r"\bV(\d+[A-Z]?)\b", re.IGNORECASE), "V{0}"),
)
LAB_RE = re.compile(r"\b(?:SOLO\s+LABO|LABORATORIO)\b", re.IGNORECASE)
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
URL_RE = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
PHONE_RES = (
    re.compile(r"(?i)\b(?:tel(?:efono|teléfono)?|whatsapp|cel(?:ular)?)\b\s*[:.-]?\s*\+?\d[\d\s().-]{5,}\d"),
    re.compile(r"\+\d[\d\s().-]{6,}\d"),
    re.compile(r"\b\d{2,4}[\s.-]\d{3,4}[\s.-]\d{3,4}\b"),
)
ADDRESS_RE = re.compile(
    r"(?i)\b(?:calles?|avda|av\.?|avenidas?|pasajes?|pje\.?|barrios?|boulevard|bv\.?|pisos?|dptos?|deptos?|departamentos?|localidades|esquinas?)\b(?:\s+[\wáéíóúñ]+){0,4}(?:\s+\d{1,5})?"
)
PHYSICIANS = (
    (("GABRIELA", "GABI", "GABY", "GATTO"), "Gabriela Gatto"),
    (("FACUNDO", "FACU", "LOMBARDI"), "Facundo Lombardi"),
    (("PABLO", "PULEIO"), "Pablo Puleio"),
    (("ANALIA", "YUFRA"), "Analía Yufra"),
    (("OLGA", "PAEZ"), "Olga Páez"),
    (("BELEN",), "Belén López"),
    (("LUCIANA", "LU"), "Luciana Castillo"),
    (("DELUCCHI",), "Alejandro Delucchi"),
)
OBSERVATION_LABELS = (
    (re.compile(r"\bRANDO\b", re.IGNORECASE), "RANDO"),
    (re.compile(r"\bhemograma\b", re.IGNORECASE), "hemograma"),
    (re.compile(r"\bhepatograma\b", re.IGNORECASE), "hepatograma"),
    (re.compile(r"\b(?:EGFR|TFGe)\b", re.IGNORECASE), "EGFR/TFGe"),
    (re.compile(r"\bcortisol\b", re.IGNORECASE), "cortisol"),
    (re.compile(r"\bmuestras\b", re.IGNORECASE), "muestras"),
    (re.compile(r"\bretest\b", re.IGNORECASE), "retest"),
)
ALERT_RULES = (
    (re.compile(r"\bFALLAR\b", re.IGNORECASE), "Calendar menciona FALLAR; alerta prioritaria, no es un procedimiento."),
    (re.compile(r"\bDISCONTINUAR\b", re.IGNORECASE), "Calendar menciona DISCONTINUAR; alerta prioritaria, no es un procedimiento."),
    (re.compile(r"\bRECONSENTIR\b", re.IGNORECASE), "Calendar menciona RECONSENTIR; alerta prioritaria, no es un procedimiento."),
    (re.compile(r"\bNO\s+CITAR\b", re.IGNORECASE), "Calendar menciona NO CITAR; requiere revisión humana."),
    (re.compile(r"\bfuera\s+de\s+ventana\b", re.IGNORECASE), "Calendar indica fuera de ventana; no calcula la ventana protocolar."),
)
REMIS_ALERT = "Alerta operativa: verificar coordinación de traslado."
INDICATIONS = (
    (re.compile(r"\b(?:SOLO\s+LABO|LABORATORIO|ANALITOS?)\b", re.IGNORECASE), "Laboratorio"),
    (re.compile(r"\bhemograma\b", re.IGNORECASE), "Hemograma"),
    (re.compile(r"\bhepatograma\b", re.IGNORECASE), "Hepatograma"),
    (re.compile(r"\bpotasio\b", re.IGNORECASE), "Potasio"),
    (re.compile(r"\b(?:EGFR|TFGe)\b", re.IGNORECASE), "TFGe/EGFR"),
    (re.compile(r"\bECG\b", re.IGNORECASE), "ECG"),
    (re.compile(r"\bsignos\s+vitales\b", re.IGNORECASE), "Signos vitales"),
    (re.compile(r"\bpeso\b", re.IGNORECASE), "Peso"),
    (re.compile(r"\bRECONSENTIR\b|\breconsentimiento\b", re.IGNORECASE), "Reconsentimiento"),
    (re.compile(r"\bretest\b", re.IGNORECASE), "Retest"),
    (re.compile(r"\bRANDO\b", re.IGNORECASE), "RANDO"),
    (re.compile(r"\badministraci[oó]n\b", re.IGNORECASE), "Administración"),
    (re.compile(r"\bdevoluci[oó]n\b", re.IGNORECASE), "Devolución"),
    (re.compile(r"\bdispensaci[oó]n\b", re.IGNORECASE), "Dispensación"),
    (re.compile(r"\bDISCONTINUAR\b|\bdiscontinuaci[oó]n\b", re.IGNORECASE), "Discontinuación"),
    (re.compile(r"\bcortisol\b", re.IGNORECASE), "Cortisol"),
    (re.compile(r"\bmuestras\b", re.IGNORECASE), "Muestras"),
)


def calendar_indications(*parts: str) -> list[str]:
    text = sanitize_display(" ".join(part for part in parts if part))[0]
    found = []
    for pattern, label in INDICATIONS:
        if pattern.search(text) and label not in found:
            found.append(label)
    return found


def _fold(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value)
    return "".join(char for char in normalized if unicodedata.category(char) != "Mn")


def event_date(value: datetime | date) -> date:
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(ZoneInfo("America/Argentina/Buenos_Aires"))
        return value.date()
    return value


def _con_rama(visita: str, texto: str) -> str:
    """Conserva la rama que el evento nombra. Si nombra las dos, no elige una."""
    if not visita:
        return visita
    plano = _fold(texto)
    abierta = re.search(r"\brama\s+abierta\b", plano, re.IGNORECASE)
    ciega = re.search(r"\bramas?\s+ciegas?\b", plano, re.IGNORECASE)
    if abierta and ciega:
        return visita
    rama = "Rama abierta" if abierta else "Rama ciega" if ciega else ""
    if rama and rama.casefold() not in visita.casefold():
        return f"{visita} / {rama}"
    return visita


def _visits(text: str) -> tuple[list[str], str]:
    found: list[str] = []
    masked = text
    for pattern, template in VISIT_PATTERNS:

        def _replace(match: re.Match[str], template: str = template) -> str:
            token = match.group(1).upper() if template.startswith("V") else match.group(1)
            label = template.format(token)
            if label not in found:
                found.append(label)
            return " "

        masked = pattern.sub(_replace, masked)
    return found, masked


def _identifier(summary: str, study) -> tuple[str, str]:
    alnum = ALNUM_ID.search(summary)
    if alnum:
        return alnum.group(0).upper(), "alfanumerico"
    blocked = set(re.findall(r"\d+", study.estudio))
    pattern = re.compile(rf"(?<![\d+])\b(\d{{{study.candidate_min},{study.candidate_max}}})\b(?![\s.\-]\d)")
    for match in pattern.finditer(summary):
        token = match.group(1)
        if token in blocked or token.lstrip("0") in blocked:
            continue
        prefix = summary[: match.start()]
        if PHONE_CONTEXT.search(prefix) or re.search(r"(?i)\b(?:tel(?:efono|teléfono)?)\b", prefix[-24:]):
            continue
        return token, ("candidato_11_12" if len(token) > 10 else "candidato")
    return "", ""


def sanitize_display(text: str) -> tuple[str, dict[str, int]]:
    counts = {"direccion": 0, "telefono": 0, "correo": 0, "enlace": 0}
    cleaned = text
    for pattern, key in (
        (EMAIL_RE, "correo"),
        (URL_RE, "enlace"),
        (ADDRESS_RE, "direccion"),
        *[(item, "telefono") for item in PHONE_RES],
    ):
        cleaned, removed = pattern.subn(" ", cleaned)
        counts[key] += removed
    cleaned = re.sub(r"\(\s*\)|\[\s*\]", " ", cleaned)
    cleaned = " ".join(cleaned.replace("|", " ").split())
    return cleaned.strip(" -.,;/"), counts


def _nombres_en(texto: str) -> list[str]:
    plano = _fold(texto or "").upper()
    hallados = []
    for alias, nombre in PHYSICIANS:
        if any(re.search(rf"\b{re.escape(token)}\b", plano) for token in alias) and nombre not in hallados:
            hallados.append(nombre)
    return hallados


def _physician(text: str) -> str:
    """Lee los alias entre paréntesis en el título, antes de la visita. Sin alias, el médico queda en blanco."""
    visita = re.search(r"\b(?:WEEK|SEMANA|DAY|D[IÍ]A|MONTH|MES|VISITA)\s*\d+|\bV\d+", text or "", re.IGNORECASE)
    encabezado = text[: visita.start()] if visita else (text or "")
    parentesis: list[str] = []
    for hallazgo in re.finditer(r"\(([^)]*)\)", encabezado):
        for nombre in _nombres_en(hallazgo.group(1)):
            if nombre not in parentesis:
                parentesis.append(nombre)
    if parentesis:
        return " · ".join(parentesis)
    return " · ".join(_nombres_en(text or ""))


def _operational_modality(text: str) -> str:
    folded = _fold(text)
    telephone = re.search(r"\bTELEFONICA\b", folded, re.IGNORECASE)
    in_person = re.search(r"\bPRESENCIAL\b", folded, re.IGNORECASE)
    if telephone and in_person:
        return "No definida"
    if telephone:
        return "Telefónica"
    if in_person:
        return "Presencial"
    return "No definida"


def _strip(text: str, patterns: list[re.Pattern[str]]) -> str:
    cleaned = text
    for pattern in patterns:
        cleaned = pattern.sub(" ", cleaned)
    return cleaned


def remis_status(text: str) -> str:
    if re.search(r"\b(?:SIN|NO)\s+REMIS\b", text, re.IGNORECASE):
        return "no"
    if re.search(r"\bREMIS\b", text, re.IGNORECASE):
        return "si"
    return "no_informado"


def _matches(pattern: re.Pattern[str], text: str) -> list[str]:
    return [match.group(0).strip() for match in pattern.finditer(text)]


def extract_logistics(summary: str, description: str = "") -> dict[str, str]:
    text = " ".join(part for part in (summary, description) if part)
    phones = []
    for pattern in PHONE_RES:
        phones.extend(_matches(pattern, text))
    addresses = _matches(ADDRESS_RE, text)
    return {
        "telefono": " ".join(dict.fromkeys(phones)),
        "domicilio": " ".join(dict.fromkeys(addresses)),
        "remis": remis_status(text),
        "observaciones_logisticas": " ".join([*addresses, *phones]),
    }


def mask_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) <= 4:
        return "****" if digits else ""
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"
    folded = text or ""
    return any(pattern.search(folded) for pattern in (EMAIL_RE, URL_RE, ADDRESS_RE, *PHONE_RES))


RECORDATORIO = re.compile(r"recordatorio|recordar|no\s+olvidar|acordate|menciona", re.IGNORECASE)


def _numeros_v(texto: str) -> list[tuple[str, int]]:
    hallados: list[tuple[str, int]] = []
    for match in re.finditer(r"\bV(\d+[A-Z]?)\b", texto or "", re.IGNORECASE):
        etiqueta = f"V{match.group(1).upper()}"
        if etiqueta not in {item for item, _inicio in hallados}:
            hallados.append((etiqueta, match.start()))
    return hallados


def planificar_visitas(summary: str, description: str = "") -> tuple[list[str], str]:
    """Una visita por número explícito del título. Un recordatorio o una mención aislada no abre otra visita."""
    del_titulo = _numeros_v(summary)
    if not del_titulo:
        return [], ""
    explicitas = [del_titulo[0][0]]
    dudosas = []
    for etiqueta, inicio in del_titulo[1:]:
        previo = (summary or "")[max(0, inicio - 48):inicio]
        if RECORDATORIO.search(previo):
            dudosas.append(etiqueta)
        else:
            explicitas.append(etiqueta)
    mencionadas = [etiqueta for etiqueta, _inicio in _numeros_v(description) if etiqueta not in explicitas and etiqueta not in dudosas]
    if dudosas:
        return [explicitas[0]], f"Calendar menciona {' y '.join(dudosas)} solo como recordatorio. Verificar en Coordinación."
    if mencionadas and len(explicitas) == 1:
        return explicitas, f"Calendar menciona {' y '.join(mencionadas)} además de la visita del título. Verificar en Coordinación."
    return explicitas, ""


def normalize_event(event: RawCalendarEvent, visita: str | None = None) -> NormalizedVisit:
    summary = " ".join(event.summary.split())
    description = " ".join(event.description.split())
    combined = " ".join(part for part in (summary, description) if part)
    study = resolve_study(event.calendar_id, event.calendar_name)
    visits, summary_without_visits = _visits(summary)
    participant_id, identifier_kind = _identifier(summary_without_visits, study)
    physician = _physician(summary)
    operational = _operational_modality(combined)
    observations = [label for pattern, label in OBSERVATION_LABELS if pattern.search(combined)]
    tipo = ""
    if LAB_RE.search(combined):
        tipo = "Actividad operativa: laboratorio — pendiente de validar"
    elif re.search(r"\bRETEST\b", combined, re.IGNORECASE):
        tipo = "Actividad operativa: retest — pendiente de validar"
    elif re.search(r"\bRANDO\b", combined, re.IGNORECASE) and not visits:
        tipo = "Actividad operativa: RANDO — pendiente de validar"
    elif re.search(r"\bFALLAR\b", combined, re.IGNORECASE) and not visits:
        tipo = "Alerta operativa: FALLAR"
    elif re.search(r"\bDISCONTINUAR\b", combined, re.IGNORECASE) and not visits:
        tipo = "Alerta operativa: DISCONTINUAR"

    alerts: list[str] = []
    for pattern, message in ALERT_RULES:
        if message and pattern.search(combined) and message not in alerts:
            alerts.append(message)
    if remis_status(combined) == "si":
        alerts.append(REMIS_ALERT)
    if not study.matriz_vinculada:
        alerts.append("Matriz protocolar no vinculada.")
    if operational != "No definida" or (re.search(r"\bTELEFONICA\b", _fold(combined), re.IGNORECASE) and re.search(r"\bPRESENCIAL\b", _fold(combined), re.IGNORECASE)):
        if operational == "No definida":
            alerts.append("Calendar trae marcadores de modalidad incompatibles. No se modifica la modalidad protocolar.")
        else:
            alerts.append("La modalidad operativa de Calendar queda separada: no hay matriz validada para compararla y Calendar no la modifica.")
    if identifier_kind.startswith("candidato"):
        alerts.append("Identificador candidato — pendiente de validar contra Screening.")
    elif identifier_kind == "alfanumerico":
        alerts.append("Identificador con formato reconocible, todavía no validado contra Screening.")
    elif not participant_id:
        alerts.append("Calendar no informa un identificador de participante.")
    if not visits:
        alerts.append("Calendar no informa una visita identificable. No se asigna una visita de protocolo.")

    alias_medico = [re.compile(rf"\b(?:{'|'.join(alias)})\b", re.IGNORECASE) for alias, _nombre in PHYSICIANS]
    removal: list[re.Pattern[str]] = [ALNUM_ID, LAB_RE, *(pattern for pattern, _template in VISIT_PATTERNS), *alias_medico]
    removal.extend(pattern for pattern, _label in OBSERVATION_LABELS)
    removal.append(re.compile(rf"(?<![\d+])\b\d{{{study.candidate_min},{study.candidate_max}}}\b(?![\s.\-]\d)"))
    removal.append(re.compile(r"\b(?:presencial|telef[oó]nica)\b", re.IGNORECASE))
    removal.append(re.compile(r"\bramas?\s+(?:abierta|ciegas?)\b", re.IGNORECASE))
    removal.extend(PHONE_RES)
    removal.extend([EMAIL_RE, URL_RE, ADDRESS_RE])
    for pattern, _message in ALERT_RULES:
        removal.append(pattern)
    removal.append(re.compile(r"\b(?:SIN|NO)\s+REMIS\b|\bREMIS\b", re.IGNORECASE))
    nombre, _privacy = sanitize_display(_strip(summary, removal))
    nombre = " ".join(re.sub(r"[|/+\-]+", " ", nombre).split()).strip(" -.,;/")
    if not nombre or nombre.casefold() == summary.casefold():
        nombre = "No informado"

    return NormalizedVisit(
        fecha=event_date(event.start),
        protocolo="EASI 0020" if study.estudio == "EASI" and re.search(r"(?i)\bEASI\s*0020\b", summary) else study.estudio,
        participante_id=participant_id,
        identificador_estado=identifier_kind,
        identificador_confirmado=False,
        nombre=nombre,
        visita=_con_rama(visita or (" / ".join(visits) or tipo), combined),
        medico=physician,
        modalidad=operational,
        modalidad_operativa=operational,
        modalidad_protocolar="Sin matriz validada",
        matriz_vinculada=study.matriz_vinculada,
        observaciones_operativas="; ".join(dict.fromkeys(observations)),
        tipo_operativo=tipo,
        raw_summary=event.summary,
        alertas=alerts,
        lista_para_imprimir=False,
        telefono="",
        domicilio="",
        remis=remis_status(combined),
    )


def operational_sort_key(visit: NormalizedVisit) -> tuple[date, str, str, str]:
    return (visit.fecha, visit.medico.casefold(), visit.protocolo.casefold(), visit.participante_id)
