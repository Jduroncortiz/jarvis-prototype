"""Configure and fail the build if CPU settings are ignored or contradicted."""
import json
import argparse
from pathlib import Path
import re
import shlex
import subprocess


def audit(build: Path, expected: dict):
    cache = {}
    for line in (build / "CMakeCache.txt").read_text().splitlines():
        match = re.match(r"([^:#]+):([^=]+)=(.*)", line)
        if match:
            cache[match[1]] = (match[2], match[3])
    for name, value in expected.items():
        if cache.get(name) != ("BOOL", value):
            raise ValueError(f"Ignored or incorrect CMake option: {name}")
    commands = json.loads((build / "compile_commands.json").read_text())
    flags = [flag for command in commands for flag in shlex.split(command["command"])]
    forbidden = ("-march=", "-mcpu=", "-mavx2", "-mavx512", "-mfma", "-mbmi", "-mf16c", "-mamx", "-mavxvnni")
    if any(flag.startswith(forbidden) for flag in flags):
        raise ValueError("Unsupported CPU flag in compile commands")
    if "-mavx" not in flags or "-msse4.2" not in flags:
        raise ValueError("AVX/SSE4.2 were not applied")
    for command in commands:
        if "ggml-cpu" in command["file"] and not "cpu-feats" in command["file"]:
            local_flags = shlex.split(command["command"])
            if "-mavx" not in local_flags:
                raise ValueError("CPU compilation lacks AVX")
    return {"options": expected, "commands_checked": len(commands),
            "cpu_flags": sorted({f for f in flags if f.startswith("-m")})}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="/source")
    parser.add_argument("--build", default="/build")
    parser.add_argument("--lock", default="/app/config/local-cpu-lock.json")
    parser.add_argument("--cmake", default="cmake")
    args = parser.parse_args()
    lock = json.loads(Path(args.lock).read_text())
    actual = subprocess.check_output(["git", "-C", args.source, "rev-parse", "HEAD"], text=True).strip()
    if actual != lock["llama_commit"]:
        raise ValueError("Runtime commit mismatch")
    subprocess.run(["git", "-C", args.source, "diff", "--quiet", "HEAD"], check=True)
    subprocess.run([args.cmake, "-S", args.source, "-B", args.build,
                    "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"] +
                   [f"-D{k}={v}" for k, v in lock["cmake"].items()], check=True)
    report = audit(Path(args.build), lock["cmake"])
    report["llama_commit"] = actual
    Path(args.build, "cpu-audit.json").write_text(json.dumps(report, indent=2))
    subprocess.run([args.cmake, "--build", args.build, "--target", "llama-server", "llama-bench", "-j", "4"], check=True)
