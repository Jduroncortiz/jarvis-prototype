import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("audit", Path(__file__).parents[1] / "deploy/build_runtime.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class BuildAuditTest(unittest.TestCase):
    def test_ignored_options_and_unsupported_flags_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            build = Path(directory)
            cache = build / "CMakeCache.txt"
            commands = build / "compile_commands.json"
            expected = {"GGML_AVX": "ON", "GGML_AVX2": "OFF"}
            cache.write_text("GGML_AVX:BOOL=ON\nGGML_AVX2:BOOL=OFF\n")
            commands.write_text(json.dumps([{"file": "ggml-cpu.c", "command": "cc -mavx -msse4.2 -c ggml-cpu.c"}]))
            self.assertEqual(audit.audit(build, expected)["commands_checked"], 1)
            cache.write_text("GGML_AVX:BOOL=ON\nGGML_AVX2:UNINITIALIZED=OFF\n")
            with self.assertRaises(ValueError):
                audit.audit(build, expected)
            cache.write_text("GGML_AVX:BOOL=ON\nGGML_AVX2:BOOL=OFF\n")
            for flag in ("-mavx2", "-mfma", "-mbmi2", "-mf16c", "-march=native"):
                commands.write_text(json.dumps([{"file": "ggml-cpu.c", "command": f"cc -mavx -msse4.2 {flag}"}]))
                with self.subTest(flag=flag), self.assertRaises(ValueError):
                    audit.audit(build, expected)
