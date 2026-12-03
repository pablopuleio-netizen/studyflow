"""Carga inicial y actualización del histórico desde capturas ya guardadas.

El servidor lo ejecuta así:

    python -m app.clinical.historico_import ruta\\captura.json

Acepta un archivo o una carpeta de JSON. No abre Alpha ni recorre visitas.
La extensión, en extract(scanAll), hace click en cada formulario de la visita
que está abierta. Sin esa captura no hay valores nuevos que importar.
"""

import json
import sys
from pathlib import Path

from .database import SessionLocal, fijar_centro
from .historico import importar_capturas


def cargar(rutas: list[Path], centro_id: int) -> dict:
    paquetes = []
    for ruta in rutas:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        paquetes.extend(datos if isinstance(datos, list) else [datos])
    session = SessionLocal()
    try:
        fijar_centro(session, centro_id)
        informe = importar_capturas(session, centro_id, paquetes)
        session.commit()
        return informe
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("uso: python -m app.clinical.historico_import <archivo-o-carpeta> [centro_id]", file=sys.stderr)
        return 2
    origen = Path(argv[1])
    centro = int(argv[2]) if len(argv) > 2 else 1
    rutas = sorted(origen.glob("*.json")) if origen.is_dir() else [origen]
    if not rutas:
        print("no hay capturas para importar", file=sys.stderr)
        return 1
    print(json.dumps(cargar(rutas, centro), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
