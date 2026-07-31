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
    """Strict JSON schema for OpenAI Structured Outputs: guarantees all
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


# The whole hyphen and dash family is normalised out of generated text. Typographic hyphens do
# not line-break correctly when a sheet is pasted into a word processor, which is why the rule
# exists, and a mix of near-identical glyphs reads as machine output.
# U+2010 HYPHEN, U+2011 NON-BREAKING HYPHEN, U+2012 FIGURE DASH and U+2212 MINUS SIGN are all
# plain hyphens here. Run first, so the name and range rules below see a single glyph.
_HYPHENS = re.compile(r"[‐‑‒−]")
# Typographic punctuation from the same family of problems: curly quotes, prime marks, the
# ellipsis character and the non-breaking spaces. All of them survive a naive dash-only
# sanitizer, and all of them behave badly when a sheet is pasted into a word processor.
_SMART_PUNCT = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
    "…": "...", " ": " ", " ": " ", " ": " ",
}
_SMART_RE = re.compile("[" + "".join(_SMART_PUNCT) + "]")
# Name rule: spaced en-dash / hyphen inside a name (e.g. "Michikamau – Smallwood" -> hyphen).
# ANY remaining en-dash (U+2013) becomes " to " inside a numeric range, else a hyphen (catches
# mid-prose "north–south"). Em-dash (U+2014) and horizontal bar (U+2015) become a comma, since
# both are used as sentence connectors.
_NAME_DASH = re.compile(r"(?<=[A-Za-z])\s+[–-]\s+(?=[A-Za-z])")
_EN_RANGE = re.compile(r"(?<=\d)\s*–\s*(?=\d)")
_EN_DASH = re.compile(r"\s*–\s*")
_EM_DASH = re.compile(r"\s*[—―]\s*")
# Unit and capitalisation fixes: km2/km^2 -> km²; standalone ctef -> CTEF (word boundary,
# so CTEF2026 survives).
_KM2 = re.compile(r"\bkm\s*(?:2|\^2|²)\b", re.I)
_CTEF = re.compile(r"\bctef\b", re.I)


#: Non-ASCII characters generated text is allowed to contain. Everything else is either
#: normalised by ``_clean_text`` or is a new arrival that must be an explicit decision rather
#: than a silent survivor: the degree sign and superscript two are units we ask for, and the
#: accented Latin letters are needed for French proper names, which keep their original
#: spelling. ``non_ascii_offenders`` is the guard.
ALLOWED_NON_ASCII = frozenset("°²") | frozenset("àâäæçéèêëîïôöùûüÿœÀÂÄÆÇÉÈÊËÎÏÔÖÙÛÜŸŒ")


def non_ascii_offenders(slots: dict) -> dict:
    """Characters outside ASCII and outside ``ALLOWED_NON_ASCII``, per slot.

    Args:
        slots: slot name -> string, or list of strings.

    Returns:
        Slot name -> sorted offending characters. Empty when the text is clean, so a caller
        can assert on it directly.
    """
    out: dict = {}
    for name, value in slots.items():
        found = {
            ch
            for item in (value if isinstance(value, list) else [value])
            for ch in str(item or "")
            if ord(ch) > 0x7F and ch not in ALLOWED_NON_ASCII
        }
        if found:
            out[name] = sorted(found)
    return out


def _clean_text(s):
    if not isinstance(s, str):
        return s
    s = _HYPHENS.sub("-", s)
    s = _SMART_RE.sub(lambda m: _SMART_PUNCT[m.group(0)], s)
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


def _lower_class_labels(s, labels: tuple[str, ...]):
    """Lower-case a data class label used mid-sentence, so it reads as English rather than as a
    database field ("ground ice is largely negligible", not "ground ice is Negligible").

    Only labels with no internal capital are touched, which leaves proper nouns alone, and only
    where the label follows a lower-case word or a comma, which leaves sentence starts alone.
    The prompt asks for this too; doing it here as well makes it deterministic, because the
    model complies on most runs but not all.
    """
    if not isinstance(s, str):
        return s
    for label in labels:
        if not label or label[0].islower() or any(c.isupper() for c in label[1:]):
            continue
        s = re.sub(
            r"(?<=[a-z,] )" + re.escape(label) + r"\b",
            label[0].lower() + label[1:],
            s,
        )
    return s


def clean_slots(slots: dict, class_labels: tuple[str, ...] = ()) -> dict:
    """Normalise every slot: punctuation, units, and class labels used as prose.

    Args:
        slots: slot name -> string or list of strings, as returned by the provider.
        class_labels: data class labels for this ecoregion, lower-cased mid-sentence.

    Returns:
        The same mapping with each string cleaned.
    """

    def clean(x):
        return _lower_class_labels(_clean_text(x), class_labels)

    return {k: ([clean(x) for x in v] if isinstance(v, list) else clean(v)) for k, v in slots.items()}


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
    labels = tuple(
        sorted(
            {s.label for c in f.categorical for s in c.classes},
            key=len,
            reverse=True,  # longest first, so a label is not shadowed by a shorter prefix
        )
    )
    slots = clean_slots({k: data.get(k) for k in SLOT_KEYS}, labels)
    return slots, _provenance(data)
