"""The model registry: which model does which job, and what happens when one is unavailable.

Three jobs, three roles:

    analysis   reads the engine's computed analysis and decides what matters most for this
               student: which finding leads, and the one thing to do first
    explain    turns that into the student's language, in the three prose slots the app shows
    critic     a cheap background pass over the explained answer, against the engine's facts;
               it asks for a correction only when a check fails

A role is a list of entries, tried in order. Adding a model is a change to `config/models.json`
and to `.env`, never a change to code: the entry names the provider, the model id, the
environment variable the key comes from, the role, and its limits.

What the roles may not do: none of them can change the verdict, the numbers, the sources or the
WHY trace. Those are the engine's, computed before any of these calls and printed from its own
data. A role's output is prose, and it is checked before a word of it reaches the student.

Fallback is part of the design, not an exception path: the next entry of the role takes over when
one fails, and when every entry of a role has failed the engine's own text answers. The app never
shows an error page because a model was slow, rate-limited or down.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Optional

from . import config as cfg
from .llm import LLMConfig, LLMError, build_client, complete, keys_from_env

ROLES = ("analysis", "explain", "critic")

# The label the badge prints when a role has no usable model at all.
NOBODY = "engine"


@dataclass
class ModelEntry:
    """One model, for one role, with its own limits."""
    role: str
    name: str                       # what the badge shows, e.g. "gemini-pro"
    provider: str = "gemini"        # gemini | openai (any OpenAI-compatible endpoint)
    model: str = ""
    api_key_env: str = "GEMINI_API_KEY"
    base_url: str = ""
    max_tokens: int = 900
    timeout: float = 25.0
    temperature: float = 0.2
    priority: int = 1               # lower is tried first inside a role
    enabled: bool = True
    note: str = ""

    def config(self, env: Optional[dict] = None) -> LLMConfig:
        env = os.environ if env is None else env
        provider = (self.provider or "gemini").strip().lower()
        if provider not in ("gemini", "openai"):
            provider = "openai"
        key = (env.get(self.api_key_env) or "").strip()
        if not key and provider == "gemini":
            key = (env.get("GEMINI_API_KEY") or "").strip()
        return LLMConfig(
            enabled=True, provider=provider, model=self.model, api_key=key,
            base_url=(self.base_url or (env.get("CSC4103_LLM_BASE_URL") or "").strip()),
            timeout=self.timeout, max_tokens=self.max_tokens, temperature=self.temperature,
        )

    def ready(self, env: Optional[dict] = None) -> tuple:
        """(can_call, reason). A missing key is a configuration state, not a crash."""
        if not self.enabled:
            return False, f"{self.name} is switched off in the registry"
        conf = self.config(env)
        ok, why = conf.ready()
        if not ok:
            if "API key" in why:
                return False, f"{self.name}: no key in {self.api_key_env}"
            return False, f"{self.name}: {why}"
        return True, f"{conf.provider}/{conf.model}"

    def row(self) -> dict:
        return {"role": self.role, "name": self.name, "provider": self.provider,
                "model": self.model, "key": self.api_key_env, "priority": self.priority,
                "enabled": self.enabled, "max_tokens": self.max_tokens,
                "timeout": self.timeout, "note": self.note}


@dataclass
class Registry:
    entries: list = field(default_factory=list)
    source: str = "built-in"

    @classmethod
    def load(cls, path: Optional[str] = None, env: Optional[dict] = None) -> "Registry":
        """The registry from `config/models.json` (or CSC4103_MODELS), falling back to the defaults."""
        env = os.environ if env is None else env
        path = path or (env.get("CSC4103_MODELS") or "").strip() or str(cfg.MODELS_JSON)
        try:
            with open(path, encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, ValueError):
            return cls(default_entries(), "built-in defaults (config/models.json not readable)")
        entries = []
        for role, rows in (raw.get("roles") or {}).items():
            if role not in ROLES:
                continue
            for row in rows or []:
                entries.append(ModelEntry(
                    role=role, name=str(row.get("name") or row.get("model") or role),
                    provider=str(row.get("provider") or "gemini"),
                    model=str(row.get("model") or ""),
                    api_key_env=str(row.get("api_key_env") or "GEMINI_API_KEY"),
                    base_url=str(row.get("base_url") or ""),
                    max_tokens=int(row.get("max_tokens") or 900),
                    timeout=float(row.get("timeout") or 25),
                    temperature=float(row.get("temperature") or 0.2),
                    priority=int(row.get("priority") or 1),
                    enabled=bool(row.get("enabled", True)),
                    note=str(row.get("note") or "")))
        if not entries:
            return cls(default_entries(), "built-in defaults (the registry file listed no model)")
        return cls(entries, path)

    def for_role(self, role: str, env: Optional[dict] = None) -> list:
        """The entries of one role that can actually be called, in the order to try them."""
        ready = [(e, e.ready(env)) for e in self.entries if e.role == role]
        usable = [e for e, (ok, _why) in ready if ok]
        return sorted(usable, key=lambda e: (e.priority, e.name))

    def why_not(self, role: str, env: Optional[dict] = None) -> str:
        """One line for the badge when a role has nobody to call."""
        reasons = [why for e in self.entries if e.role == role for _ok, why in [e.ready(env)]]
        if not reasons:
            return f"no model is registered for the {role} role"
        return reasons[0]

    def table(self, env: Optional[dict] = None) -> list:
        """Every entry with whether it can be called, for the docs and the badge."""
        out = []
        for e in sorted(self.entries, key=lambda e: (ROLES.index(e.role), e.priority, e.name)):
            ok, why = e.ready(env)
            row = e.row()
            row["ready"] = ok
            row["state"] = why
            out.append(row)
        return out


def default_entries() -> list:
    """Two Gemini models out of the box: the stronger one analyses, the fast one explains."""
    return [
        ModelEntry("analysis", "gemini-pro", "gemini", "gemini-3.5-pro", "GEMINI_API_KEY",
                   priority=1, max_tokens=900, timeout=30,
                   note="the reasoning role: which finding leads, and the first action"),
        ModelEntry("analysis", "gemini-flash", "gemini", "gemini-3.5-flash", "GEMINI_API_KEY",
                   priority=2, max_tokens=700, timeout=25,
                   note="the analysis fallback when the pro model is unavailable"),
        ModelEntry("explain", "gemini-flash-lite", "gemini", "gemini-3.5-flash-lite",
                   "GEMINI_API_KEY", priority=1, max_tokens=700, timeout=20,
                   note="the writing role: fast, and the prose is checked anyway"),
        ModelEntry("explain", "gemini-flash", "gemini", "gemini-3.5-flash", "GEMINI_API_KEY",
                   priority=2, max_tokens=700, timeout=25,
                   note="the explain fallback"),
        ModelEntry("critic", "gemini-flash-lite", "gemini", "gemini-3.5-flash-lite",
                   "GEMINI_API_KEY", priority=1, max_tokens=500, timeout=15, temperature=0.0,
                   note="the cheap background review of the explained answer"),
    ]


@dataclass
class CallResult:
    role: str
    text: str = ""
    entry: Optional[ModelEntry] = None
    tried: list = field(default_factory=list)
    error: str = ""
    ms: float = 0.0
    cached: bool = False

    @property
    def ok(self) -> bool:
        return bool(self.text)

    @property
    def name(self) -> str:
        if self.entry is not None:
            return self.entry.name
        return self.tried[-1] if self.tried else NOBODY

    def note(self) -> str:
        if self.ok:
            return f"{self.name} answered in {self.ms:.0f} ms"
        if self.tried:
            return f"every {self.role} model failed ({'; '.join(self.tried)})"
        return self.error or f"no model is registered for the {self.role} role"


class RoleRouter:
    """Calls the first model of a role that answers, and remembers what happened.

    `clients` overrides the clients for a role, which is how the tests put a stub in the seat of
    a provider without pretending to have a key.
    """

    def __init__(self, registry: Optional[Registry] = None, env: Optional[dict] = None,
                 clients: Optional[dict] = None, retries: int = 2):
        self.env = os.environ if env is None else env
        self.registry = registry or Registry.load(env=self.env)
        self.retries = retries
        self._clients: dict = {}
        self._override = clients or {}

    # -- who is available ------------------------------------------------
    def clients_for(self, role: str) -> list:
        if role in self._override:
            given = self._override[role]
            given = given if isinstance(given, (list, tuple)) else [given]
            entries = self.registry.for_role(role, self.env) or [None]
            return [(entries[i] if i < len(entries) else ModelEntry(role, getattr(c, "name", role)),
                     c) for i, c in enumerate(given)]
        out = []
        for entry in self.registry.for_role(role, self.env):
            if entry.name not in self._clients:
                self._clients[entry.name] = build_client(entry.config(self.env))
            client = self._clients[entry.name]
            if client is not None:
                out.append((entry, client))
        return out

    def available(self, role: str) -> bool:
        return bool(self.clients_for(role))

    # -- the call --------------------------------------------------------
    def call(self, role: str, prompt: str, system: str = "", json_mode: bool = True) -> CallResult:
        started = time.perf_counter()
        result = CallResult(role=role)
        # every call is cached by role + system + prompt + mode; the prompt already carries the
        # question and a facts hash, so an identical question costs nothing the second time.
        key = None
        if _cache_on():
            key = _cache_key(role, system, prompt, json_mode)
            hit = _cache_get(key)
            if hit is not None:
                result.text = hit
                result.entry = None
                result.cached = True
                result.ms = (time.perf_counter() - started) * 1000
                return result
        pairs = self.clients_for(role)
        if not pairs:
            result.error = self.registry.why_not(role, self.env)
            return result
        for entry, client in pairs:
            result.tried.append(entry.name)
            try:
                text = complete(client, prompt, system=system or None, json_mode=json_mode,
                                retries=self.retries)
            except LLMError as exc:
                from .llm import _redact
                result.error = f"{entry.name}: {_redact(str(exc))[:160]}"
                continue
            except Exception as exc:                     # a client that misbehaves is a failure too
                result.error = f"{entry.name}: {type(exc).__name__}: {str(exc)[:120]}"
                continue
            result.text, result.entry = text, entry
            if key:
                _cache_put(key, text)
            result.ms = (time.perf_counter() - started) * 1000
            return result
        result.ms = (time.perf_counter() - started) * 1000
        return result


def registry_table(registry: Optional[Registry] = None, env: Optional[dict] = None) -> str:
    """The registry as a markdown table: the roles, the models, and whether each can be called."""
    registry = registry or Registry.load(env=env)
    lines = [f"Registry: `{registry.source}`", "",
             "| role | name | provider | model | key env var | limits | state |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in registry.table(env):
        limits = f"{row['max_tokens']} tok / {row['timeout']:g}s"
        state = "ready" if row["ready"] else row["state"]
        lines.append(f"| {row['role']} | `{row['name']}` | {row['provider']} | `{row['model']}` | "
                     f"`{row['key']}` | {limits} | {state} |")
    return "\n".join(lines)


def keys_status(env: Optional[dict] = None) -> dict:
    """How many Gemini keys the environment holds, without printing any of them."""
    env = os.environ if env is None else env
    keys = [k for k in keys_from_env(env) if (k or "").strip()]
    return {"gemini_keys": len(keys)}

# -- a small file cache, one file, keyed by a hash of the whole request --------------
_CACHE_FILE = None


def _cache_path() -> str:
    global _CACHE_FILE
    if _CACHE_FILE:
        return _CACHE_FILE
    import os
    return os.environ.get("CSC4103_LLM_CACHE_FILE") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache", "models.json")


def _cache_on() -> bool:
    import os
    return os.environ.get("CSC4103_LLM_CACHE", "1").strip().lower() not in ("0", "off", "false", "")


def _cache_key(role: str, system: str, prompt: str, json_mode: bool) -> str:
    import hashlib
    raw = "\x00".join([role, system or "", prompt, "json" if json_mode else "text"])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _cache_get(key: str):
    import json, os
    try:
        with open(_cache_path(), encoding="utf-8") as fh:
            return json.load(fh).get(key)
    except (OSError, ValueError):
        return None


def _cache_put(key: str, text: str) -> None:
    import json, os, tempfile
    path = _cache_path()
    try:
        data = {}
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = {}
        data[key] = text
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass
