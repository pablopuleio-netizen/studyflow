FUENTE = "Regla explícita de prueba: el consentimiento es previo al procedimiento"

FUENTE_GZPL = "Protocolo GZPL esquema de visitas.docx · sección V18 · «Evaluar primero aes» antes de los cuestionarios"

REGLAS = [
    {"protocolo": "FICTICIO-SEC", "visita": "V1", "paso_previo": "consentimiento", "paso_posterior": "procedimiento", "fuente": FUENTE},
    {"protocolo": "FICTICIO-SEC", "visita": "V2", "paso_previo": "consentimiento", "paso_posterior": "procedimiento", "fuente": FUENTE},
    {"protocolo": "FICTICIO-SEC", "visita": "V3", "paso_previo": "consentimiento", "paso_posterior": "procedimiento", "fuente": FUENTE},
    {"protocolo": "GZPL", "visita": "V18", "paso_previo": "eventos adversos", "paso_posterior": "cuestionarios", "fuente": FUENTE_GZPL},
]

CASOS = [
    {"protocolo": "FICTICIO-SEC", "visita": "V1", "pasos": {"consentimiento": "08:00", "procedimiento": "08:30"}},
    {"protocolo": "FICTICIO-SEC", "visita": "V2", "pasos": {"consentimiento": "09:00", "procedimiento": "08:30"}},
    {"protocolo": "FICTICIO-SEC", "visita": "V3", "pasos": {"consentimiento": "", "procedimiento": "08:30"}},
    {"protocolo": "J2A-MC-GZVA", "visita": "V1", "pasos": {"pa_sistolica": "08:00"}},
    {"protocolo": "GZPL", "visita": "V18", "pasos": {"eventos adversos": "", "cuestionarios": ""}},
]


def evaluar(reglas: list[dict], registros: list[dict]) -> dict:
    por_visita = {(regla["protocolo"], regla["visita"]): regla for regla in reglas}
    avisos = []
    sin_evaluar = []
    for registro in registros:
        regla = por_visita.get((registro["protocolo"], registro["visita"]))
        if regla is None:
            sin_evaluar.append({"protocolo": registro["protocolo"], "visita": registro["visita"]})
            continue
        previo = (registro.get("pasos") or {}).get(regla["paso_previo"])
        posterior = (registro.get("pasos") or {}).get(regla["paso_posterior"])
        base = {
            "visita": registro["visita"],
            "pasos": [regla["paso_previo"], regla["paso_posterior"]],
            "fuente": regla["fuente"],
        }
        if not previo or not posterior:
            if not previo:
                avisos.append({**base, "aviso": "Hora requerida faltante", "paso": regla["paso_previo"]})
            if not posterior:
                avisos.append({**base, "aviso": "Hora requerida faltante", "paso": regla["paso_posterior"]})
            faltan = [nombre for nombre, valor in ((regla["paso_previo"], previo), (regla["paso_posterior"], posterior)) if not valor]
            avisos.append({**base, "aviso": "Secuencia no verificable", "falta": faltan})
            continue
        if str(previo) >= str(posterior):
            avisos.append({**base, "aviso": "Fuera de secuencia"})
        else:
            avisos.append({**base, "aviso": "Orden correcto"})
    return {"avisos": avisos, "sin_evaluar": sin_evaluar}


INSTRUCCION = "Instrucción de prueba, solo casos ficticios: entre la toma de muestra y el procedimiento, mínimo 15 minutos y máximo 60."

REGLAS_INTERVALO = [
    {"protocolo": "FICTICIO-INT", "visita": visita, "paso_inicio": "muestra", "paso_fin": "procedimiento", "minimo": 15, "maximo": 60, "instruccion": INSTRUCCION}
    for visita in ("V1", "V2", "V3", "V4")
]

CASOS_INTERVALO = [
    {"protocolo": "FICTICIO-INT", "visita": "V1", "pasos": {"muestra": "08:00", "procedimiento": "08:30"}},
    {"protocolo": "FICTICIO-INT", "visita": "V2", "pasos": {"muestra": "08:00", "procedimiento": "09:30"}},
    {"protocolo": "FICTICIO-INT", "visita": "V3", "pasos": {"muestra": "08:00", "procedimiento": "09:00"}},
    {"protocolo": "FICTICIO-INT", "visita": "V4", "pasos": {"muestra": "08:00", "procedimiento": ""}},
]


def _minutos(hora: str) -> int | None:
    texto = (hora or "").strip()
    if len(texto) < 4 or ":" not in texto:
        return None
    hora_texto, minuto_texto = texto.split(":", 1)
    if not hora_texto.isdigit() or not minuto_texto[:2].isdigit():
        return None
    return int(hora_texto) * 60 + int(minuto_texto[:2])


def evaluar_intervalos(reglas: list[dict], registros: list[dict]) -> dict:
    por_visita = {(regla["protocolo"], regla["visita"]): regla for regla in reglas}
    avisos = []
    for registro in registros:
        regla = por_visita.get((registro["protocolo"], registro["visita"]))
        if regla is None:
            continue
        inicio = _minutos((registro.get("pasos") or {}).get(regla["paso_inicio"]) or "")
        fin = _minutos((registro.get("pasos") or {}).get(regla["paso_fin"]) or "")
        base = {
            "visita": registro["visita"],
            "pasos": [regla["paso_inicio"], regla["paso_fin"]],
            "instruccion": regla["instruccion"],
        }
        if inicio is None or fin is None:
            avisos.append({**base, "aviso": "Intervalo no verificable"})
            continue
        registrado = fin - inicio
        minimo = regla.get("minimo")
        maximo = regla.get("maximo")
        if (minimo is not None and registrado < minimo) or (maximo is not None and registrado > maximo):
            requerido = []
            if minimo is not None:
                requerido.append(f"mínimo {minimo} min")
            if maximo is not None:
                requerido.append(f"máximo {maximo} min")
            avisos.append({**base, "aviso": "Fuera de intervalo", "registrado": f"{registrado} min", "requerido": " y ".join(requerido)})
        else:
            avisos.append({**base, "aviso": "Dentro de la ventana", "registrado": f"{registrado} min"})
    return {"avisos": avisos}


def borrador() -> dict:
    resultado = evaluar(REGLAS, CASOS)
    resultado["intervalos"] = evaluar_intervalos(REGLAS_INTERVALO, CASOS_INTERVALO)["avisos"]
    return resultado
