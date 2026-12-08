from app.alpha_raw.mapa_claves import clasificar_campo, mapa_de_formularios, resolver_mapa, resumen_mapas


def test_detecta_claves_gzva_like():
    forms = [
        {
            "id": 16010,
            "title": "Datos Antropométricos",
            "fields": [
                {"id": "a", "label": "Altura (cms)", "_t": "DecimalField", "syncTo": "Height"},
                {"id": "b", "label": "Peso (kg)", "_t": "DecimalField", "syncTo": "Weight"},
                {"id": "c", "label": "P.Cintura | Primera medición", "_t": "DecimalField", "syncTo": "Waist"},
                {"id": "d", "label": "P.Cintura | Segunda medición", "_t": "DecimalField", "syncTo": "Waist"},
            ],
        },
        {
            "id": 16024,
            "title": "Signos vitales",
            "fields": [
                {"id": "h1", "label": "Hora", "_t": "TimeField"},
                {"id": "s1", "label": "PA sistólica", "_t": "IntegerField"},
                {"id": "d1", "label": "PA diastólica", "_t": "IntegerField"},
                {"id": "f1", "label": "FC", "_t": "IntegerField"},
                {"id": "h2", "label": "Hora", "_t": "TimeField"},
                {"id": "s2", "label": "PA sistólica", "_t": "IntegerField"},
                {"id": "d2", "label": "PA diastólica", "_t": "IntegerField"},
                {"id": "f2", "label": "FC", "_t": "IntegerField"},
            ],
        },
        {
            "id": 16016,
            "title": "Proceso de toma del consentimiento informado",
            "fields": [
                {"id": "ini", "label": "Horario de inicio de lectura del consentimiento", "_t": "TimeField"},
                {"id": "fin", "label": "Horario de fin del proceso", "_t": "TimeField"},
            ],
        },
        {
            "id": 16017,
            "title": "Eventos Adversos",
            "fields": [
                {"id": "ea", "label": "El paciente tuvo algún evento adverso", "_t": "BooleanField"},
            ],
        },
        {
            "id": 16018,
            "title": "Criterios de elegibilidad",
            "fields": [
                {
                    "id": "crit",
                    "label": "2. Tener una WHtR aumentada. La circunferencia de la cintura debe medirse…",
                    "_t": "BooleanField",
                },
            ],
        },
    ]
    campos = mapa_de_formularios(forms)
    por_var = {}
    for item in campos:
        por_var.setdefault(item["variable"], []).append(item)
    assert len(por_var["peso"]) == 1
    assert len(por_var["talla"]) == 1
    assert len(por_var["cintura"]) == 2
    assert por_var["cintura"][0]["toma"] == 1
    assert por_var["cintura"][1]["toma"] == 2
    assert len(por_var["pa_sistolica"]) == 2
    assert len(por_var["fc"]) == 2
    assert len(por_var["hora"]) == 2
    assert len(por_var["consentimiento_inicio"]) == 1
    assert por_var["consentimiento_inicio"][0]["toma"] == 1
    assert len(por_var["eventos_adversos"]) == 1
    assert "crit" not in {c["campo_id"] for c in campos}


def test_toma_de_signos_se_reinicia_por_formulario():
    """El mismo UUID de PAS en otra visita no debe seguir el contador global."""
    forms = [
        {
            "title": "Signos vitales",
            "fields": [
                {"id": "s", "label": "PAS (mmHg)", "_t": "IntegerField"},
                {"id": "d", "label": "PAD (mmHg)", "_t": "IntegerField"},
                {"id": "f", "label": "FC (lpm)", "_t": "IntegerField"},
            ],
        },
        {
            "title": "Signos vitales",
            "fields": [
                {"id": "s", "label": "PAS (mmHg)", "_t": "IntegerField"},
                {"id": "d", "label": "PAD (mmHg)", "_t": "IntegerField"},
                {"id": "f", "label": "FC (lpm)", "_t": "IntegerField"},
            ],
        },
    ]
    campos = mapa_de_formularios(forms)
    pas = [c for c in campos if c["variable"] == "pa_sistolica"]
    assert [c["toma"] for c in pas] == [1, 1]


def test_no_marca_fin_de_consentimiento_ni_texto_largo():
    assert clasificar_campo(
        {"label": "Horario de fin del proceso", "_t": "TimeField"},
        "consentimiento",
    ) is None
    assert clasificar_campo(
        {"label": "Para verificar… historia clínica … evolución", "_t": "BooleanField"},
        "eventos_adversos",
    ) is None


