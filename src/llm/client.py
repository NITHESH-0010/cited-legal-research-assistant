"""Provider-agnostic LLM client with lazy SDK imports, retry/backoff, and disk cache.

Supports: mock | gemini | anthropic | openai (configured via .env).
Never logs, prints, or includes API keys in exceptions.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

CACHE_DIR = Path("data/cache")

DEFAULT_MODELS = {
    "mock": "mock",
    "gemini": "gemini-2.5-flash",
    "anthropic": "claude-3-5-sonnet-latest",
    "openai": "gpt-4o-mini",
}


class LLMError(RuntimeError):
    """Raised when an LLM call fails or configuration is invalid."""


class LLMClient:
    """Thin wrapper over Gemini, Anthropic, OpenAI, and a deterministic mock adapter."""

    def __init__(
        self,
        provider: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout: int | None = None,
        max_retries: int | None = None,
        cache_dir: Path = CACHE_DIR,
        use_cache: bool = True,
        mock_responses: list[str] | None = None,
        seed: int | None = None,
    ) -> None:
        load_dotenv()
        self.provider = (provider or os.getenv("LLM_PROVIDER", "mock")).strip().lower()
        if self.provider not in DEFAULT_MODELS:
            raise LLMError(f"Unsupported LLM_PROVIDER: {self.provider!r}")

        self.model = (model or os.getenv("LLM_MODEL", "")).strip() or DEFAULT_MODELS[self.provider]
        self._api_key = api_key if api_key is not None else self._resolve_api_key(self.provider)
        self.timeout = int(timeout if timeout is not None else os.getenv("LLM_TIMEOUT", "60"))
        self.max_retries = int(max_retries if max_retries is not None else os.getenv("LLM_MAX_RETRIES", "2"))
        self.cache_dir = cache_dir
        self.use_cache = use_cache
        self.mock_responses = list(mock_responses) if mock_responses is not None else None
        raw_seed = os.getenv("LLM_SEED", "0").strip() if seed is None else str(seed)
        self.seed = int(raw_seed) if raw_seed != "" else 0
        self.call_count = 0

    @staticmethod
    def _resolve_api_key(provider: str) -> str:
        if provider == "mock":
            return ""
        key = os.getenv("LLM_API_KEY", "").strip()
        if key:
            return key
        env_map = {
            "gemini": "GEMINI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "openai": "OPENAI_API_KEY",
        }
        return os.getenv(env_map.get(provider, ""), "").strip()

    def _scrub_key(self, text: str) -> str:
        scrubbed = text
        if self._api_key and self._api_key in scrubbed:
            scrubbed = scrubbed.replace(self._api_key, "***")
        # Remove any key=... URL query parameter or Bearer/API-key header tokens
        scrubbed = re.sub(r"([?&]key=)[^&\s\"']+", r"\1***", scrubbed, flags=re.IGNORECASE)
        scrubbed = re.sub(r"(Bearer\s+)[^\s\"']+", r"\1***", scrubbed, flags=re.IGNORECASE)
        return scrubbed

    def _cache_path(
        self, system: str, user: str, json_mode: bool, temperature: float = 0.0
    ) -> Path:
        payload = f"{self.provider}\0{self.model}\0{json_mode}\0{float(temperature)}\0{self.seed}\0{system}\0{user}"
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def invalidate_cache(
        self,
        system: str,
        user: str,
        json_mode: bool = False,
        temperature: float = 0.0,
    ) -> None:
        """Remove a cached entry (e.g. if downstream JSON/citation validation failed)."""
        cpath = self._cache_path(system, user, json_mode, temperature=temperature)
        if cpath.exists():
            cpath.unlink()

    def complete(
        self,
        system: str,
        user: str,
        json_mode: bool = False,
        temperature: float = 0.0,
    ) -> str:
        """Generate a completion with disk caching and retry/backoff."""
        if self.use_cache:
            cpath = self._cache_path(system, user, json_mode, temperature=temperature)
            if cpath.exists():
                data = json.loads(cpath.read_text(encoding="utf-8"))
                return data["text"]

        if self.provider != "mock" and not self._api_key:
            raise LLMError(
                f"Missing API key for provider '{self.provider}'. "
                "Set LLM_API_KEY in .env (or use LLM_PROVIDER=mock)."
            )

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                self.call_count += 1
                text = self._dispatch(system, user, json_mode, temperature=temperature)
                # Never cache empty responses
                if self.use_cache and text and text.strip():
                    self.cache_dir.mkdir(parents=True, exist_ok=True)
                    cpath = self._cache_path(system, user, json_mode, temperature=temperature)
                    cpath.write_text(
                        json.dumps({"provider": self.provider, "model": self.model, "text": text}),
                        encoding="utf-8",
                    )
                return text
            except Exception as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    msg_lower = str(exc).lower()
                    if any(tok in msg_lower for tok in ("429", "resource_exhausted", "rate", "503", "unavailable")):
                        time.sleep(min(15.0 * (attempt + 1), 45.0))
                    else:
                        time.sleep(min(2.0 ** attempt, 8.0))
                else:
                    break

        if last_exc is not None:
            exc_name = type(last_exc).__name__
            short_msg = self._scrub_key(str(last_exc)).replace("\n", " ").strip()[:220]
            detail = f"{exc_name}: {short_msg}" if short_msg else exc_name
        else:
            detail = "UnknownError"
        raise LLMError(f"LLM call failed ({self.provider}/{self.model}): {detail}")

    def _dispatch(
        self, system: str, user: str, json_mode: bool, temperature: float = 0.0
    ) -> str:
        if self.provider == "mock":
            return self._call_mock(system, user, json_mode)
        if self.provider == "gemini":
            return self._call_gemini(system, user, json_mode, temperature=temperature)
        if self.provider == "anthropic":
            return self._call_anthropic(system, user, json_mode, temperature=temperature)
        if self.provider == "openai":
            return self._call_openai(system, user, json_mode, temperature=temperature)
        raise LLMError(f"Unsupported provider: {self.provider}")

    def _call_mock(self, system: str, user: str, json_mode: bool) -> str:
        if self.mock_responses:
            return self.mock_responses.pop(0)
        # Query-rewriting prompt detection (returns 3 legal search queries)
        if "search queries" in system.lower() and "do not answer" in system.lower():
            return json.dumps(
                {
                    "queries": [
                        user.strip()[:80],
                        "personal data protection obligations",
                        "information technology act penalties",
                    ],
                    "acts": ["IT Act", "DPDP Act"],
                }
            )
        # Default deterministic mock answer JSON
        return json.dumps(
            {
                "answerable": False,
                "answer": "",
                "citations": [],
                "limitations": "Mock provider response (no live LLM configured).",
            }
        )

    def _call_gemini(
        self, system: str, user: str, json_mode: bool, temperature: float = 0.0
    ) -> str:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self._api_key)
        cfg_kwargs: dict[str, Any] = {
            "system_instruction": system,
            "temperature": float(temperature),
            "seed": int(self.seed),
        }
        if json_mode:
            cfg_kwargs["response_mime_type"] = "application/json"
        resp = client.models.generate_content(
            model=self.model,
            contents=user,
            config=types.GenerateContentConfig(**cfg_kwargs),
        )
        return (resp.text or "").strip()

    def _call_anthropic(
        self, system: str, user: str, json_mode: bool, temperature: float = 0.0
    ) -> str:
        import anthropic

        client = anthropic.Anthropic(api_key=self._api_key, timeout=self.timeout)
        prompt_user = user
        if json_mode:
            prompt_user = f"{user}\n\nRespond with valid JSON only."
        resp = client.messages.create(
            model=self.model,
            max_tokens=1500,
            temperature=float(temperature),
            system=system,
            messages=[{"role": "user", "content": prompt_user}],
        )
        return "".join(getattr(b, "text", "") for b in resp.content).strip()

    def _call_openai(
        self, system: str, user: str, json_mode: bool, temperature: float = 0.0
    ) -> str:
        from openai import OpenAI

        client = OpenAI(api_key=self._api_key, timeout=self.timeout)
        kwargs: dict[str, Any] = {
            "model": self.model,
            "temperature": float(temperature),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        resp = client.chat.completions.create(**kwargs)
        return (resp.choices[0].message.content or "").strip()


_default_client: LLMClient | None = None


def get_default_client() -> LLMClient:
    global _default_client
    if _default_client is None:
        _default_client = LLMClient()
    return _default_client


def complete(system: str, user: str, json_mode: bool = False) -> str:
    """Module-level convenience wrapper using the .env-configured LLMClient."""
    return get_default_client().complete(system, user, json_mode=json_mode)
