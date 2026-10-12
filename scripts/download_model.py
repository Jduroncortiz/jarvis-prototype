"""Explicit install step; never invoked by Jarvis or tests."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    lock = json.loads((Path(__file__).resolve().parents[1] / "config/local-cpu-lock.json").read_text())
    args.directory.mkdir(parents=True, exist_ok=True)
    target = args.directory / lock["model_file"]
    temporary = target.with_suffix(".download")
    url = f"https://huggingface.co/{lock['model_repository']}/resolve/{lock['model_revision']}/{lock['model_file']}"
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(url, timeout=60) as source, temporary.open("wb") as output:
            while block := source.read(1024 * 1024):
                output.write(block)
                digest.update(block)
                size += len(block)
        if digest.hexdigest() != lock["model_sha256"] or size != lock["model_bytes"]:
            raise ValueError("El modelo descargado no coincide con el lock.")
        temporary.replace(target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    print(json.dumps({"file": str(target), "sha256": digest.hexdigest(), "bytes": size}))


if __name__ == "__main__":
    main()
