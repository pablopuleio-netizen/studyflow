from datetime import date

from app.clinical.reglas import FIN_CONSENTIMIENTO, INICIO_CONSENTIMIENTO, VITAL, VITAL_SIGUIENTE, auditar_horarios, clasificar_vacios, resumir_verificacion

CONDICIONES = [
    {"origen": "pre", "destinos": ["fecha", "curso", "severidad"]},
    {"origen": "curso", "destinos": ["severidad"]},
]


def test_un_campo_oculto_si_no_no_queda_incompleto():
    assert clasificar_vacios(["fecha", "severidad"], CONDICIONES, {"pre": False}) == {"fecha": "oculto", "severidad": "oculto"}
    assert clasificar_vacios(["fecha", "severidad"], CONDICIONES, {"pre": True, "curso": False}) == {"fecha": "incompleto", "severidad": "oculto"}
    assert clasificar_vacios(["severidad"], CONDICIONES, {"pre": True})["severidad"] == "indeterminado"


def test_horarios_confirman_solo_lo_comprobable():
    visita = {
        "visita": "10",
        "fecha": date(2026, 1, 15),
        "hora": {INICIO_CONSENTIMIENTO: "10:00:00", FIN_CONSENTIMIENTO: "09:00:00", VITAL: "08:30:00", VITAL + "#2": "08:00:00", VITAL_SIGUIENTE: "11:00:00"},
        "dia": {VITAL: date(2026, 1, 16)},
    }
    estados = {(item["control"], item["estado"]) for item in auditar_horarios([visita])}
    assert ("consentimiento_invertido", "error_confirmado") in estados
    assert ("procedimiento_antes_del_consentimiento", "requiere_revision") in estados
    confirmada = dict(visita)
    confirmada["dia"] = {FIN_CONSENTIMIENTO: date(2026, 1, 15), VITAL: date(2026, 1, 15)}
    assert any(item["control"] == "procedimiento_antes_del_consentimiento" and item["estado"] == "error_confirmado" for item in auditar_horarios([confirmada]))
    otro_dia = dict(confirmada)
    otro_dia["dia"] = {FIN_CONSENTIMIENTO: date(2026, 1, 15), VITAL: date(2026, 1, 14)}
    assert any(item["control"] == "procedimiento_antes_del_consentimiento" and item["estado"] == "descartado" for item in auditar_horarios([otro_dia]))
    resumen = resumir_verificacion([{"visita": "1", "hora": {}, "visibilidad": [{"clave": "a", "estado": "oculto"}, {"clave": "b", "estado": "incompleto"}, {"clave": "c", "estado": "indeterminado"}]}])
    assert (resumen["descartados"], resumen["confirmados"], resumen["indeterminados"], resumen["alertas"]) == (1, 1, 1, 0)
    assert ("signos_vitales_invertidos", "error_confirmado") in estados
    assert ("horario_otro_dia", "requiere_revision") in estados
    assert ("superposicion", "sin_datos") in estados
    sin_intervalo = auditar_horarios([{"visita": "11", "hora": {VITAL: "10:00:00"}, "dia": {}, "fecha": date(2026, 1, 15)}])
    assert any(item["control"] == "consentimiento_ausente" and item["estado"] == "sin_datos" for item in sin_intervalo)
    assert not any(item["estado"] == "error_confirmado" and item["control"] == "superposicion" for item in sin_intervalo)
