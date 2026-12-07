"""Validate the effective LAN topology with the real Compose parser, no daemon."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("docker"), "Docker Compose client required")
class HomeComposeTest(unittest.TestCase):
    def config(self, *files):
        if files[-1] == "docker-compose.home.yml":
            files = (*files[:-1], "docker-compose.home-reset.yml", files[-1])
        command = ["docker", "compose"]
        for file in files:
            command.extend(["-f", file])
        result = subprocess.run(command + ["config", "--format", "json"],
                                cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def check_topology(self, config):
        services = config["services"]
        ports = services["jarvis-ingress"]["ports"]
        self.assertEqual({(p["host_ip"], str(p["published"]), p["target"]) for p in ports},
                         {("127.0.0.1", "8080", 8080), ("192.0.2.10", "80", 8080)})
        self.assertEqual(len(ports), 2)
        self.assertTrue(config["networks"]["local-only"]["internal"])
        for name in ("jarvis-web", "llama-runtime"):
            if name in services:
                self.assertFalse(services[name].get("ports"))
                self.assertEqual(set(services[name]["networks"]), {"local-only"})
        self.assertEqual(services["jarvis-web"]["environment"]["JARVIS_HOST"], "0.0.0.0")
        restart = services["jarvis-ingress"].get("restart") or services["jarvis-ingress"].get("deploy", {}).get("restart_policy", {}).get("condition")
        self.assertIn(restart, ("unless-stopped", "any"))
        self.assertFalse(services["jarvis-ingress"].get("privileged", False))

    def test_fake_home_topology(self):
        self.check_topology(self.config("docker-compose.yml", "docker-compose.home.yml"))

    def test_cpu_home_topology(self):
        self.check_topology(self.config("docker-compose.yml", "docker-compose.local.yml",
                                        "docker-compose.home.yml"))

    def test_home_replaces_earlier_ports_instead_of_merging(self):
        # A prior operator override may expose LAN 8080; the final override removes it.
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".yml", dir=ROOT, delete=True, encoding="utf-8") as prior:
            prior.write('services:\n  jarvis-ingress:\n    ports: ["0.0.0.0:8080:8080", "192.0.2.10:8080:8080"]\n')
            prior.flush()
            self.check_topology(self.config("docker-compose.yml", Path(prior.name).name,
                                            "docker-compose.home.yml"))

    def test_default_stays_loopback_only(self):
        config = self.config("docker-compose.yml")
        ports = config["services"]["jarvis-ingress"]["ports"]
        self.assertEqual(len(ports), 1)
        self.assertEqual(ports[0]["host_ip"], "127.0.0.1")
        self.assertEqual(str(ports[0]["published"]), "8080")
