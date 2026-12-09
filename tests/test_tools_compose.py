import json
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("docker"), "Compose client required")
class ToolsComposeTest(unittest.TestCase):
    def test_isolation_separate_secret_and_no_publication(self):
        command = ["docker", "compose"]
        for file in ("docker-compose.yml", "docker-compose.local.yml", "docker-compose.app.yml", "docker-compose.tools.yml",
                     "docker-compose.home-reset.yml", "docker-compose.home.yml"):
            command.extend(["-f", file])
        result = subprocess.run(command + ["config", "--format", "json"], cwd=Path(__file__).parents[1],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        config = json.loads(result.stdout)
        services = config["services"]
        for name in ("jarvis-web", "llama-runtime"):
            self.assertEqual(set(services[name]["networks"]), {"local-only"})
            self.assertFalse(services[name].get("ports"))
        tools = services["jarvis-tools"]
        self.assertFalse(tools.get("ports"))
        self.assertFalse(tools.get("privileged", False))
        self.assertTrue(tools["read_only"])
        self.assertEqual(set(tools["networks"]), {"tools-egress", "local-only"})
        self.assertTrue(config["networks"]["local-only"]["internal"])
        self.assertFalse(config["networks"]["tools-egress"].get("internal", False))
        self.assertNotIn("jarvis-tools", {s["source"] for s in services["llama-runtime"]["secrets"]})
        self.assertEqual(str(services["llama-runtime"]["mem_limit"]), "6442450944")
