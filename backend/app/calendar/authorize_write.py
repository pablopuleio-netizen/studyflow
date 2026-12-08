"""Autorización CLI del token de escritura de Calendar por Study Coordinator.

Preferí el flujo del navegador desde Coordinación (POST /api/clinical/calendar/conectar).
Este módulo queda para laboratorio:

  python -m app.calendar.authorize_write --usuario-id 12

Cada SC guarda su propio token en secrets/google_calendar_write_tokens/{usuario_id}.json
y la cuenta Google autorizada queda vinculada a ese SC en StudyFlow.
"""

from __future__ import annotations

import argparse

from sqlalchemy import select

from ..clinical.database import SessionLocal, fijar_centro
from ..clinical.models import Centro, Usuario
from .write_client import (
    SIN_ESCRITURA_CONECTADA,
    CalendarWriteClient,
    guardar_vinculo_google,
    token_path_para_usuario,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Autorizar escritura Calendar por SC")
    parser.add_argument("--usuario-id", type=int, required=True, help="ID del Study Coordinator en StudyFlow")
    args = parser.parse_args()
    client = CalendarWriteClient(usuario_id=args.usuario_id)
    if not client.credentials_file.is_file():
        raise SystemExit("Falta secrets/google_credentials.json")
    print(
        f"Abriendo el navegador para autorizar Calendar (events) como SC usuario_id={args.usuario_id}…",
        flush=True,
    )
    print(f"Token destino: {token_path_para_usuario(args.usuario_id)}", flush=True)
    service = client._service(allow_interactive=True)
    if not client.connected():
        raise SystemExit(SIN_ESCRITURA_CONECTADA)
    cuenta = client.cuenta_google_del_servicio(service)
    if not cuenta:
        raise SystemExit("no se pudo leer la cuenta Google autorizada")
    guardar_vinculo_google(args.usuario_id, cuenta)
    session = SessionLocal()
    try:
        usuario = session.get(Usuario, args.usuario_id)
        if usuario is None:
            raise SystemExit(f"no existe el usuario StudyFlow {args.usuario_id}")
        usuario.cuenta_google_calendar = cuenta
        centro = session.scalar(select(Centro).where(Centro.codigo == "82687"))
        if centro is not None:
            fijar_centro(session, centro.id)
        session.commit()
    finally:
        session.close()
    print(f"token_write=ok cuenta_google={cuenta} usuario_id={args.usuario_id}", flush=True)
    print("Vinculado: esta cuenta Google queda asociada solo a este SC. Drive/Screening en solo lectura.", flush=True)


if __name__ == "__main__":
    main()
