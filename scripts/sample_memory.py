"""Read-only sampling inside the CPU container, no Docker socket required."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import os


def values(path):
    result = {}
    for line in Path(path).read_text().splitlines():
        fields = line.replace(":", "").split()
        if len(fields) >= 2 and fields[1].isdigit():
            result[fields[0]] = int(fields[1])
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=int, default=600)
    args = parser.parse_args()
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from jarvis.models.profiles import load_profile, DEFAULT_PROFILE
    profile = load_profile(os.getenv("JARVIS_MODEL_PROFILE", DEFAULT_PROFILE))
    deadline = time.monotonic() + args.seconds
    while time.monotonic() < deadline:
        rss = 0
        for process in Path("/proc").iterdir():
            if process.name.isdigit():
                try:
                    if b"/opt/llama/llama-server" in (process / "cmdline").read_bytes():
                        rss += values(process / "status").get("VmRSS", 0)
                except (OSError, ProcessLookupError):
                    pass
        memory = values("/proc/meminfo")
        record = {"date": datetime.now(timezone.utc).isoformat(), "runtime_rss_kib": rss,
                  "profile_id": profile.id, "model_revision": profile.revision,
                  "model_sha256": profile.model_sha256,
                  "host_mem_available_kib": memory.get("MemAvailable"),
                  "host_swap_free_kib": memory.get("SwapFree")}
        current = Path("/sys/fs/cgroup/memory.current")
        if current.exists():
            record["container_memory_bytes"] = int(current.read_text())
            record["container_memory_stat"] = values("/sys/fs/cgroup/memory.stat")
        print(json.dumps(record), flush=True)
        time.sleep(1)


if __name__ == "__main__":
    main()
