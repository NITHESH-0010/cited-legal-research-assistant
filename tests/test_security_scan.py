"""Unit tests for scripts/security_scan.py placeholder allowlist and secret detection."""

from __future__ import annotations

from scripts.security_scan import _scan_text


def test_security_scan_placeholder_and_secrets() -> None:
    # 1. Documented placeholders -> no finding
    assert _scan_text("LLM_API_KEY=" + "your_key_here\n", env_key="DUMMY_ENV_KEY_VALUE") == []
    assert _scan_text("LLM_API_KEY=" + "\n", env_key="DUMMY_ENV_KEY_VALUE") == []

    # 2. Fake Google API key -> finding
    fake_aiza = "AIza" + "Sy" + ("FAKE" * 8) + "12345"
    hits_fake = _scan_text(f"key = {fake_aiza}", env_key="")
    assert "google_aiza" in hits_fake

    # 3. Exact env-key match -> finding
    hits_env = _scan_text("leaked token: MY_SECRET_ENV_KEY_999", env_key="MY_SECRET_ENV_KEY_999")
    assert "env_llm_api_key_value" in hits_env
