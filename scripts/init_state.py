"""Operator-only initialization; never downloads or starts anything."""
import argparse
import os
from pathlib import Path
import secrets

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory")
    args = parser.parse_args()
    root = Path(args.directory)
    root.mkdir(parents=True, exist_ok=True)
    for name in ("web", "runtime"):
        path = root / name
        if path.is_symlink():
            raise ValueError("No se admite estado mediante enlace simbolico.")
        path.mkdir(exist_ok=True)
    token = root / "admin-token"
    try:
        descriptor = os.open(token, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("Clave existente conservada.")
    else:
        with os.fdopen(descriptor, "w") as output:
            output.write(secrets.token_hex(32) + "\n")
    print("Estado inicializado. Clave administrativa en", token)
