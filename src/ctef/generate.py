"""Call the provider once and parse the three output slots (brief §4).

A single provider call returns one JSON object with all three keys; validation
(``validate.py``) then runs per slot.
"""

from __future__ import annotations

import json
import re

from .datacontract import FactsheetData
from .prompt import build_messages
from .providers import generate as provider_generate

# The nine LLM text blocks of the two-page template (Build 04). `chips` and
# `highlights` are string lists; the rest are strings.
SLOT_KEYS = (
    "identity",
    "distinguishing",
    "chips",
    "physical_setting",
    "soils_parent_materials_permafrost",
    "climate_hydrology",
    "vegetation_landcover",
    "highlights",
    "change_since_1995",
)
LIST_SLOTS = frozenset({"chips", "highlights"})


def parse_slots(raw: str) -> dict:
    """Tolerant JSON extraction (handles code-fenced output from either provider)."""
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    data = json.loads(text)
    return {k: data.get(k) for k in SLOT_KEYS}


def generate_slots(f: FactsheetData, *, provider: str, model: str) -> dict:
    messages = build_messages(f)
    raw = provider_generate(messages, provider=provider, model=model)
    return parse_slots(raw)
