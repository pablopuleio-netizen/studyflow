"""Solo heartbeat: no toma el trabajo #4."""
import urllib.error
import urllib.request


def post(path: str, usuario: str) -> tuple[int, str]:
    req = urllib.request.Request(
        "http://127.0.0.1:8000" + path,
        data=b"{}",
        headers={"Content-Type": "application/json", "X-Usuario-Id": usuario},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


def main() -> None:
    code, body = post("/api/clinical/sincronizacion/extension/heartbeat", "7")
    print("hb7", code, body[:300])


if __name__ == "__main__":
    main()
