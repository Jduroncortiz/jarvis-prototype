"""Offline interactive first administrator. Never accepts passwords in argv."""
import argparse
import getpass
import os
import sys
from jarvis.auth import AuthStore
from jarvis.state import StateStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--state-dir", default=os.getenv("JARVIS_STATE_DIR"))
    args = parser.parse_args()
    if not args.state_dir:
        parser.error("--state-dir requerido")
    auth = AuthStore(StateStore(args.state_dir))
    if auth.ready:
        print("Migración v1 ya aplicada; cuentas e historial sin cambios.")
        return
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise SystemExit("Terminal interactiva requerida; no usar pipes ni Compose -T.")
    name = input("Primer administrador (usuario): ")
    secret = getpass.getpass("Contraseña (12..256 caracteres): ")
    if secret != getpass.getpass("Repetir contraseña: "):
        raise SystemExit("Contraseñas distintas; sin cambios.")
    confirmed = input("¿Asignar TODO el historial existente a este administrador? Escribir ASIGNAR: ") == "ASIGNAR"
    backup = auth.bootstrap(name, secret, assign_legacy=confirmed)
    print(f"Migración v1 aplicada. Respaldo previo: {backup}. No compartir este archivo.")


if __name__ == "__main__":
    main()
