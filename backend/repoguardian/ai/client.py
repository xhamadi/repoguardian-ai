"""Minimal Ollama client.

DEVIATION FROM SPEC: the spec names httpx. httpx was not installed in the build
environment, so this uses the standard library's urllib. The surface is small
(two endpoints), so swapping it later is a local change.

Safety properties:
  * Loopback-only by default. Source code is never sent to a non-loopback host
    unless AISettings.allow_remote is set deliberately.
  * Ollama can forward requests for its "cloud" models to a remote service through the same local
    address, so those models are refused too.
  * Redirects are refused and environment proxies are ignored, so a request
    cannot be silently re-routed elsewhere.
  * Hard timeout and a hard cap on response size.
  * The model is never loaded just by checking status (``/api/tags`` only lists
    installed models); it loads when the first real request is made.

Tests use a local stub with the documented request/response shapes. Status and
chat were also checked by hand against a real Ollama; cloud models were not.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlsplit

from repoguardian.core.config import AISettings
from repoguardian.core.errors import AIUnavailable

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _is_cloud_model(name: str, entry: dict[str, Any] | None = None) -> bool:
    """Cloud models are tagged ``:cloud`` or ``-cloud``; a renamed one still has a remote host in its listing."""
    return name.lower().endswith((":cloud", "-cloud")) or bool(
        entry and (entry.get("remote_host") or entry.get("remote_model"))
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: D401 - urllib hook
        return None  # surfaces the 3xx as an HTTPError instead of following it


class OllamaClient:
    def __init__(self, settings: AISettings):
        self._s = settings
        parts = urlsplit(settings.base_url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
            raise AIUnavailable("ai_bad_config", "The Ollama URL must look like http://127.0.0.1:11434.")
        if parts.hostname.lower() not in LOOPBACK_HOSTS and not settings.allow_remote:
            raise AIUnavailable(
                "ai_remote_not_allowed",
                "Source code can only be sent to a local Ollama server. Remote hosts are disabled by default.",
            )
        self._base = f"{parts.scheme}://{parts.netloc}"
        # ProxyHandler({}) disables environment proxies; _NoRedirect disables redirects.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)

    @property
    def model(self) -> str:
        return self._s.model

    def _call(self, method: str, path: str, body: dict[str, Any] | None, timeout: float) -> dict[str, Any]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            self._base + path, data=data, method=method, headers={"Content-Type": "application/json"}
        )
        limit = self._s.max_response_bytes
        try:
            with self._opener.open(request, timeout=timeout) as response:
                raw = response.read(limit + 1)
        except urllib.error.HTTPError as exc:
            hint = f" Is the model installed? Run: ollama pull {self._s.model}" if exc.code == 404 else ""
            raise AIUnavailable("ai_http_error", f"Ollama answered HTTP {exc.code}.{hint}") from None
        except TimeoutError:
            raise AIUnavailable("ai_timeout", f"Ollama did not answer within {timeout:.0f}s.") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise AIUnavailable("ai_timeout", f"Ollama did not answer within {timeout:.0f}s.") from None
            raise AIUnavailable("ai_unreachable", "Could not reach Ollama. Is it installed and running?") from None
        except OSError:
            raise AIUnavailable("ai_unreachable", "Could not reach Ollama. Is it installed and running?") from None
        if len(raw) > limit:
            raise AIUnavailable("ai_response_too_large", "Ollama's response exceeded the size limit.")
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise AIUnavailable("ai_bad_response", "Ollama returned something that is not JSON.") from None
        if not isinstance(parsed, dict):
            raise AIUnavailable("ai_bad_response", "Ollama returned an unexpected response shape.")
        return parsed

    def _find_model(self, tags: dict[str, Any]) -> tuple[list[str], dict[str, Any] | None]:
        """(installed model names, listing entry of the configured model or None)."""
        models = tags.get("models")
        entries = [
            m for m in (models if isinstance(models, list) else []) if isinstance(m, dict) and isinstance(m.get("name"), str)
        ]
        wanted = self._s.model
        match = next((m for m in entries if m["name"] in (wanted, f"{wanted}:latest")), None)
        if match is None and ":" not in wanted:
            match = next((m for m in entries if m["name"].startswith(wanted + ":")), None)
        return [m["name"] for m in entries], match

    def _cloud_problem(self, entry: dict[str, Any] | None) -> str | None:
        if self._s.allow_remote or not _is_cloud_model(self._s.model, entry):
            return None
        return (
            f"'{self._s.model}' is an Ollama cloud model, so your code would leave this computer. "
            "Choose a model that is installed locally."
        )

    def _is_loaded(self, name: str) -> bool | None:
        """Whether the model is in memory. None when Ollama does not say."""
        try:
            running = self._call("GET", "/api/ps", None, timeout=5.0).get("models")
        except AIUnavailable:
            return None
        if not isinstance(running, list):
            return None
        return any(isinstance(m, dict) and m.get("name") == name for m in running)

    def status(self) -> dict[str, Any]:
        """Never raises. Reports reachability and whether the configured model is installed."""
        info: dict[str, Any] = {
            "enabled": True,
            "base_url": self._base,
            "model": self._s.model,
            "reachable": False,
            "model_installed": None,
            "model_loaded": None,
            "installed_models": [],
            "state": "unavailable",
            "detail": None,
        }
        try:
            tags = self._call("GET", "/api/tags", None, timeout=5.0)
        except AIUnavailable as exc:
            info["detail"] = exc.message
            return info
        names, entry = self._find_model(tags)
        info.update(reachable=True, installed_models=names, model_installed=entry is not None)
        if problem := self._cloud_problem(entry):
            info.update(state="cloud_model", detail=problem)
        elif entry is not None:
            info.update(state="ready", model_loaded=self._is_loaded(entry["name"]))
        else:
            info["state"] = "model_missing"
            info["detail"] = f"Model '{self._s.model}' is not installed. Run: ollama pull {self._s.model}"
            if local := [n for n in names if not _is_cloud_model(n)]:
                info["detail"] += f" (or choose an installed model in Settings: {', '.join(local[:5])})"
        return info

    def chat_json(self, system: str, user: str, schema: dict[str, Any]) -> str:
        """One bounded, non-streaming request. Returns the model's raw JSON text."""
        _, entry = self._find_model(self._call("GET", "/api/tags", None, timeout=10.0))
        if problem := self._cloud_problem(entry):
            raise AIUnavailable("ai_cloud_model", problem)
        body = {
            "model": self._s.model,
            "stream": False,
            "format": schema,  # constrains the model to the JSON schema
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "options": {"num_ctx": self._s.num_ctx, "temperature": 0.2},
        }
        reply = self._call("POST", "/api/chat", body, timeout=self._s.timeout_s)
        message = reply.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise AIUnavailable("ai_bad_response", "Ollama returned an empty answer.")
        return content
