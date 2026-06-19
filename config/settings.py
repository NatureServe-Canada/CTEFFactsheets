"""Configuration loading (brief §6).

Secrets load **only** from the environment / a local ``.env`` file — never from
source. The key is held in ``Settings`` but is redacted in ``repr``/logs. The
identical code path will later read from Azure Key Vault: the logic never knows
the difference.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache

from dotenv import load_dotenv

# Load .env if present; a no-op when the file is absent (e.g. in Azure, where the
# same variables come from app settings / Key Vault).
load_dotenv()

_DEFAULT_MODELS = {
    "anthropic": "claude-opus-4-8",
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.5-flash-lite",
    "mock": "mock",
}
_KEY_VARS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
}


@dataclass(repr=False)
class Settings:
    provider: str
    model: str
    key: str = field(default="")
    base_url: str = ""
    region: str = ""

    def __repr__(self) -> str:  # never expose the key
        shown = "***redacted***" if self.key else "none"
        return (
            f"Settings(provider={self.provider!r}, model={self.model!r}, "
            f"key={shown}, base_url={self.base_url!r}, region={self.region!r})"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    provider = os.environ.get("PROVIDER", "mock").strip().lower()
    model = os.environ.get("MODEL", "").strip() or _DEFAULT_MODELS.get(provider, "")

    key = ""
    if provider in _KEY_VARS:
        key = os.environ.get(_KEY_VARS[provider], "").strip()
        if not key:
            raise RuntimeError(
                f"Provider '{provider}' is selected but {_KEY_VARS[provider]} is not "
                f"set. Add it to your environment or .env (never commit it), or set "
                f"PROVIDER=mock to run offline."
            )
    elif provider != "mock":
        raise RuntimeError(
            f"Unknown PROVIDER '{provider}'. Use one of: mock, anthropic, openai, gemini."
        )

    if provider == "anthropic":
        base_url = os.environ.get("ANTHROPIC_BASE_URL", "").strip()
    elif provider == "openai":
        base_url = os.environ.get("AZURE_OPENAI_ENDPOINT", "").strip()
    else:
        base_url = ""
    region = os.environ.get("AZURE_REGION", "").strip()
    return Settings(provider=provider, model=model, key=key, base_url=base_url, region=region)
