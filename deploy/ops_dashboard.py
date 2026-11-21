import datetime
import json
import os
from pathlib import Path
from typing import Any

import docker
import httpx
import psutil
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

app = FastAPI(title="Jarvis Ops Dashboard")

OPENCLAW_DIR = Path(os.getenv("OPENCLAW_DIR", "/host-openclaw"))
OPENHANDS_DIR = Path(os.getenv("OPENHANDS_DIR", "/host-openhands"))
JARVIS_AI_URL = os.getenv("JARVIS_AI_URL", "https://jarvis.home")
JARVIS_OPENHANDS_URL = os.getenv("JARVIS_OPENHANDS_URL", "http://jarvis.home:3000")


def read_env_file(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        return data
    for line in path.read_text(errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")
    return data


@app.get("/api/system")
def get_system() -> dict[str, Any]:
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    temps = {}
    try:
        for name, entries in (psutil.sensors_temperatures() or {}).items():
            if entries:
                temps[name] = round(entries[0].current, 1)
    except Exception:
        pass

    containers = []
    exited_sandboxes = 0
    try:
        client = docker.from_env()
        for c in client.containers.list(all=True):
            is_sb = c.name.startswith("oh-agent-server-")
            if is_sb and c.status != "running":
                exited_sandboxes += 1
            containers.append({
                "name": c.name,
                "status": c.status,
                "image": c.image.tags[0] if c.image.tags else c.image.short_id,
                "is_sandbox": is_sb,
            })
        containers.sort(key=lambda x: (x["is_sandbox"], x["status"] != "running", x["name"]))
    except Exception as e:
        containers = [{"name": "docker-error", "status": str(e), "image": "", "is_sandbox": False}]

    return {
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "load_avg": [round(x, 2) for x in os.getloadavg()],
        "ram_used_gb": round(mem.used / (1024**3), 2),
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "ram_percent": mem.percent,
        "disk_used_gb": round(disk.used / (1024**3), 1),
        "disk_total_gb": round(disk.total / (1024**3), 1),
        "disk_percent": disk.percent,
        "temps": temps,
        "exited_sandboxes": exited_sandboxes,
        "containers": containers,
    }


@app.post("/api/docker/prune-sandboxes")
def prune_sandboxes() -> dict[str, Any]:
    removed = 0
    client = docker.from_env()
    for c in client.containers.list(all=True):
        if c.name.startswith("oh-agent-server-") and c.status != "running":
            c.remove()
            removed += 1
    return {"removed": removed}


@app.get("/api/quotas")
async def get_quotas() -> dict[str, Any]:
    env = read_env_file(OPENCLAW_DIR / ".env")
    or_key = env.get("OPENROUTER_API_KEY", "")
    openrouter: dict[str, Any] = {"configured": bool(or_key)}

    if or_key:
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                r = await client.get(
                    "https://openrouter.ai/api/v1/auth/key",
                    headers={"Authorization": f"Bearer {or_key}"},
                )
                if r.status_code == 200:
                    d = r.json().get("data", {})
                    openrouter.update({
                        "usage": d.get("usage", 0),
                        "usage_daily": d.get("usage_daily", 0),
                        "limit": d.get("limit"),
                        "is_free_tier": d.get("is_free_tier", True),
                    })
                else:
                    openrouter["error"] = f"HTTP {r.status_code}"
        except Exception as e:
            openrouter["error"] = str(e)

    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    log_file = OPENCLAW_DIR / "logs" / f"openclaw-{today}.log"
    gemini_stats = {"date_utc": today, "requests": {}, "rate_limits_429": {}, "fallbacks": 0}
    if log_file.exists():
        for line in log_file.read_text(errors="ignore").splitlines():
            if "provider=google" in line and "model=" in line:
                for tok in line.split():
                    if tok.startswith("model="):
                        m = tok.split("=", 1)[1].strip('",')
                        gemini_stats["requests"][m] = gemini_stats["requests"].get(m, 0) + 1
                        if "status=429" in line:
                            gemini_stats["rate_limits_429"][m] = gemini_stats["rate_limits_429"].get(m, 0) + 1
                        break
            elif '"event":"model_fallback_decision"' in line and '"decision":"candidate_succeeded"' in line:
                gemini_stats["fallbacks"] += 1

    return {"openrouter": openrouter, "openclaw_gemini_today": gemini_stats}


@app.get("/api/config")
def get_config() -> dict[str, Any]:
    oh_settings = OPENHANDS_DIR / "settings.json"
    oh_profiles: dict[str, str] = {}
    oh_active = None
    if oh_settings.exists():
        d = json.loads(oh_settings.read_text())
        lp = d.get("llm_profiles", {})
        oh_active = lp.get("active")
        for name, cfg in lp.get("profiles", {}).items():
            oh_profiles[name] = cfg.get("model", "unknown")

    oc_file = OPENCLAW_DIR / "openclaw.json"
    oc_model = {}
    if oc_file.exists():
        raw = json.loads(oc_file.read_text())
        def find_model(obj):
            if isinstance(obj, dict):
                if "model" in obj and isinstance(obj["model"], dict) and "primary" in obj["model"]:
                    return obj["model"]
                for v in obj.values():
                    res = find_model(v)
                    if res:
                        return res
            elif isinstance(obj, list):
                for item in obj:
                    res = find_model(item)
                    if res:
                        return res
            return None
        oc_model = find_model(raw) or {}

    return {
        "openhands": {"active": oh_active, "profiles": oh_profiles},
        "openclaw": oc_model,
    }


class ProfileSwitch(BaseModel):
    profile: str


@app.post("/api/config/openhands-profile")
def switch_openhands_profile(body: ProfileSwitch) -> dict[str, Any]:
    oh_settings = OPENHANDS_DIR / "settings.json"
    if not oh_settings.exists():
        raise HTTPException(404, "OpenHands settings.json not found")
    d = json.loads(oh_settings.read_text())
    profiles = d.get("llm_profiles", {}).get("profiles", {})
    if body.profile not in profiles:
        raise HTTPException(400, f"Unknown profile: {body.profile}")
    d["llm_profiles"]["active"] = body.profile
    d["agent_settings"]["llm"] = profiles[body.profile]
    oh_settings.write_text(json.dumps(d, indent=2))
    return {"active": body.profile, "model": profiles[body.profile].get("model")}


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Jarvis Ops Dashboard</title>
<style>
  :root {{ --bg:#0d1117; --card:#161b22; --border:#30363d; --text:#e6edf3; --muted:#8b949e; --accent:#2f81f7; --ok:#3fb950; --err:#f85149; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); }}
  header {{ display:flex; align-items:center; justify-content:space-between; padding:14px 24px; background:var(--card); border-bottom:1px solid var(--border); flex-wrap:wrap; gap:12px; }}
  header h1 {{ margin:0; font-size:1.1rem; }}
  nav {{ display:flex; gap:10px; flex-wrap:wrap; }}
  nav a {{ color:var(--text); text-decoration:none; padding:7px 14px; border:1px solid var(--border); border-radius:6px; font-size:.9rem; background:#21262d; }}
  nav a:hover {{ border-color:var(--accent); }}
  nav a.active {{ background:var(--accent); border-color:var(--accent); }}
  main {{ max-width:1200px; margin:24px auto; padding:0 20px; display:grid; gap:20px; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:18px; }}
  .card h2 {{ margin:0 0 12px; font-size:1rem; color:var(--muted); text-transform:uppercase; letter-spacing:.04em; }}
  .metric {{ display:flex; justify-content:space-between; padding:6px 0; border-bottom:1px solid #21262d; font-size:.95rem; }}
  .metric:last-child {{ border-bottom:none; }}
  .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:.78rem; font-weight:600; }}
  .running {{ background:rgba(63,185,80,.15); color:var(--ok); }}
  .exited {{ background:rgba(248,81,73,.15); color:var(--err); }}
  button {{ background:#21262d; color:var(--text); border:1px solid var(--border); border-radius:6px; padding:7px 12px; cursor:pointer; font-size:.85rem; }}
  button:hover {{ border-color:var(--accent); }}
  .row {{ display:flex; justify-content:space-between; align-items:center; gap:8px; padding:7px 0; border-bottom:1px solid #21262d; font-size:.88rem; }}
  .row:last-child {{ border-bottom:none; }}
  .muted {{ color:var(--muted); font-size:.82rem; }}
</style>
</head>
<body>
<header>
  <h1>Jarvis Home — Ops &amp; Quotas</h1>
  <nav>
    <a href="{JARVIS_AI_URL}">Jarvis Local AI</a>
    <a href="{JARVIS_OPENHANDS_URL}" target="_blank">OpenHands</a>
    <a href="/" class="active">System &amp; Quotas</a>
  </nav>
</header>
<main>
  <section class="card"><h2>System Performance</h2><div id="sys">Loading…</div></section>
  <section class="card"><h2>API Quotas ($0 Tier)</h2><div id="quotas">Loading…</div></section>
  <section class="card"><h2>LLM Configuration</h2><div id="cfg">Loading…</div></section>
  <section class="card" style="grid-column:1/-1">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
      <h2 style="margin:0">Docker Containers</h2>
      <button onclick="pruneSandboxes()" id="prune-btn">Prune Exited Sandboxes</button>
    </div>
    <div id="containers">Loading…</div>
  </section>
</main>
<script>
async function refresh() {{
  const [sys, q, cfg] = await Promise.all([
    fetch('/api/system').then(r=>r.json()),
    fetch('/api/quotas').then(r=>r.json()),
    fetch('/api/config').then(r=>r.json())
  ]);
  document.getElementById('sys').innerHTML = `
    <div class="metric"><span>CPU</span><strong>${{sys.cpu_percent}}% (load ${{sys.load_avg.join(', ')}})</strong></div>
    <div class="metric"><span>RAM</span><strong>${{sys.ram_used_gb}} / ${{sys.ram_total_gb}} GB (${{sys.ram_percent}}%)</strong></div>
    <div class="metric"><span>Disk (/)</span><strong>${{sys.disk_used_gb}} / ${{sys.disk_total_gb}} GB (${{sys.disk_percent}}%)</strong></div>
    ${{Object.entries(sys.temps).map(([k,v])=>`<div class="metric"><span>Temp (${{k}})</span><strong>${{v}} °C</strong></div>`).join('')}}
  `;
  document.getElementById('prune-btn').textContent = `Prune Exited Sandboxes (${{sys.exited_sandboxes}})`;
  document.getElementById('containers').innerHTML = sys.containers.map(c=>`
    <div class="row">
      <span><strong>${{c.name}}</strong> <span class="muted">${{c.image}}</span></span>
      <span class="pill ${{c.status==='running'?'running':'exited'}}">${{c.status}}</span>
    </div>`).join('');

  const or = q.openrouter;
  const g = q.openclaw_gemini_today;
  const gRows = Object.keys(g.requests).length
    ? Object.entries(g.requests).map(([m,cnt])=>`<div class="metric"><span>${{m}}</span><strong>${{cnt}} req / ${{g.rate_limits_429[m]||0}} (429)</strong></div>`).join('')
    : '<div class="muted">No Google requests logged today (UTC).</div>';
  document.getElementById('quotas').innerHTML = `
    <div class="metric"><span>OpenRouter Spend</span><strong>$${{(or.usage||0).toFixed(4)}} (today $${{(or.usage_daily||0).toFixed(4)}})</strong></div>
    <div class="metric"><span>OpenClaw Fallbacks (${{g.date_utc}})</span><strong>${{g.fallbacks}}</strong></div>
    ${{gRows}}
  `;

  const oh = cfg.openhands;
  const oc = cfg.openclaw;
  document.getElementById('cfg').innerHTML = `
    <div class="muted" style="margin-bottom:6px">OpenHands Default Profile</div>
    ${{Object.entries(oh.profiles||{{}}).map(([name,model])=>`
      <div class="row">
        <span><strong>${{name}}</strong> <span class="muted">${{model}}</span></span>
        ${{name===oh.active
          ? '<span class="pill running">Default</span>'
          : `<button onclick="switchProfile('${{name}}')">Set Default</button>`}}
      </div>`).join('')}}
    <div class="muted" style="margin:12px 0 4px">OpenClaw Model Chain</div>
    <div class="metric"><span>Primary</span><strong>${{oc.primary||'n/a'}}</strong></div>
    <div class="metric"><span>Fallbacks</span><strong>${{(oc.fallbacks||oc.fallback||[]).join(' → ')||'none'}}</strong></div>
  `;
}}
async function switchProfile(name) {{
  await fetch('/api/config/openhands-profile', {{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{profile:name}})}});
  refresh();
}}
async function pruneSandboxes() {{
  const r = await fetch('/api/docker/prune-sandboxes', {{method:'POST'}}).then(x=>x.json());
  alert('Removed ' + r.removed + ' exited sandbox containers.');
  refresh();
}}
refresh();
setInterval(refresh, 15000);
</script>
</body>
</html>"""
