"""Autorización local de Google Calendar. No imprime credenciales ni eventos."""

from .google_client import NOT_CONNECTED, default_client


def main() -> None:
    client = default_client()
    if not client.credentials_file.is_file():
        raise SystemExit(NOT_CONNECTED)
    print("Abriendo el navegador para autorizar Calendar en solo lectura...", flush=True)
    client._service()
    calendars = client.list_calendars()
    print(f"token={'ok' if client.token_file.is_file() else 'missing'}", flush=True)
    print(f"calendars={len(calendars)}", flush=True)
    for item in calendars:
        print(f"- {item['nombre']} | enabled={str(item['enabled']).lower()}", flush=True)


if __name__ == "__main__":
    main()
