from dataclasses import dataclass
import hashlib
import json
import math
import os
from functools import lru_cache
from pathlib import Path
import re

DEFAULT_PROFILE = "qwen2.5-1.5b-instruct-q4_k_m"
PROFILE_PATH = Path(__file__).resolve().parents[3] / "config/model-profiles.json"


@lru_cache(maxsize=1)
def runtime_template_hashes():
    directory=PROFILE_PATH.parent
    mapping=json.loads((directory/'runtime-template-hashes.json').read_text(encoding='utf-8'))
    lock=json.loads((directory/'local-cpu-lock.json').read_text(encoding='utf-8'))
    if mapping['version']!=1 or mapping['llama_commit']!=lock['llama_commit']:raise ValueError('runtime_template_commit')
    return mapping['templates']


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
    def runtime_template_sha256(self):
        return runtime_template_hashes().get(self.template_sha256,self.template_sha256)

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


def profile_path(path=None):
    return Path(path or os.getenv('JARVIS_MODEL_REGISTRY') or PROFILE_PATH)


@lru_cache(maxsize=8)
def _profiles(path, modified, size, inode):
    if size>1024*1024 or Path(path).is_symlink():raise ValueError()
    document=json.loads(Path(path).read_text(encoding='utf-8'))
    if document['version']!=1:raise ValueError()
    if 'entries' in document:
        entries=document['entries']
        if not isinstance(entries,dict) or len(entries)>32:raise ValueError()
        data=[]
        for key,entry in entries.items():
            value=entry.get('profile')
            if value is None:continue
            if (key!=entry['id'] or key!=value['id'] or value['model_file']!=entry['filename']
                    or value['model_sha256']!=entry['sha256'] or value['model_bytes']!=entry['size']
                    or value['revision']!=entry['revision']):raise ValueError()
            data.append(value)
    else:data=document['profiles']
    if not isinstance(data,list) or len(data)>32:raise ValueError()
    profiles=tuple(ModelProfile.parse(item) for item in data)
    if len({p.id for p in profiles})!=len(profiles):raise ValueError()
    return profiles


def load_profiles(path=None):
    try:
        source=profile_path(path)
        stat=source.stat()
        return _profiles(str(source),stat.st_mtime_ns,stat.st_size,stat.st_ino)
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError("Configuración de perfiles ausente o inválida.") from None


def load_profile(profile_id=DEFAULT_PROFILE, path=None):
    for profile in load_profiles(path):
        if profile.id == profile_id:
            return profile
    raise ValueError(f"Perfil de modelo desconocido: {profile_id}.")
