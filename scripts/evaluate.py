"""Local measurement only: separate raw-runtime TTFT from full Jarvis latency."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from jarvis.models.local import LocalProvider, MODEL_NAME, SYSTEM_MESSAGE


def summarize(records):
    summary = {"samples": len(records), "errors": sum("error" in r for r in records),
               "truncated": sum(r.get("truncated", False) for r in records)}
    for field in ("runtime_ttft_seconds", "runtime_total_seconds", "api_chat_seconds"):
        values = sorted(r[field] for r in records if r.get(field) is not None)
        if values:
            summary[field] = {"n": len(values), "median": statistics.median(values),
                              "p95": values[math.ceil(len(values) * .95) - 1], "max": max(values)}
    return summary


def measure(provider, target, prompt):
    start = time.monotonic()
    if target == "chat":
        result = provider._json("POST", "/api/chat", {"message": prompt}, start + 130)
        if result.get("mode") != "local-cpu":
            raise ValueError("La evaluacion real exige proveedor local-cpu, no fake-test.")
        return {"api_chat_seconds": time.monotonic() - start, "reply": result["reply"],
                "usage": result["usage"], "finish_reason": result["finish_reason"],
                "truncated": result["truncated"]}
    payload = {"model": MODEL_NAME, "messages": [
        {"role": "system", "content": SYSTEM_MESSAGE}, {"role": "user", "content": prompt}],
        "temperature": 0, "seed": 42, "max_tokens": 128, "stream": True,
        "stream_options": {"include_usage": True}, "cache_prompt": False}
    first = None
    text = []
    usage = None
    reason = None
    with provider._connection(start + 120) as connection:
        connection.request("POST", "/v1/chat/completions", json.dumps(payload), {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"runtime HTTP {response.status}")
        while line := response.readline(65537):
            if len(line) > 65536:
                raise ValueError("SSE demasiado grande")
            if not line.startswith(b"data: "):
                continue
            data = line[6:].strip()
            if data == b"[DONE]":
                break
            event = json.loads(data)
            if event.get("usage"):
                usage = event["usage"]
            for choice in event.get("choices", []):
                content = choice.get("delta", {}).get("content")
                if content:
                    if first is None:
                        first = time.monotonic() - start
                    text.append(content)
                if choice.get("finish_reason"):
                    reason = choice["finish_reason"]
    if usage is None or reason is None or first is None:
        raise ValueError("Stream incompleto: faltan contenido, uso real o finish_reason")
    return {"runtime_ttft_seconds": first, "runtime_total_seconds": time.monotonic() - start,
            "reply": "".join(text), "usage": usage, "finish_reason": reason,
            "truncated": reason == "length"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=("runtime", "chat"), required=True)
    parser.add_argument("--suite", choices=("quality", "performance"), default="quality")
    parser.add_argument("--jarvis-sha", required=True)
    parser.add_argument("--threads", choices=(4, 8), type=int, default=4)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    cases_file = root / "evaluation/spanish-cases.json"
    rubric_file = root / "evaluation/rubric.md"
    cases = json.loads(cases_file.read_text())["cases"]
    if args.suite == "performance":
        # Fixed synthetic text, two sizes; actual template/token counts are recorded.
        cases = [{"id": f"P{i + 1:02}", "prompt":
                  "Resume en espanol en unas 100 palabras este texto ficticio: " +
                  "El taller abre a las nueve y repara bicicletas. " * (6 if i < 10 else 27),
                  "expected": "resumen sintetico", "group": "performance"} for i in range(20)]
    provider = LocalProvider(host="127.0.0.1", port=8082 if args.target == "runtime" else 8080)
    metadata = {"type": "metadata", "date": datetime.now(timezone.utc).isoformat(),
                "target": args.target, "suite": args.suite, "jarvis_sha": args.jarvis_sha,
                "lock": json.loads((root / "config/local-cpu-lock.json").read_text()),
                "threads": args.threads,
                "cases_sha256": hashlib.sha256(cases_file.read_bytes()).hexdigest(),
                "rubric_sha256": hashlib.sha256(rubric_file.read_bytes()).hexdigest()}
    print(json.dumps(metadata), flush=True)
    for i in range(3):
        try:
            result = measure(provider, args.target, "Responde solo hola.")
        except Exception as error:
            result = {"error": str(error)}
        print(json.dumps({"type": "warmup", "id": i, **result}, ensure_ascii=True), flush=True)
    records = []
    for case in cases:
        start = time.monotonic()
        try:
            result = measure(provider, args.target, case["prompt"])
        except Exception as error:
            result = {"error": str(error), "elapsed_seconds": time.monotonic() - start}
        record = {"type": "sample", **case, **result}
        records.append(record)
        print(json.dumps(record, ensure_ascii=True), flush=True)
    print(json.dumps({"type": "summary", **summarize(records)}), flush=True)
    if any("error" in r for r in records):
        sys.exit(1)


if __name__ == "__main__":
    main()
