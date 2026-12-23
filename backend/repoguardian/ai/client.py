"""Minimal Ollama client.

DEVIATION FROM SPEC: the spec names httpx. httpx was not installed in the build
environment, so this uses the standard library's urllib. The surface is small
(two endpoints), so swapping it later is a local change.

Safety properties:
  * Loopback-only by default. Source code is never sent to a non-loopback host
    unless AISettings.allow_remote is set deliberately.
  * Redirects are refused and environment proxies are ignored, so a request
    cannot be silently re-routed elsewhere.
  * Hard timeout and a hard cap on response size.
  * The model is never loaded just by checking status (``/api/tags`` only lists
    installed models); it loads when the first real request is made.

NOT verified against a real Ollama server (none was available): tests use a
local stub that implements the documented ``/api/tags`` and ``/api/chat``
request/response shapes.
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

    def status(self) -> dict[str, Any]:
        """Never raises. Reports reachability and whether the configured model is installed."""
        info: dict[str, Any] = {
            "enabled": True,
            "base_url": self._base,
            "model": self._s.model,
            "reachable": False,
            "model_installed": None,
            "installed_models": [],
            "state": "unavailable",
            "detail": None,
        }
        try:
            tags = self._call("GET", "/api/tags", None, timeout=5.0)
        except AIUnavailable as exc:
            info["detail"] = exc.message
            return info
        models = tags.get("models")
        names = (
            [m["name"] for m in models if isinstance(m, dict) and isinstance(m.get("name"), str)]
            if isinstance(models, list)
            else []
        )
        info.update(reachable=True, installed_models=names)
        wanted = self._s.model
        installed = wanted in names or (":" not in wanted and any(n.startswith(wanted + ":") for n in names))
        info["model_installed"] = installed
        if installed:
            info["state"] = "ready"
        else:
            info["state"] = "model_missing"
            info["detail"] = f"Model '{wanted}' is not installed. Run: ollama pull {wanted}"
        return info

    def chat_json(self, system: str, user: str, schema: dict[str, Any]) -> str:
        """One bounded, non-streaming request. Returns the model's raw JSON text."""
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
