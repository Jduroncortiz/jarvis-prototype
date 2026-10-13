"""Explicit synthetic physical probe; prints metrics, never reply text or keys."""
import argparse
from http.client import HTTPConnection, HTTPSConnection
from http.cookies import SimpleCookie
import getpass
import json
import time
import sys
from urllib.parse import urlsplit


def probe(base, username, password):
    target = urlsplit(base)
    if target.scheme not in ("http", "https") or target.hostname not in ("jarvis.home", "127.0.0.1") or target.path or target.query or target.fragment or target.username:
        raise ValueError("Origen de Jarvis no permitido.")
    headers = {"Origin": base, "Content-Type": "application/json"}
    connection_type = HTTPSConnection if target.scheme == "https" else HTTPConnection
    port = target.port or (443 if target.scheme == "https" else 80)
    connection = connection_type(target.hostname, port, timeout=150)
    try:
        connection.request("POST", "/api/login", json.dumps({"username": username, "password": password}), headers)
        response = connection.getresponse()
        actor = json.loads(response.read(65537))
        if response.status != 200:
            raise ValueError("No se pudo iniciar sesion.")
        cookie = SimpleCookie(response.getheader("Set-Cookie"))
        headers.update({"Cookie": "jarvis_session=" + cookie["jarvis_session"].value,
                        "X-CSRF-Token": actor["csrf"]})
        connection.close()
        connection = connection_type(target.hostname, port, timeout=150)
        connection.request("POST", "/api/conversations", json.dumps({"title": "Validacion sintetica streaming"}), headers)
        response = connection.getresponse()
        conversation = json.loads(response.read(65537))
        if response.status != 201:
            raise ValueError("No se pudo crear conversacion de prueba.")
        identifier = conversation["id"]
        connection.close()
        started, first_delta, final = time.monotonic(), None, None
        connection = connection_type(target.hostname, port, timeout=150)
        connection.connect()
        active_socket = connection.sock
        connection.request("POST", f"/api/conversations/{identifier}/stream", json.dumps({
            "message": "Explica en espanol de forma desarrollada cinco diferencias entre RAM y SSD, con ejemplos y una conclusion."}), headers)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError("Stream no disponible.")
        headers_seconds = time.monotonic()-started
        while True:
            remaining = 150 - (time.monotonic()-started)
            if remaining <= 0:
                raise TimeoutError("Plazo de prueba agotado.")
            active_socket.settimeout(remaining)
            line = response.readline(65537)
            if len(line) > 65536:
                raise ValueError("Evento excesivo.")
            if not line:
                break
            if not line.startswith(b"data: "):
                continue
            event = json.loads(line[6:])
            if event["type"] == "delta" and event.get("text") and first_delta is None:
                first_delta = time.monotonic()-started
            if event["type"] == "done":
                final = event
        if final is None:
            raise ValueError("Stream incompleto.")
        return {"conversation_id": identifier, "http_headers_seconds": headers_seconds,
                "chat_first_content_seconds": first_delta, "chat_complete_seconds": time.monotonic()-started,
                "finish_reason": final["finish_reason"], "usage": final.get("usage"),
                "truncated": final.get("truncated", False), "error_code": final.get("code")}
    finally:
        connection.close()
        if "Cookie" in headers:
            connection = connection_type(target.hostname, port, timeout=5)
            try:
                connection.request("POST", "/api/logout", "{}", headers)
                response = connection.getresponse()
                response.read(65537)
                response.close()
            finally:
                connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://jarvis.home")
    parser.add_argument("--user", required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        parser.error("Terminal interactiva requerida para la contrasena.")
    print(json.dumps(probe(args.base, args.user, getpass.getpass("Contrasena: "))))
