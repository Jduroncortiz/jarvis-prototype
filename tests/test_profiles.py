from dataclasses import replace
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from jarvis.models.profiles import load_profile, ModelProfile, DEFAULT_PROFILE
from jarvis.models.registry import build_provider
from jarvis.models.local import LocalProvider, SYSTEM_MESSAGE
from jarvis.models.base import ModelRequest
from jarvis.models.errors import ModelError, ModelUnavailable, ModelContextExceeded

root = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("download", root / "scripts/download_model.py")
download = importlib.util.module_from_spec(spec)
spec.loader.exec_module(download)


class ProfileTest(unittest.TestCase):
    def test_unknown_or_malformed_profile_never_falls_back(self):
        with self.assertRaisesRegex(ValueError, "desconocido"):
            build_provider("llama-cpp-local", profile_id="unknown")
        data = load_profile().__dict__
        for key, value in (("revision", "main"), ("model_sha256", "pending"), ("model_file", "../other.gguf"),
                           ("output_tokens", 4096), ("reserve_tokens", -1), ("model_bytes", True),
                           ("sampling", {"temperature": float("nan")})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                ModelProfile.parse({**data, key: value})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "profiles.json"
            path.write_text('{}')
            with self.assertRaises(ValueError):
                load_profile(DEFAULT_PROFILE, path)
        self.assertIn("ficticio", build_provider("fake-test").name)

    def test_profile_identity_and_tokens_are_shared(self):
        for profile_id in (DEFAULT_PROFILE, "qwen35-4b-hauhaucs-q4km"):
            profile = load_profile(profile_id)
            provider = LocalProvider(profile_id=profile_id)
            payload = profile.payload("Hola", SYSTEM_MESSAGE)
            command = profile.runtime_command(Path("/models") / profile.model_file)
            self.assertEqual(payload["model"], command[command.index("--alias") + 1])
            self.assertIn(profile.display_name, provider.name)
            self.assertEqual(int(command[command.index("-c") + 1]), profile.context_tokens)
            self.assertEqual(payload["max_tokens"], profile.output_tokens)
            self.assertLess(profile.output_tokens + profile.reserve_tokens, profile.context_tokens)

    def test_direct_mode_and_empty_or_reasoning_answers(self):
        profile = load_profile("qwen35-4b-hauhaucs-q4km")
        payload = profile.payload("Hola", SYSTEM_MESSAGE)
        self.assertEqual(payload["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual(payload["reasoning_effort"], "none")
        command = profile.runtime_command("/models/model.gguf")
        self.assertEqual(command[command.index("--reasoning") + 1], "off")
        for text, thought in (("", None), (" ", None), ("", "pensando"), ("Hola", "razonamiento"), ("<think>truncado", None)):
            with self.subTest(text=text), self.assertRaises(ValueError):
                profile.validate_reply(text, thought)
        profile.validate_reply("Respuesta directa truncada", "")

    def test_runtime_identity_mismatch_blocks_generation(self):
        provider = LocalProvider(profile_id="qwen35-4b-hauhaucs-q4km")
        with patch.object(provider, "_json", return_value={"status": "ok", "profile": load_profile().summary()}) as transport:
            with self.assertRaises(ModelUnavailable):
                provider.generate(ModelRequest("one", "Hola"))
            self.assertEqual(transport.call_count, 1)

    def test_direct_reasoning_truncation_is_error_not_answer(self):
        provider = LocalProvider(profile_id="qwen35-4b-hauhaucs-q4km")
        replies = [{"status": "ok", "profile": provider.profile.summary()}, {"input_tokens": 10},
                   {"model": provider.profile.alias, "choices": [{"message": {"content": "", "reasoning_content": "truncado"},
                                                                 "finish_reason": "length"}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 128}}]
        with patch.object(provider, "_json", side_effect=replies):
            with self.assertRaises(ModelError):
                provider.generate(ModelRequest("one", "Hola"))

    def test_qwen35_reserve_is_enforced(self):
        provider = LocalProvider(profile_id="qwen35-4b-hauhaucs-q4km")
        with patch.object(provider, "_json", side_effect=[{"status": "ok", "profile": provider.profile.summary()},
                                                         {"input_tokens": 1905}]):
            with self.assertRaises(ModelContextExceeded):
                provider.generate(ModelRequest("one", "Hola"))


class DownloadTest(unittest.TestCase):
    def test_atomic_verified_download_reuse_and_no_overwrite(self):
        profile = replace(load_profile(), model_bytes=4, model_sha256=hashlib.sha256(b"test").hexdigest())
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            other = directory / "other.gguf"
            other.write_bytes(b"another")
            opener = Mock(return_value=io.BytesIO(b"test"))
            result = download.download(profile, directory, opener)
            self.assertEqual(result["status"], "verified")
            self.assertEqual(other.read_bytes(), b"another")
            download.download(profile, directory, opener)
            self.assertEqual(opener.call_count, 1)
            (directory / profile.model_file).write_bytes(b"evil")
            with self.assertRaises(ValueError):
                download.download(profile, directory, opener)
            self.assertEqual((directory / profile.model_file).read_bytes(), b"evil")

    def test_bad_download_is_not_published(self):
        profile = replace(load_profile(), model_bytes=4, model_sha256=hashlib.sha256(b"test").hexdigest())
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            with self.assertRaises(ValueError):
                download.download(profile, directory, Mock(return_value=io.BytesIO(b"evil")))
            self.assertEqual(list(directory.iterdir()), [])
