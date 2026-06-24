"""Assemble the structured, provenance-fenced prompt (Build 02).

The `<authoritative_data>` fence now serialises the rolled-up structures: continuous
metrics (mean + min…max range) and categorical class composition. Numbers are display-
rounded here (clean prose, fewer rounding artifacts); the validator matches precision-aware
against full-precision values, so this rounding is safe.

`change_since_1995` is qualitative until Nadele delivers the crosswalk + 1995 parallel
values: `<change_context>` carries the verified old-ecoregion name (where known) and an
explicit "pending" flag, and the master prompt instructs the model to say comparison is
pending rather than invent figures.

Source excerpts remain untrusted -> sanitised against fence/instruction injection.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .datacontract import FactsheetData

PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "master_prompt.md"

_FENCE_TOKENS = re.compile(
    r"</?\s*(authoritative_data|crosswalk|comparisons|source_text|identity|qa_notes|change_context)\b[^>]*>",
    re.I,
)
_INSTRUCTION_LINE = re.compile(r"(?im)^\s*#\s*INSTRUCTION\b.*$")


def sanitize_source(text: str) -> str:
    if not text:
        return ""
    cleaned = _FENCE_TOKENS.sub("[removed-tag]", text)
    return _INSTRUCTION_LINE.sub("[removed-instruction]", cleaned)


def _disp(v):
    """Display-round a continuous value: 0 dp for |v|>=100, else 1 dp; int when integral."""
    if v is None:
        return None
    r = round(v, 0) if abs(v) >= 100 else round(v, 1)
    return int(r) if r == int(r) else r


def _pct(p):
    r = round(p * 100.0, 1)
    return int(r) if r == int(r) else r


def _authoritative_json(f: FactsheetData) -> str:
    continuous = [
        {
            "name": m.name,
            "mean": _disp(m.mean),
            "min": _disp(m.min),
            "max": _disp(m.max),
            "unit": m.unit,
        }
        for m in f.continuous
    ]
    categorical = []
    for c in f.categorical:
        classes = [
            {"label": s.label, "percent": _pct(s.proportion)}
            for s in c.classes
            if s.proportion * 100.0 >= 0.5
        ][:12]
        if classes:
            categorical.append({"name": c.name, "classes": classes})
    payload = {
        "total_area_km2": _disp(f.total_area_km2),
        "ecodistrict_count": len(f.ecodistrict_ids),
        "continuous": continuous,
        "categorical": categorical,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _change_context_json(f: FactsheetData) -> str:
    return json.dumps(
        {
            "old_ecoregion_1995": f.old_ecoregion or None,
            "authoritative_crosswalk_available": f.crosswalk is not None,
            "parallel_1995_values_available": bool(f.comparisons),
        },
        ensure_ascii=False,
        indent=2,
    )


def _qa_block(f: FactsheetData) -> str:
    if not f.qa_notes:
        return "(none)"
    return "\n".join(f"- {sanitize_source(n)}" for n in f.qa_notes)


def _source_block(f: FactsheetData) -> str:
    if not f.excerpts:
        return "(none provided)"
    return "\n\n".join(
        f"[{sanitize_source(e.document)}] {sanitize_source(e.text)}" for e in f.excerpts
    )


def build_user_content(f: FactsheetData) -> str:
    return f"""Ecoregion identity: {f.ecoregion_name} (ecozone: {f.ecozone_name}).

<authoritative_data source="nadele_ecodistrict_rollup">
{_authoritative_json(f)}
</authoritative_data>
# INSTRUCTION: these are the ONLY permitted source of quantities. Reproduce them verbatim, including signs. Never alter, round, convert, derive, sum, or aggregate a number. "mean" is the area-weighted ecoregion value; "min"/"max" bound the range across ecodistricts; "percent" is class share of mapped area.

<qa_notes>
{_qa_block(f)}
</qa_notes>
# INSTRUCTION: data-quality caveats to respect in wording. Do NOT quote coverage figures or district codes as ecological values.

<change_context>
{_change_context_json(f)}
</change_context>
# INSTRUCTION: the authoritative new<->old crosswalk and 1995 parallel values are NOT yet available. Do not invent any change figures. If "old_ecoregion_1995" is given, you may note the area was previously delineated under that name, then state that the numeric old-vs-new comparison is pending the authoritative crosswalk.

<source_text source="parks_ecoregions">
{_source_block(f)}
</source_text>
# INSTRUCTION: use ONLY for style and qualitative facts. Never take a number or a citation from here.

Return ONLY a JSON object with exactly these keys:
  "summary": string — a short, characterful identity paragraph grounded ONLY in the data (terrain regime, climate regime, dominant land-cover character, place/ecozone names). At most one or two numbers; do NOT list the metrics.
  "at_a_glance": array of 4-5 SHORT qualitative descriptors (e.g. "rugged high-relief terrain", "cold continental climate") — every item PURELY qualitative with NO digits, numbers, units, or measurements (never "Mean annual temperature of -6.1°C").
  "change_since_1995": string — qualitative for now (see change_context), stating numeric comparison is pending.
No text outside the JSON object."""


def build_messages(f: FactsheetData) -> list[dict]:
    system = PROMPT_PATH.read_text(encoding="utf-8")
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": build_user_content(f)},
    ]
