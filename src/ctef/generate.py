"""Call the provider once and parse the nine output slots + per-section provenance.

A single provider call returns one JSON object with the nine text keys plus a `provenance`
object (`data` / `document` / `inference` per section). Number-fidelity validation
(``validate.py``) then runs on every slot.
"""

from __future__ import annotations

import json
import re

from .datacontract import FactsheetData
from .prompt import build_messages
from .providers import generate as provider_generate

# The nine LLM text blocks of the two-page template. `chips` and `highlights` are lists.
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
_PROVENANCE_BASES = frozenset({"data", "document", "inference"})


def _parse_json(raw: str) -> dict:
    """Tolerant JSON extraction (handles code-fenced output from either provider)."""
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


def parse_slots(raw: str) -> dict:
    data = _parse_json(raw)
    return {k: data.get(k) for k in SLOT_KEYS}


# Em dashes read as machine-generated; strip them from every slot. Also normalise spaced
# en-dash / hyphen inside names (e.g. "Michikamau – Smallwood" -> "Michikamau-Smallwood").
# Note: the name rule deliberately excludes the em dash (U+2014) — an em dash between words is
# a sentence connector and becomes a comma, not a hyphen.
_NAME_DASH = re.compile(r"(?<=[A-Za-z])\s+[–-]\s+(?=[A-Za-z])")
_EM_DASH = re.compile(r"\s*—\s*")


def _clean_text(s):
    if not isinstance(s, str):
        return s
    s = _NAME_DASH.sub("-", s)
    s = _EM_DASH.sub(", ", s)
    s = re.sub(r",\s*,", ", ", s)
    s = re.sub(r",\s*\.", ".", s)
    s = re.sub(r"\s+([,.;:])", r"\1", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def clean_slots(slots: dict) -> dict:
    return {k: ([_clean_text(x) for x in v] if isinstance(v, list) else _clean_text(v)) for k, v in slots.items()}


def _provenance(data: dict) -> dict:
    prov = data.get("provenance") if isinstance(data.get("provenance"), dict) else {}
    out = {}
    for k in SLOT_KEYS:
        v = prov.get(k)
        out[k] = v if v in _PROVENANCE_BASES else None
    return out


def generate_slots(f: FactsheetData, *, provider: str, model: str) -> tuple[dict, dict]:
    """Return (slots, provenance). `provenance` maps each slot to data/document/inference."""
    raw = provider_generate(build_messages(f), provider=provider, model=model)
    data = _parse_json(raw)
    slots = clean_slots({k: data.get(k) for k in SLOT_KEYS})
    return slots, _provenance(data)
