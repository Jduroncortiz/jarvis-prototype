from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re

DEFAULT_PROFILE = "qwen2.5-1.5b-instruct-q4_k_m"
PROFILE_PATH = Path(__file__).resolve().parents[3] / "config/model-profiles.json"


def verify_artifact(path: Path, size: int, sha256: str):
    if path.stat().st_size != size:
        raise ValueError("model_size")
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    if digest != sha256 or path.stat().st_size != size:
        raise ValueError("model_checksum")


@dataclass(frozen=True)
class ModelProfile:
    id: str
    display_name: str
    repository: str
    revision: str
    model_file: str
    model_bytes: int
    model_sha256: str
    architecture: str
    template_sha256: str
    reasoning_mode: str
    context_tokens: int
    output_tokens: int
    reserve_tokens: int
    sampling: dict
    deployment_memory_mib: int

    @property
    def alias(self):
        return self.id

    @property
    def max_output_tokens(self):
        return self.context_tokens - 512

    def summary(self):
        return {**self.__dict__, "alias": self.alias, "template_source": "gguf"}

    def artifact(self):
        return {"model_file": self.model_file, "model_bytes": self.model_bytes,
                "model_sha256": self.model_sha256, "profile_id": self.id}

    def payload(self, message, system_message, stream=False):
        result = {"model": self.alias, "messages": [
            {"role": "system", "content": system_message}, {"role": "user", "content": message}],
            **self.sampling, "max_tokens": self.output_tokens, "stream": stream,
            "cache_prompt": False}
        if self.reasoning_mode == "direct":
            result.update(chat_template_kwargs={"enable_thinking": False}, reasoning_effort="none")
        return result

    def runtime_command(self, model, threads=4):
        if threads not in (4, 8):
            raise ValueError("LLAMA_THREADS debe ser 4 u 8.")
        command = ["/opt/llama/llama-server", "-m", str(model), "--host", "127.0.0.1",
                   "--port", "8082", "-t", str(threads), "-c", str(self.context_tokens),
                   "-np", "1", "-ngl", "0", "--no-ui", "--no-context-shift",
                   "--cache-ram", "0", "--no-agent", "--no-ui-mcp-proxy", "--alias", self.alias]
        if self.reasoning_mode == "direct":
            command += ["--reasoning", "off", "--reasoning-format", "deepseek",
                        "--chat-template-kwargs", '{"enable_thinking":false}']
        return command

    def validate_reply(self, text, reasoning=None):
        if not isinstance(text, str) or not text.strip():
            raise ValueError("empty_response")
        if self.reasoning_mode == "direct":
            if reasoning is not None and (not isinstance(reasoning, str) or reasoning.strip()):
                raise ValueError("unexpected_reasoning")
            if "<think>" in text or "</think>" in text:
                raise ValueError("unexpected_reasoning")

    @classmethod
    def parse(cls, data):
        try:
            profile = cls(**data)
            for value in (profile.id, profile.display_name, profile.repository, profile.model_file,
                          profile.revision, profile.model_sha256, profile.template_sha256, profile.architecture):
                if not isinstance(value, str) or not value or "\n" in value or "\r" in value:
                    raise ValueError()
            if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", profile.id):
                raise ValueError()
            if not re.fullmatch(r"[\w-]+/[\w.-]+", profile.repository):
                raise ValueError()
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.gguf", profile.model_file):
                raise ValueError()
            if not re.fullmatch(r"[0-9a-f]{40}", profile.revision):
                raise ValueError()
            for digest in (profile.model_sha256, profile.template_sha256):
                if not re.fullmatch(r"[0-9a-f]{64}", digest):
                    raise ValueError()
            for value in (profile.model_bytes, profile.context_tokens, profile.output_tokens,
                          profile.reserve_tokens, profile.deployment_memory_mib):
                if type(value) is not int:
                    raise ValueError()
            if profile.model_bytes <= 0 or profile.context_tokens != 2048 or profile.output_tokens != 128:
                raise ValueError()
            if not 0 <= profile.reserve_tokens < profile.context_tokens - profile.output_tokens:
                raise ValueError()
            if profile.deployment_memory_mib * 1024**2 <= profile.model_bytes:
                raise ValueError()
            if profile.architecture not in ("qwen2", "qwen35") or profile.reasoning_mode not in ("none", "direct"):
                raise ValueError()
            if profile.architecture == "qwen35" and profile.reasoning_mode != "direct":
                raise ValueError()
            if set(profile.sampling) != {"temperature", "seed", "top_p", "top_k", "min_p"}:
                raise ValueError()
            for value in profile.sampling.values():
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise ValueError()
            if not 0 <= profile.sampling["temperature"] <= 2 or not 0 < profile.sampling["top_p"] <= 1:
                raise ValueError()
            if not 0 <= profile.sampling["min_p"] <= 1:
                raise ValueError()
            if type(profile.sampling["seed"]) is not int or type(profile.sampling["top_k"]) is not int or profile.sampling["top_k"] < 1:
                raise ValueError()
            return profile
        except (TypeError, ValueError, AttributeError):
            raise ValueError("Perfil de modelo malformado; revisar config/model-profiles.json.") from None


def load_profile(profile_id=DEFAULT_PROFILE, path=PROFILE_PATH):
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
        if document["version"] != 1 or not isinstance(document["profiles"], list):
            raise ValueError()
        profiles = [ModelProfile.parse(data) for data in document["profiles"]]
        if len({profile.id for profile in profiles}) != len(profiles):
            raise ValueError()
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError("Configuracion de perfiles ausente o invalida.") from None
    for profile in profiles:
        if profile.id == profile_id:
            return profile
    raise ValueError(f"Perfil de modelo desconocido: {profile_id}.")