def test_resumen_mapas():
    mapas = [
        {"cobertura": {"pa_sistolica": 3, "fc": 3, "peso": 1, "talla": 1, "cintura": 0, "consentimiento_inicio": 1, "eventos_adversos": 1, "hora": 3, "pa_diastolica": 3}},
        {"cobertura": {"pa_sistolica": 0, "fc": 0, "peso": 1, "talla": 0, "cintura": 0, "consentimiento_inicio": 0, "eventos_adversos": 0, "hora": 0, "pa_diastolica": 0}},
    ]
    r = resumen_mapas(mapas)
    assert r["protocolos"] == 2
    assert r["con_pa"] == 1
    assert r["con_peso"] == 2
    assert r["con_fci"] == 1


def test_resolver_mapa_por_sufijo(monkeypatch):
    mapas = [
        {
            "codigo_protocolo": "CEMEDIC-GZVA-2024",
            "protocolo_alpha_id": 12,
            "campos": [{"variable": "peso", "campo_id": "p1"}],
            "cobertura": {"peso": 1},
        },
        {
            "codigo_protocolo": "OTRO",
            "protocolo_alpha_id": 99,
            "campos": [],
            "cobertura": {},
        },
    ]

    def fake_listar(session, protocolo=None):
        if protocolo is None:
            return mapas
        return [m for m in mapas if m["codigo_protocolo"] == protocolo or str(m["protocolo_alpha_id"]) == str(protocolo)]

    monkeypatch.setattr("app.alpha_raw.mapa_claves.listar_mapas", fake_listar)
    assert resolver_mapa(None, "GZVA")["protocolo_alpha_id"] == 12
    assert resolver_mapa(None, "CEMEDIC-GZVA-2024")["protocolo_alpha_id"] == 12
    assert resolver_mapa(None, "12")["protocolo_alpha_id"] == 12
    assert resolver_mapa(None, "inexistente") is None


def test_firma_fci_y_pas_pad_y_antroprometricos():
    forms = [
        {
            "title": "Proceso de firma del FCI",
            "fields": [
                {"id": "ini", "label": "Hora de inicio de la toma de FCI", "_t": "TimeField"},
                {"id": "fin", "label": "Horario de fin del proceso", "_t": "TimeField"},
            ],
        },
        {
            "title": "Firma de FCI",
            "fields": [
                {"id": "com", "label": "Hora de comienzo del proceso de firma del FCI", "_t": "TimeField"},
            ],
        },
        {
            "title": "Signos vitales (con datos antropométricos)",
            "fields": [
                {"id": "h", "label": "Horario de recolección de los signos vitales", "_t": "TimeField"},
                {"id": "s", "label": "PAS (mmHg)", "_t": "IntegerField"},
                {"id": "d", "label": "PAD (mmHg)", "_t": "IntegerField"},
                {"id": "f", "label": "FC (lpm)", "_t": "IntegerField"},
                {"id": "p", "label": "Peso (kg)", "_t": "DecimalField", "syncTo": "Weight"},
            ],
        },
        {
            "title": "Signos vitales (con peso)",
            "fields": [
                {"id": "s2", "label": "PAS (mmHg)", "_t": "SingleLineField"},
                {"id": "d2", "label": "PAD (mmHg)", "_t": "SingleLineField"},
                {"id": "f2", "label": "Frecuencia cardíaca (lpm)", "_t": "SingleLineField"},
            ],
        },
        {
            "title": "Datos antroprométricos",
            "fields": [
                {"id": "t", "label": "Talla (cm)", "_t": "DecimalField"},
                {"id": "w", "label": "Peso (kg)", "_t": "DecimalField"},
            ],
        },
        {
            "title": "Evento Adverso",
            "fields": [
                {"id": "ea", "label": "El paciente tuvo algún evento adverso", "_t": "BooleanField"},
            ],
        },
        {
            "title": "Criterios de elegibilidad",
            "fields": [
                {
                    "id": "crit",
                    "label": "2. Tener una WHtR aumentada. La circunferencia de la cintura debe medirse…",
                    "_t": "BooleanField",
                },
            ],
        },
    ]
    campos = mapa_de_formularios(forms)
    por_var = {}
    for item in campos:
        por_var.setdefault(item["variable"], []).append(item)
    assert {c["campo_id"] for c in por_var["consentimiento_inicio"]} == {"ini", "com"}
    assert "fin" not in {c["campo_id"] for c in campos}
    assert {c["campo_id"] for c in por_var["pa_sistolica"]} == {"s", "s2"}
    assert {c["campo_id"] for c in por_var["pa_diastolica"]} == {"d", "d2"}
    assert {c["campo_id"] for c in por_var["fc"]} == {"f", "f2"}
    assert por_var["hora"][0]["campo_id"] == "h"
    assert {c["campo_id"] for c in por_var["peso"]} == {"p", "w"}
    assert por_var["talla"][0]["campo_id"] == "t"
    assert por_var["eventos_adversos"][0]["campo_id"] == "ea"
    assert "crit" not in {c["campo_id"] for c in campos}
