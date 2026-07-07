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
VOICE_PATH = Path(__file__).resolve().parents[2] / "prompts" / "voice_yukon.md"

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


def _crosswalk_block(f: FactsheetData) -> str:
    matches = [
        {
            "nl_unit": m.nl_unit,
            "ctef_overlap_pct": _disp(m.ctef_overlap_pct),
            "nl_overlap_pct": _disp(m.nl_overlap_pct),
            "relationship": m.relationship_type,
            "reliance": m.reliance,
            "rank": m.rank,
        }
        for m in f.crosswalk_matches
    ]
    return json.dumps(
        {"nl_matches": matches, "source_note": f.source_note or None},
        ensure_ascii=False,
        indent=2,
    )


def _qa_block(f: FactsheetData) -> str:
    if not f.qa_notes:
        return "(none)"
    return "\n".join(f"- {sanitize_source(n)}" for n in f.qa_notes)


_SOURCE_CAVEAT = "former ecoregion; new unit is a re-composition"


def _source_block(f: FactsheetData) -> str:
    if not f.excerpts:
        return (
            '<source_text source="none" caveat="no confident source match">\n'
            "(no source text mapped for this ecoregion — write page-2 sections from the "
            "authoritative data only, or return empty strings; never invent.)\n"
            "</source_text>"
        )
    blocks = []
    for e in f.excerpts:
        blocks.append(
            f'<source_text source="{sanitize_source(e.document)}" caveat="{_SOURCE_CAVEAT}">\n'
            f"{sanitize_source(e.text)}\n"
            "</source_text>"
        )
    return "\n\n".join(blocks)


def build_user_content(f: FactsheetData) -> str:
    return f"""Ecoregion identity: {f.ecoregion_name} (ecozone: {f.ecozone_name}).

<authoritative_data source="nadele_ecodistrict_rollup">
{_authoritative_json(f)}
</authoritative_data>
# INSTRUCTION: these are the ONLY permitted source of quantities. Reproduce them verbatim, including signs. Never alter, round, convert, derive, sum, or aggregate a number. "mean" is the area-weighted ecoregion value; "min"/"max" bound the range across ecodistricts; "percent" is class share of mapped area.

<crosswalk_overlap source="nl_jurisdictional_crosswalk">
{_crosswalk_block(f)}
</crosswalk_overlap>
# INSTRUCTION: AUTHORITATIVE spatial overlap with NL jurisdictional ecoregions. The "ctef_overlap_pct" / "nl_overlap_pct" are authoritative numbers you MAY state. Weave the relationship into `identity` or `distinguishing` (e.g. "corresponds to ~99% of the NL Torngat ecoregion — a refinement of it"), AND use it to write `change_since_1995` (the former-delineation comparison — see the return spec). "reliance" tells you how strongly the fed <source_text> applies (high = rely; moderate = broader/combine; low = context only).

<qa_notes>
{_qa_block(f)}
</qa_notes>
# INSTRUCTION: data-quality caveats to respect in wording. Do NOT quote coverage figures or district codes as ecological values.

<change_context>
{_change_context_json(f)}
</change_context>
# INSTRUCTION: the authoritative NL crosswalk IS available (see <crosswalk_overlap>) — use it to write change_since_1995 as the comparison against the FORMER NL/jurisdictional delineation. A separate 1995 national-framework overlay is not yet available and would refine this later. Never invent a change figure; the only permitted change numbers are the authoritative overlap %s.

{_source_block(f)}
# INSTRUCTION: source text is auto-extracted from publications about the FORMER (1995) ecoregions. Use ONLY for qualitative facts and the readable author voice. NEVER reproduce a number from it (its elevations, areas, counts, years are stale for this re-composed unit) and never take a citation from it. Any number in your output must come from <authoritative_data>.

Return ONLY a JSON object with exactly these nine keys (no text outside it):
  "identity": string — lead paragraph, 2-3 sentences: what this ecoregion is and what it combines.
  "distinguishing": string — 2-3 sentences: why it stands out as its own distinct unit.
  "chips": array of 4-6 very short qualitative tags (e.g. "dry valleys", "fire mosaic") — no numbers/units.
  "physical_setting": string — landforms that explain the boundaries (~3-5 sentences, <=120 words).
  "soils_parent_materials_permafrost": string — only to the level needed for interpretation (<=120 words).
  "climate_hydrology": string — climate regime; hydrology as text (<=120 words).
  "vegetation_landcover": string — vegetation zones, disturbance, sub-unit variation (<=120 words).
  "highlights": array of 3-5 short interpretive bullet strings.
  "change_since_1995": string — one sentence on how this unit relates to the FORMER NL delineation, from <crosswalk_overlap>: near one-to-one -> "essentially unchanged from the former NL <unit> ecoregion (~N% overlap)"; CTEF-within-larger-NL -> "a refinement of the larger former NL <unit> ecoregion, covering ~N% of the new unit"; two-or-more NL units -> "combines parts of the former NL <X> and <Y> ecoregions". Overlap %s are authoritative; no other numbers, no invented content.
  "provenance": an object mapping EACH of the nine keys above to its basis. Choose strictly: "data" = the section mainly RESTATES an authoritative number or directly-measured fact from <authoritative_data>/<crosswalk_overlap> (a temperature, precipitation, percentage, elevation, area, dominant land-cover class, or overlap %); "document" = a qualitative characterization or fact drawn from the fed <source_text>; "inference" = a qualitative ecological characterization or conclusion you reasoned out, stated in no fed source. A qualitative claim such as "soils are poorly developed" or "harsh conditions" is NEVER "data" — tag it "document" if a fed source supports it, otherwise "inference". Do NOT cite specific document names.
For any page-2 section lacking support, return a short honest data-grounded sentence or an empty string ("") — never invent. Numbers ONLY from <authoritative_data> or <crosswalk_overlap>."""


def build_messages(f: FactsheetData) -> list[dict]:
    # One consistent authorial voice (Yukon style) governs HOW every slot is written; the
    # master prompt governs WHAT. The voice card is appended to the system prompt.
    system = PROMPT_PATH.read_text(encoding="utf-8") + "\n\n---\n\n" + VOICE_PATH.read_text(encoding="utf-8")
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": build_user_content(f)},
    ]
