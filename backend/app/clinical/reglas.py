"""Reglas sobre metadatos. No lee Alpha y no crea alertas."""

from datetime import date

from .ejecucion_motor import es_no

INICIO_CONSENTIMIENTO = "46b104ad-17de-4b60-b17f-3ffbbd435107"
FIN_CONSENTIMIENTO = "54fe78ce-fe24-4cca-a55f-87cf60d2050a"
VITAL = "129ae432-c8bc-43c8-8729-2522b3b13823"
VITAL_SIGUIENTE = "dd479d4d-3600-46cb-af6e-22adc9b154bb"
PROCEDIMIENTOS = {
    "9262d385-3670-4605-b5fe-a9f1c84bb94a",
    "f8099f99-d8ea-4f15-9bb6-44d88a020b67",
    "f289cdbe-a401-4594-8d61-842b9691236a",
    VITAL,
    VITAL_SIGUIENTE,
}


def clasificar_vacios(claves: list[str], condiciones: list[dict], valores: dict) -> dict[str, str]:
    """oculto, incompleto o indeterminado. Un destino oculto no queda incompleto."""
    ocultos: set[str] = set()
    cambio = True
    while cambio:
        cambio = False
        for condicion in condiciones:
            origen = condicion["origen"]
            if origen in ocultos or (origen in valores and es_no(valores.get(origen))):
                for destino in condicion["destinos"]:
                    if destino not in ocultos:
                        ocultos.add(destino)
                        cambio = True
    salida = {}
    for clave in claves:
        if clave in ocultos:
            salida[clave] = "oculto"
            continue
        depende = [item for item in condiciones if clave in item["destinos"]]
        if any(item["origen"] not in ocultos and item["origen"] not in valores for item in depende):
            salida[clave] = "indeterminado"
        else:
            salida[clave] = "incompleto"
    return salida


def auditar_horarios(visitas: list[dict]) -> list[dict]:
    """Cada visita trae hora: {clave: 'HH:MM:SS'} y, si se leyó, dia: {clave: date} y fecha: date."""
    hallazgos = []
    for visita in visitas:
        horas = visita.get("hora") or {}
        visita_id = str(visita["visita"])
        inicio = horas.get(INICIO_CONSENTIMIENTO)
        fin = horas.get(FIN_CONSENTIMIENTO)
        if inicio and fin and inicio > fin:
            hallazgos.append(_hallazgo("error_confirmado", "consentimiento_invertido", visita_id, [INICIO_CONSENTIMIENTO, FIN_CONSENTIMIENTO], horas, "el fin del consentimiento es anterior al inicio"))
        procedimientos = {clave: horas[clave] for clave in PROCEDIMIENTOS if horas.get(clave)}
        if fin:
            previos = [clave for clave, hora in procedimientos.items() if hora < fin]
            if previos:
                dias = visita.get("dia") or {}
                fecha = visita.get("fecha")
                dias_ok = all(isinstance(dias.get(clave), date) for clave in previos) and isinstance(dias.get(FIN_CONSENTIMIENTO), date)
                mismo_dia = dias_ok and all(dias.get(clave) == dias.get(FIN_CONSENTIMIENTO) == fecha for clave in previos)
                if mismo_dia:
                    motivo = "un procedimiento empieza antes de que termine el consentimiento, el mismo día"
                elif not dias_ok:
                    motivo = "el reloj es anterior al fin del consentimiento; falta confirmar el día de cada horario"
                else:
                    motivo = "descartado: el procedimiento y el consentimiento no comparten día"
                hallazgos.append(_hallazgo("error_confirmado" if mismo_dia else "descartado" if dias_ok else "requiere_revision", "procedimiento_antes_del_consentimiento", visita_id, [FIN_CONSENTIMIENTO, *previos], horas, motivo))
        elif procedimientos:
            hallazgos.append(_hallazgo("sin_datos", "consentimiento_ausente", visita_id, sorted(procedimientos), horas, "la visita tiene procedimientos y no tiene horario de fin del consentimiento"))
        sucesivos = sorted(((clave, hora) for clave, hora in horas.items() if clave.split("#")[0] == VITAL), key=lambda item: int(item[0].split("#")[1]) if "#" in item[0] else 1)
        for (anterior, hora_anterior), (siguiente, hora_siguiente) in zip(sucesivos, sucesivos[1:]):
            if hora_siguiente < hora_anterior:
                hallazgos.append(_hallazgo("error_confirmado", "signos_vitales_invertidos", visita_id, [anterior, siguiente], horas, "una medición posterior de signos vitales tiene una hora anterior"))
        if horas.get(VITAL) and horas.get(VITAL_SIGUIENTE) and horas[VITAL_SIGUIENTE] < horas[VITAL]:
            hallazgos.append(_hallazgo("requiere_revision", "signos_vitales_otro_campo", visita_id, [VITAL, VITAL_SIGUIENTE], horas, "dos campos distintos llamados Hora quedaron fuera del orden del formulario"))
        fecha = visita.get("fecha")
        for clave, dia in (visita.get("dia") or {}).items():
            if not isinstance(dia, date) or not isinstance(fecha, date):
                continue
            if dia != fecha:
                hallazgos.append(_hallazgo("requiere_revision", "horario_otro_dia", visita_id, [clave], horas, "el día del horario no coincide con la fecha informada de la visita"))
    hallazgos.append({"estado": "sin_datos", "control": "superposicion", "visita": None, "campos": [], "motivo": "solo el consentimiento tiene inicio y fin; no se inventan duraciones"})
    hallazgos.append({"estado": "sin_datos", "control": "evolucion_narrativa", "visita": None, "campos": [], "motivo": "no hay texto clínico guardado para contrastar el relato"})
    return hallazgos


def resumir_verificacion(visitas: list[dict]) -> dict:
    """Cuenta ocultos, incompletos e indeterminados. No escribe."""
    cuenta = {"descartados": 0, "confirmados": 0, "indeterminados": 0}
    for visita in visitas:
        for item in visita.get("visibilidad") or []:
            estado = {"oculto": "descartados", "incompleto": "confirmados", "indeterminado": "indeterminados"}.get(item.get("estado"))
            if estado:
                cuenta[estado] += 1
    return {**cuenta, "horarios": auditar_horarios(visitas), "alertas": 0}


def _hallazgo(estado, control, visita, claves, horas, motivo) -> dict:
    return {
        "estado": estado,
        "control": control,
        "visita": visita,
        "campos": [{"clave": clave, "hora": horas.get(clave)} for clave in claves],
        "motivo": motivo,
    }
