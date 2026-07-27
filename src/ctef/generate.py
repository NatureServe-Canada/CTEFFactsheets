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


def _factsheet_schema() -> dict:
    """Strict JSON schema for OpenAI Structured Outputs (Build 08 item 2): guarantees all
    nine slots plus per-section provenance, with the right types, every time. Built from
    SLOT_KEYS so it can never drift from the parser."""
    props: dict = {}
    for k in SLOT_KEYS:
        props[k] = {"type": "array", "items": {"type": "string"}} if k in LIST_SLOTS else {"type": "string"}
    props["provenance"] = {
        "type": "object",
        "additionalProperties": False,
        "properties": {k: {"type": "string"} for k in SLOT_KEYS},
        "required": list(SLOT_KEYS),
    }
    return {
        "name": "ecoregion_factsheet",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": props,
            "required": list(SLOT_KEYS) + ["provenance"],
        },
    }


FACTSHEET_SCHEMA = _factsheet_schema()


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


# Both dash types read as machine-generated; normalise them out of every slot.
# Name rule: spaced en-dash / hyphen inside a name (e.g. "Michikamau – Smallwood" -> hyphen).
# Build 09 A4a: ANY remaining en-dash (U+2013) becomes " to " inside a numeric range, else a
# hyphen (catches mid-prose "north–south"). Em-dash (U+2014) stays a comma (sentence connector).
_NAME_DASH = re.compile(r"(?<=[A-Za-z])\s+[–-]\s+(?=[A-Za-z])")
_EN_RANGE = re.compile(r"(?<=\d)\s*–\s*(?=\d)")
_EN_DASH = re.compile(r"\s*–\s*")
_EM_DASH = re.compile(r"\s*—\s*")
# Item-7 formatting: km2/km^2 -> km²; standalone ctef -> CTEF (word-boundary, keeps CTEF2026).
_KM2 = re.compile(r"\bkm\s*(?:2|\^2|²)\b", re.I)
_CTEF = re.compile(r"\bctef\b", re.I)


def _clean_text(s):
    if not isinstance(s, str):
        return s
    s = _NAME_DASH.sub("-", s)
    s = _EN_RANGE.sub(" to ", s)
    s = _EN_DASH.sub("-", s)
    s = _EM_DASH.sub(", ", s)
    s = _KM2.sub("km²", s)
    s = _CTEF.sub("CTEF", s)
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
    raw = provider_generate(
        build_messages(f), provider=provider, model=model, response_schema=FACTSHEET_SCHEMA
    )
    data = _parse_json(raw)
    slots = clean_slots({k: data.get(k) for k in SLOT_KEYS})
    return slots, _provenance(data)
