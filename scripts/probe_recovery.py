"""Physical cancellation/timeout probe; operator runs inside runtime container."""
import argparse
from http.client import HTTPConnection
import json
import threading
import time
import os
from uuid import uuid4


def call(host, port, path, payload=None, request_id="", timeout=130):
    connection = HTTPConnection(host, port, timeout=timeout)
    try:
        connection.request("POST" if payload is not None else "GET", path,
                           json.dumps(payload) if payload is not None else None,
                           {"Content-Type": "application/json", "X-Request-ID": request_id})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def ready():
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        status, health = call("127.0.0.1", 8081, "/health", timeout=3)
        if status == 200:
            return health
        time.sleep(1)
    raise RuntimeError("El runtime no recupero readiness en 120 s")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("cancel", "timeout"), required=True)
    args = parser.parse_args()
    before = ready()["restarts"]
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from jarvis.models.profiles import DEFAULT_PROFILE, load_profile
    from jarvis.models.local import SYSTEM_MESSAGE
    profile_id = os.getenv("JARVIS_MODEL_PROFILE", DEFAULT_PROFILE)
    profile = load_profile(profile_id)
    if args.mode == "cancel":
        request_id = str(uuid4())
        result = {}
        def generate():
            try:
                result["upstream"] = call("127.0.0.1", 8081, "/v1/chat/completions",
                    profile.payload("Explica en espanol como funciona una bicicleta en 100 palabras.", SYSTEM_MESSAGE), request_id)
            except Exception as error:
                result["upstream_error"] = str(error)
        thread = threading.Thread(target=generate, daemon=True)
        thread.start()
        cancelled = False
        for _ in range(100):
            _, response = call("127.0.0.1", 8081, "/cancel", {"request_id": request_id})
            if response.get("cancelled"):
                cancelled = True
                break
            time.sleep(.01)
        thread.join(5)
        if not cancelled or thread.is_alive():
            raise RuntimeError("No se confirmo cancelacion y cierre de la peticion")
    else:
        start = time.monotonic()
        status, payload = call("jarvis-web", 8080, "/api/chat", {
            "message": "Explica en espanol como funciona una bicicleta en 100 palabras."})
        result = {"status": status, "elapsed_seconds": time.monotonic() - start, "response": payload}
        if status != 504:
            raise RuntimeError(f"Esperado 504 con JARVIS_MODEL_TIMEOUT=0.2, recibido {status}")
    after = ready()["restarts"]
    if after <= before:
        raise RuntimeError("No se confirmo reinicio del proceso propio tras cancelacion")
    # Recovery uses the actual provider with normal timeout, even if web timeout is shortened.
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from jarvis.models.base import ModelRequest
    from jarvis.models.local import LocalProvider
    recovered = LocalProvider(host="127.0.0.1", profile_id=profile_id).generate(ModelRequest(str(uuid4()), "Responde solo hola."))
    print(json.dumps({"mode": args.mode, "profile": profile.summary(), "restarts_before": before, "restarts_after": after,
                      "recovered_reply": recovered.text, **result}, ensure_ascii=True))


if __name__ == "__main__":
    main()
