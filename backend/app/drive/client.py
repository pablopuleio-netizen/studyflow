"""Lectura de Drive separada de Calendar. No abre el navegador ni usa el token de Calendar."""

import json
import unicodedata
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
CREDENTIALS = BACKEND_ROOT / "secrets" / "google_credentials.json"
TOKEN = BACKEND_ROOT / "secrets" / "google_drive_token.json"
CALENDAR_TOKEN = BACKEND_ROOT / "secrets" / "google_token.json"

# metadata no descarga DOCX ni XLSX. drive.readonly lee el archivo indicado.
# No incluye escritura: no se crean ni se modifican copias en Drive.
SCOPES = (
    "https://www.googleapis.com/auth/drive.metadata.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/documents.readonly",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
)


def estado(token: Path = TOKEN) -> dict:
    if TOKEN.is_file() and TOKEN.resolve() == CALENDAR_TOKEN.resolve():
        return _no("el token de Drive no puede ser el de Calendar")
    if not CREDENTIALS.is_file():
        return _no("faltan las credenciales OAuth del proyecto")
    if not token.is_file():
        return _no("falta la autorización de Drive")
    try:
        payload = json.loads(token.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return _no("el token de Drive no se puede leer")
    if payload.get("revocado") or payload.get("vencido"):
        return _no("el token de Drive está vencido o revocado")
    concedidos = set(payload.get("scopes") or [])
    faltan = [scope for scope in SCOPES if scope not in concedidos]
    if faltan:
        return _no("la autorización de Drive no tiene el alcance de lectura")
    return {"conectado": True, "mensaje": None, "alcances": list(SCOPES)}


def _no(mensaje: str) -> dict:
    return {"conectado": False, "mensaje": mensaje, "alcances": list(SCOPES)}


def id_desde_enlace(enlace: str) -> str:
    texto = (enlace or "").strip()
    marcador = "/d/"
    if marcador in texto:
        return texto.split(marcador, 1)[1].split("/", 1)[0]
    if "id=" in texto:
        return texto.split("id=", 1)[1].split("&", 1)[0]
    raise ValueError("el enlace no identifica un archivo")


def filas_de_tabla(filas: list[list[str]]) -> list[dict]:
    if not filas:
        return []
    alias = {"procedimiento": "procedimiento", "orden": "orden", "condicion": "condicion", "instrucciones": "instrucciones", "dato fuente": "dato_fuente"}
    encabezados = [alias.get(normalizar(celda), normalizar(celda)) for celda in filas[0]]
    columnas = {nombre: indice for indice, nombre in enumerate(encabezados)}
    if "procedimiento" not in columnas:
        raise ValueError("la hoja no tiene una columna Procedimiento")
    salida = []
    for numero, fila in enumerate(filas[1:], start=1):
        nombre = _celda(fila, columnas.get("procedimiento"))
        if not nombre:
            continue
        salida.append({
            "orden": _entero(_celda(fila, columnas.get("orden"))) or numero,
            "procedimiento": nombre,
            "condicion": _celda(fila, columnas.get("condicion")),
            "instrucciones": _celda(fila, columnas.get("instrucciones")),
            "dato_fuente": _celda(fila, columnas.get("dato_fuente")),
        })
    return salida


def comparar(drive: list[dict], alpha: list[str]) -> dict:
    def clave(texto: str) -> str:
        return normalizar(texto)
    por_drive = {clave(fila["procedimiento"]): fila for fila in drive}
    por_alpha = {clave(titulo): titulo for titulo in alpha}
    coincidencias = []
    for nombre, fila in por_drive.items():
        if nombre in por_alpha:
            coincidencias.append({"drive": fila["procedimiento"], "alpha": por_alpha[nombre], "orden_drive": fila["orden"]})
    return {
        "coincidencias": coincidencias,
        "solo_drive": [fila["procedimiento"] for nombre, fila in por_drive.items() if nombre not in por_alpha],
        "solo_alpha": [titulo for nombre, titulo in por_alpha.items() if nombre not in por_drive],
        "borrador": drive,
        "aprobado": False,
        "impresion": False,
    }


MIME_SHEET = "application/vnd.google-apps.spreadsheet"
MIME_DOC = "application/vnd.google-apps.document"


REDIRECT_URI = "http://localhost:8000/api/drive/callback"
STATE = BACKEND_ROOT / "secrets" / "google_drive_oauth_state.json"


def enlace_de_consentimiento() -> str:
    """Arma la URL oficial. No abre el navegador ni acepta permisos."""
    if not CREDENTIALS.is_file():
        raise RuntimeError("faltan las credenciales OAuth del proyecto")
    from google_auth_oauthlib.flow import InstalledAppFlow

    flujo = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS), list(SCOPES))
    flujo.redirect_uri = REDIRECT_URI
    url, state = flujo.authorization_url(access_type="offline", prompt="consent")
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"state": state}), encoding="utf-8")
    return url


def completar_autorizacion(code: str, state: str) -> None:
    if not STATE.is_file():
        raise RuntimeError("no hay una autorización de Drive en curso")
    guardado = json.loads(STATE.read_text(encoding="utf-8")).get("state")
    if not state or state != guardado:
        raise RuntimeError("la respuesta de Google no coincide con la solicitud")
    from google_auth_oauthlib.flow import InstalledAppFlow

    flujo = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS), list(SCOPES))
    flujo.redirect_uri = REDIRECT_URI
    flujo.fetch_token(code=code)
    TOKEN.parent.mkdir(parents=True, exist_ok=True)
    TOKEN.write_text(flujo.credentials.to_json(), encoding="utf-8")


def resumir_documento(enlace: str, metadatos: dict, filas: list[list[str]], formularios_alpha: list[str]) -> dict:
    id_desde_enlace(enlace)
    mime = metadatos.get("mimeType")
    if mime not in {MIME_SHEET, MIME_DOC}:
        raise ValueError("el archivo no es un Google Doc ni una Google Sheet")
    if metadatos.get("acceso") == "denegado":
        raise PermissionError("sin acceso al documento")
    if not metadatos.get("id"):
        raise FileNotFoundError("el documento no existe")
    return {
        "tipo": "sheet" if mime == MIME_SHEET else "doc",
        "modificado": metadatos.get("modifiedTime"),
        "archivo": metadatos.get("id"),
        **comparar(filas_de_tabla(filas), formularios_alpha),
    }


def _servicio():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    return build("drive", "v3", credentials=Credentials.from_authorized_user_file(str(TOKEN)), cache_discovery=False)


def buscar_archivos(nombres: list[str]) -> list[dict]:
    """Busca por nombre exacto. Solo metadatos."""
    servicio = _servicio()
    salida = []
    for nombre in nombres:
        consulta = "name contains '%s' and trashed = false" % nombre.replace("'", "\\'")
        resultado = servicio.files().list(q=consulta, fields="files(id,name,mimeType,modifiedTime)", pageSize=5, corpora="allDrives", includeItemsFromAllDrives=True, supportsAllDrives=True).execute()
        for archivo in resultado.get("files") or []:
            salida.append({"id": archivo["id"], "nombre": archivo["name"], "mime": archivo["mimeType"], "modificado": archivo.get("modifiedTime")})
    return salida


def normalizar(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto or "")
    sin_acentos = "".join(caracter for caracter in base if not unicodedata.combining(caracter))
    return " ".join(sin_acentos.casefold().split())


def _celda(fila: list[str], indice: int | None) -> str:
    if indice is None or indice >= len(fila):
        return ""
    return str(fila[indice]).strip()


def _entero(texto: str) -> int | None:
    try:
        return int(texto)
    except (TypeError, ValueError):
        return None
