import json
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("docker"), "Compose client required")
class AuthComposeTest(unittest.TestCase):
    def test_fake_local_http_and_https_keep_private_services(self):
        root = Path(__file__).parents[1]
        for local in (False, True):
            for https in (False, True):
                files = ["docker-compose.yml"]
                if local:
                    files += ["docker-compose.local.yml", "docker-compose.app.yml", "docker-compose.tools.yml"]
                files += ["docker-compose.home-reset.yml", "docker-compose.home.yml"]
                if https:
                    files += ["docker-compose.https.yml"]
                command = ["docker", "compose"]
                for file in files:
                    command += ["-f", file]
                result = subprocess.run(command + ["config", "--format", "json"], cwd=root, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                config = json.loads(result.stdout)
                web = config["services"]["jarvis-web"]
                self.assertFalse(web.get("ports"))
                self.assertEqual(set(web["networks"]), {"local-only"})
                self.assertEqual(web["environment"]["JARVIS_STATE_DIR"], "/state")
                self.assertEqual(web["environment"]["JARVIS_PUBLIC_ORIGIN"], ("https" if https else "http")+"://jarvis.home")
                self.assertEqual(len([v for v in web["volumes"] if v["target"] == "/state"]), 1)
                for service in config["services"].values():
                    self.assertFalse(service.get("privileged", False))
                    self.assertNotIn("/var/run/docker.sock", str(service.get("volumes", [])))
                ports = config["services"]["jarvis-ingress"]["ports"]
                self.assertTrue(any(p["host_ip"] == "127.0.0.1" and str(p["published"]) == "8080" for p in ports))
                self.assertEqual(any(str(p["published"]) == "443" for p in ports), https)
                if local:
                    runtime = config["services"]["llama-runtime"]
                    self.assertFalse(runtime.get("ports"))
                    self.assertEqual(set(runtime["networks"]), {"local-only"})
                    runtime_secrets = {s["source"] for s in runtime["secrets"]}
                    self.assertEqual(runtime_secrets, {"jarvis-admin"})
                    self.assertEqual({s["source"] for s in config["services"]["jarvis-tools"]["secrets"]}, {"jarvis-tools"})
