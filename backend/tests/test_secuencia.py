from app.clinical.secuencia import CASOS, CASOS_INTERVALO, REGLAS, REGLAS_INTERVALO, evaluar, evaluar_intervalos


def test_tres_casos_de_consentimiento():
    resultado = evaluar(REGLAS, [caso for caso in CASOS if caso["protocolo"] == "FICTICIO-SEC"])
    por_visita = {}
    for aviso in resultado["avisos"]:
        por_visita.setdefault(aviso["visita"], []).append(aviso["aviso"])
    assert por_visita["V1"] == ["Orden correcto"]
    assert por_visita["V2"] == ["Fuera de secuencia"]
    assert por_visita["V3"] == ["Hora requerida faltante", "Secuencia no verificable"]
    assert all(aviso["pasos"] == ["consentimiento", "procedimiento"] for aviso in resultado["avisos"])
    assert all("consentimiento es previo" in aviso["fuente"] for aviso in resultado["avisos"])
    assert resultado["sin_evaluar"] == []


def test_intervalos_ficticios():
    avisos = {aviso["visita"]: aviso for aviso in evaluar_intervalos(REGLAS_INTERVALO, CASOS_INTERVALO)["avisos"]}
    assert avisos["V1"]["aviso"] == "Dentro de la ventana"
    assert avisos["V1"]["registrado"] == "30 min"
    assert avisos["V2"]["aviso"] == "Fuera de intervalo"
    assert avisos["V2"]["registrado"] == "90 min"
    assert avisos["V2"]["requerido"] == "mínimo 15 min y máximo 60 min"
    assert avisos["V3"]["aviso"] == "Dentro de la ventana"
    assert avisos["V3"]["registrado"] == "60 min"
    assert avisos["V4"]["aviso"] == "Intervalo no verificable"
    assert "registrado" not in avisos["V4"]
    assert all("Instrucción de prueba" in aviso["instruccion"] for aviso in avisos.values())


def test_gzpl_v18_sin_horas():
    resultado = evaluar(REGLAS, [caso for caso in CASOS if caso["protocolo"] == "GZPL"])
    aviso = next(item for item in resultado["avisos"] if item["aviso"] == "Secuencia no verificable")
    assert aviso["visita"] == "V18"
    assert aviso["falta"] == ["eventos adversos", "cuestionarios"]
    assert "sección V18" in aviso["fuente"]
    assert resultado["sin_evaluar"] == []


def test_sin_regla_no_evalua():
    resultado = evaluar(REGLAS, CASOS)
    assert {"protocolo": "J2A-MC-GZVA", "visita": "V1"} in resultado["sin_evaluar"]
