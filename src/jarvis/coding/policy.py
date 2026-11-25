"""Server-owned admission policy; no client destinations, branches or paths."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


class TaskError(ValueError):
    def __init__(self, code, status=400):
        super().__init__(code)
        self.code, self.status = code, status


class Policy:
    def __init__(self, value):
        self.value = value
        if value.get('version') != 1 or value.get('budget_eur') != 0:
            raise TaskError('invalid_coding_policy')
        self.repositories = value.get('repositories', {})
        self.profiles = value.get('profiles', {})
        if not isinstance(self.repositories, dict) or not isinstance(self.profiles, dict):
            raise TaskError('invalid_coding_policy')
        for alias, repo in self.repositories.items():
            if not re.fullmatch(r'[a-zA-Z0-9_-]{1,40}', alias) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo['repository']):
                raise TaskError('invalid_repository_policy')
            if not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_./-]{0,100}', repo['base_branch']) or '..' in repo['base_branch']:
                raise TaskError('invalid_branch_policy')
            if repo.get('base_sha') is not None and not re.fullmatch('[a-f0-9]{40}', repo['base_sha']):
                raise TaskError('invalid_revision_policy')
        for name, profile in self.profiles.items():
            # Only self-hosted inference in this first integration. No paid or
            # nominally-free remote credentials/fallbacks are accepted.
            parsed = urlsplit(profile['base_url'])
            if not re.fullmatch(r'[a-zA-Z0-9_-]{1,40}', name) or profile.get('billing') != 'local-only' or parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
                raise TaskError('invalid_profile_policy')
        self.max_active = min(4, max(1, int(value.get('max_active', 1))))
        self.poll_seconds = min(60, max(2, int(value.get('poll_seconds', 5))))

    @classmethod
    def load(cls, path):
        raw = Path(path).read_bytes()
        if len(raw) > 65536:
            raise TaskError('policy_too_large')
        return cls(json.loads(raw))

    def resolve(self, body):
        if not isinstance(body, dict) or set(body) != {'repository','profile','instruction','idempotency_key'}:
            raise TaskError('invalid_task_fields')
        if not isinstance(body['repository'],str) or not isinstance(body['profile'],str) or body['repository'] not in self.repositories or body['profile'] not in self.profiles:
            raise TaskError('repository_or_profile_not_allowed',403)
        if not isinstance(body['instruction'], str) or not 1 <= len(body['instruction'].strip().encode('utf-8')) <= 8192:
            raise TaskError('invalid_instruction')
        if not isinstance(body['idempotency_key'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,100}', body['idempotency_key']):
            raise TaskError('invalid_idempotency_key')
        return self.repositories[body['repository']], self.profiles[body['profile']]

    def admission(self):
        if self.value.get('sandbox_guard_verified') is not True or self.value.get('egress_local_only_verified') is not True:
            raise TaskError('sandbox_admission_not_verified',503)
