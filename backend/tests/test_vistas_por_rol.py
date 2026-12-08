"""Matriz de roles: recepción en acceso y llegada; alineada a la UI."""

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.clinical.llegada import puede_marcar
from app.clinical.models import Base, Rol
from app.clinical.sesion_piloto import _ROLES_ACCESO, listar_roles


def test_recepcion_en_roles_acceso_y_listar():
    assert "recepcion" in _ROLES_ACCESO
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                Rol(codigo="recepcion", nombre="Recepción"),
                Rol(codigo="laboratorio", nombre="Laboratorio"),
                Rol(codigo="monitor", nombre="Monitor"),
                Rol(codigo="coordinador", nombre="Coordinador"),
            ]
        )
        session.commit()
        codigos = {item["codigo"] for item in listar_roles(session)}
    assert "recepcion" in codigos
    assert "laboratorio" in codigos
    assert "coordinador" in codigos
    assert "monitor" not in codigos


def test_recepcion_puede_marcar_llegada_no_lab_ni_iwrs():
    assert puede_marcar({"recepcion"}, "llegada") is True
    assert puede_marcar({"recepcion"}, "laboratorio") is False
    assert puede_marcar({"recepcion"}, "iwrs") is False
    assert puede_marcar({"recepcion"}, "consulta") is False


def test_matriz_pasos_por_rol_coherente_con_pestañas():
    # Coordinador: recepción/lab/iwrs; sin pasos médicos.
    assert puede_marcar({"coordinador"}, "llegada") is True
    assert puede_marcar({"coordinador"}, "laboratorio") is True
    assert puede_marcar({"coordinador"}, "iwrs") is True
    assert puede_marcar({"coordinador"}, "dispensada") is False
    # Médico: atención; IWRS sí (investigador); llegada no.
    assert puede_marcar({"subinvestigador"}, "consulta") is True
    assert puede_marcar({"investigador"}, "iwrs") is True
    assert puede_marcar({"subinvestigador"}, "llegada") is False
    # Laboratorio: llegada + lab; no IWRS de coordinación exclusiva… lab no está en PASOS_COORDINACION
    assert puede_marcar({"laboratorio"}, "llegada") is True
    assert puede_marcar({"laboratorio"}, "laboratorio") is True
    assert puede_marcar({"laboratorio"}, "iwrs") is False


def test_sin_roles_no_abre_tablero_completo():
    """Regla UI: roles vacíos → solo cuenta (no todas las pestañas)."""
    from pathlib import Path
    import re

    fuente = Path(__file__).resolve().parents[2] / "frontend" / "src" / "vistasPorRol.ts"
    texto = fuente.read_text(encoding="utf-8")
    assert "Sin rol conocido no abrir el tablero completo" in texto
    assert re.search(r"lista\.length === 0[\s\S]*?BASE_TODOS", texto)


def test_matriz_ui_documentada_coincide_con_vistasPorRol():

    """Espejo de frontend/src/vistasPorRol.ts — falla si se desalinean sin querer."""
    from pathlib import Path

    fuente = Path(__file__).resolve().parents[2] / "frontend" / "src" / "vistasPorRol.ts"
    texto = fuente.read_text(encoding="utf-8")
    esperados = {
        "administrador": {"agenda", "recepcion", "atencion", "laboratorio", "coordinacion", "usuarios", "caratulas", "clinica", "estadisticas", "auditoria_clinica", "auditoria", "ficticios", "cuenta"},
        "coordinador": {"agenda", "recepcion", "laboratorio", "coordinacion", "caratulas", "estadisticas", "auditoria_clinica", "cuenta"},
        "investigador": {"agenda", "atencion", "coordinacion", "estadisticas", "auditoria_clinica", "cuenta"},
        "subinvestigador": {"agenda", "atencion", "coordinacion", "estadisticas", "cuenta"},
        "laboratorio": {"agenda", "recepcion", "laboratorio", "cuenta"},
        "farmaceutico": {"agenda", "atencion", "cuenta"},
        "recepcion": {"recepcion", "cuenta"},
    }
    import re

    for rol, vistas in esperados.items():
        bloque = texto.split(f"{rol}:", 1)[1].split("],", 1)[0]
        halladas = set(re.findall(r"'([a-z_]+)'", bloque))
        assert halladas == vistas, f"{rol}: {halladas} != {vistas}"
    assert "vistaInicial" in texto and "corregirVista" in texto
