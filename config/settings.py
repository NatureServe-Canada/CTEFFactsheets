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


@dataclass(frozen=True)
class SourceBudget:
    """How much qualitative source text one prompt may carry (Build 13).

    ``total_chars`` is the whole per-prompt budget; ``floor_chars`` is the minimum any single
    contributing source is guaranteed, so a dominant source can never consume the lot and
    starve a secondary one. Both are tunable from the environment because Yukon and Ontario
    source files are larger than Labrador's.
    """

    total_chars: int = 40_000
    floor_chars: int = 6_000


def _env_int(name: str, default: int) -> int:
    """A positive int from the environment, or the default. A malformed or non-positive value
    is a configuration error we refuse rather than silently coerce: a wrong budget here
    quietly starves source text, which is exactly the failure Build 13 exists to remove."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise RuntimeError(f"{name} must be an integer, got {raw!r}.") from None
    if value <= 0:
        raise RuntimeError(f"{name} must be a positive integer, got {value}.")
    return value


@lru_cache(maxsize=1)
def get_source_budget() -> SourceBudget:
    budget = SourceBudget(
        total_chars=_env_int("SOURCE_BUDGET_CHARS", SourceBudget.total_chars),
        floor_chars=_env_int("SOURCE_FLOOR_CHARS", SourceBudget.floor_chars),
    )
    if budget.floor_chars > budget.total_chars:
        raise RuntimeError(
            f"SOURCE_FLOOR_CHARS ({budget.floor_chars}) exceeds SOURCE_BUDGET_CHARS "
            f"({budget.total_chars}): every source would need more than the whole budget."
        )
    return budget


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
