"""Explicit install step; never invoked by Jarvis or tests."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jarvis.models.profiles import load_profile, verify_artifact


def download(profile, directory, opener=urllib.request.urlopen):
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / profile.model_file
    if target.exists():
        verify_artifact(target, profile.model_bytes, profile.model_sha256)
        return {"file": str(target), "status": "reused", "profile": profile.summary()}
    url = f"https://huggingface.co/{profile.repository}/resolve/{profile.revision}/{profile.model_file}"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=f".{profile.id}-", suffix=".download", dir=directory,
                                         delete=False) as output:
            temporary = Path(output.name)
            with opener(url, timeout=60) as source:
                size = 0
                while block := source.read(1024 * 1024):
                    size += len(block)
                    if size > profile.model_bytes:
                        raise ValueError("El archivo descargado supera el tamano esperado.")
                    output.write(block)
        verify_artifact(temporary, profile.model_bytes, profile.model_sha256)
        temporary.chmod(0o644)
        try:
            os.link(temporary, target)  # Atomic no-clobber publication on the same filesystem.
        except FileExistsError:
            verify_artifact(target, profile.model_bytes, profile.model_sha256)
        return {"file": str(target), "status": "verified", "profile": profile.summary()}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--profile", required=True)
    args = parser.parse_args()
    print(json.dumps(download(load_profile(args.profile), args.directory)))


if __name__ == "__main__":
    main()
