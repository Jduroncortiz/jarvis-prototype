#!/usr/bin/env python3
"""Interactive home-server deployment wizard for Jarvis Local AI + OpenHands + Ops Dashboard."""
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def detect_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    val = input(f"{prompt}{suffix}: ").strip()
    return val or default


def run(cmd: list[str], env: dict[str, str] | None = None) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=REPO_ROOT, env=env)


def main() -> None:
    print("=== Jarvis Home Stack Deployment Wizard ===\n")
    for tool in ("docker", "git"):
        if not shutil.which(tool):
            raise SystemExit(f"Missing required tool: {tool}")

    host_ip = ask("LAN IP of this machine", detect_ip())
    domain = ask("Local domain", "jarvis.home")
    tls_dir = ask("TLS certificate directory (jarvis.crt / jarvis.key)", "/srv/data/jarvis/tls")
    oh_dir = Path(ask("OpenHands persistent config dir", str(Path.home() / ".openhands")))
    oh_state = Path(ask("OpenHands state dir", str(Path.home() / ".openhands-state")))
    projects_dir = Path(ask("Projects workspace dir", str(Path.home() / "projects")))

    setup_oh = ask("Configure & start OpenHands worker? (y/n)", "y").lower().startswith("y")
    if setup_oh:
        oh_dir.mkdir(parents=True, exist_ok=True)
        oh_state.mkdir(parents=True, exist_ok=True)
        projects_dir.mkdir(parents=True, exist_ok=True)

        settings_file = oh_dir / "settings.json"
        if not settings_file.exists() or ask("Overwrite existing OpenHands settings.json? (y/n)", "n").lower().startswith("y"):
            gemini_key = ask("OpenHands Gemini API key (leave blank to skip)", "")
            or_key = ask("OpenRouter API key (leave blank to skip)", "")
            git_name = ask("Git commit author name", "jarvis-home-dev")
            git_email = ask("Git commit author email", "jarvis-home-dev@users.noreply.github.com")

            profiles = {}
            if gemini_key:
                profiles["gemini-lite"] = {"model": "gemini/gemini-3.1-flash-lite", "api_key": gemini_key, "base_url": None}
                profiles["Jarvis-OpenHands"] = {"model": "gemini/gemini-3-flash-preview", "api_key": gemini_key, "base_url": None}
            if or_key:
                profiles["openrouter-backup"] = {"model": "openrouter/free", "api_key": or_key, "base_url": None}

            active = "gemini-lite" if "gemini-lite" in profiles else next(iter(profiles), None)
            settings = {
                "v1_enabled": True,
                "git_user_name": git_name,
                "git_user_email": git_email,
                "agent_settings": {"llm": profiles[active]} if active else {},
                "llm_profiles": {"profiles": profiles, "active": active},
            }
            settings_file.write_text(json.dumps(settings, indent=2))
            print(f"Wrote {settings_file}")

        run(["docker", "rm", "-f", "openhands-worker"]) if subprocess.run(
            ["docker", "inspect", "openhands-worker"], capture_output=True
        ).returncode == 0 else None

        run([
            "docker", "run", "-d", "--name", "openhands-worker",
            "--restart", "unless-stopped",
            "-p", "127.0.0.1:3000:3000",
            "-p", "172.17.0.1:3000:3000",
            "-p", f"{host_ip}:3000:3000",
            "--add-host", "host.docker.internal:host-gateway",
            "-v", f"{oh_state}:/.openhands-state",
            "-v", f"{oh_dir}:/.openhands",
            "-v", f"{projects_dir}:/opt/workspace_base",
            "-v", "/var/run/docker.sock:/var/run/docker.sock",
            "ghcr.io/openhands/openhands:latest",
        ])

        gh_tok = ask("GitHub PAT to register in OpenHands (leave blank to skip)", "")
        if gh_tok:
            print("Waiting 8s for OpenHands API...")
            time.sleep(8)
            req = urllib.request.Request(
                "http://127.0.0.1:3000/api/v1/secrets/git-providers",
                data=json.dumps({"provider_tokens": {"github": {"token": gh_tok}}}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=15).read()
            print("Registered GitHub token with OpenHands.")

    env = os.environ.copy()
    env.update({
        "JARVIS_HOST_IP": host_ip,
        "JARVIS_TLS_DIR": tls_dir,
        "JARVIS_AI_URL": f"https://{domain}",
        "JARVIS_OPENHANDS_URL": f"http://{domain}:3000",
        "JARVIS_OPS_URL": f"https://{domain}:8444",
        "OPENCLAW_DIR": str(Path.home() / ".openclaw"),
        "OPENHANDS_DIR": str(oh_dir),
    })

    print("\nStarting Jarvis Ops Dashboard...")
    run(["docker", "compose", "-f", "docker-compose.ops.yml", "up", "-d", "--build", "jarvis-ops"], env=env)


    # Sync bundled OpenClaw skills, profile, and systemd timeout fix
    oc_bundle = REPO_ROOT / "deploy" / "openclaw"
    oc_home = Path.home() / ".openclaw"
    if oc_bundle.exists() and oc_home.exists():
        (oc_home / "workspace").mkdir(parents=True, exist_ok=True)
        shutil.copy2(oc_bundle / "HOMEI5_PROFILE.md", oc_home / "workspace" / "HOMEI5_PROFILE.md")
        shutil.copytree(oc_bundle / "skills", oc_home / "skills", dirs_exist_ok=True)
        dropin = Path.home() / ".config/systemd/user/openclaw-gateway.service.d"
        dropin.mkdir(parents=True, exist_ok=True)
        (dropin / "timeout.conf").write_text("[Service]\nTimeoutStartSec=90\n")
        print("Synced OpenClaw skills, profile, and systemd timeout drop-in.")

    print("\n=== Deployment Complete ===")
    print(f"  1. Jarvis Local AI : https://{domain}")
    print(f"  2. OpenHands UI    : http://{domain}:3000")
    print(f"  3. Ops & Quotas UI : https://{domain}:8444")


if __name__ == "__main__":
    main()
