from app.clinical.atencion import MULTIPLES, VARIABLES, _numero


def test_numero_acepta_coma_y_punto():
    assert _numero("72,5") == "72.5"
    assert _numero("72.5") == "72.5"
    assert _numero("") is None
    assert _numero("abc") is None


def test_variables_conocidas():
    assert set(VARIABLES) == {"sistolica", "diastolica", "fc", "peso", "talla", "cintura", "cadera", "temperatura", "fr"}
    assert MULTIPLES == {"sistolica", "diastolica", "fc"}
