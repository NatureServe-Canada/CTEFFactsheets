"""Assemble the structured, provenance-fenced prompt (Build 02; reordered in Build 08).

The stable instructions (rules, fence descriptions, return spec, formatting) live in the
system prompt so the shared prefix is identical across the batch and OpenAI can auto-cache
it; only the per-ecoregion data fences vary, in the user turn, last (Build 08 item 3).

The `<authoritative_data>` fence serialises the rolled-up structures: continuous metrics
(mean + min…max range), categorical class composition, and the jurisdiction split (identity
leads with it — Build 08 item 4). Numbers are display-rounded here (clean prose, fewer
rounding artifacts); the validator matches precision-aware against full-precision values.

`change_since_1995` is produced deterministically by the pipeline from the crosswalk +
roll-up (not the model), so the model is told to return an empty string for it.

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


def _grouped(v):
    """Display value, thousands-separated when it is a whole magnitude >= 1,000 (Build 09 A2):
    the model reproduces "52,894" verbatim and the validator (which strips commas) still
    matches. Applied ONLY to quantitative magnitudes (area, elevation, degree-days, ...),
    never to years or codes."""
    d = _disp(v)
    if isinstance(d, int) and abs(d) >= 1000:
        return f"{d:,}"
    return d


def _pct(p):
    r = round(p * 100.0, 1)
    return int(r) if r == int(r) else r


def _authoritative_json(f: FactsheetData) -> str:
    continuous = [
        {
            "name": m.name,
            "mean": _grouped(m.mean),
            "min": _grouped(m.min),
            "max": _grouped(m.max),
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
    # A1: only surface the jurisdiction split when the unit is actually cross-border; a
    # single-jurisdiction unit's province is already in the header, so the identity should
    # open on what the unit physically is, not repeat "100% in X".
    jurisdiction_split = (
        [{"jurisdiction": name, "percent": _disp(pct)} for name, pct in f.jurisdictions]
        if len(f.jurisdictions or []) > 1
        else None
    )
    payload = {
        "total_area_km2": _grouped(f.total_area_km2),
        "ecodistrict_count": len(f.ecodistrict_ids),
        "continuous": continuous,
        "categorical": categorical,
    }
    if jurisdiction_split is not None:
        payload["jurisdiction_split"] = jurisdiction_split
    return json.dumps(payload, ensure_ascii=False, indent=2)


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


_DEFAULT_CAVEAT = "former ecoregion; new unit is a re-composition"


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
        caveat = getattr(e, "caveat", None) or _DEFAULT_CAVEAT
        # Build 13: state each source's real overlap share. The budget floor guarantees a small
        # contributor is *present*, which makes its text volume over-represent it (a 10% source
        # can receive ~15% of the fed characters). The share is what the model must weight by;
        # it is crosswalk-derived, so the validator already treats it as authoritative.
        pct = getattr(e, "overlap_pct", None)
        share = f' overlap="{_disp(pct)}%"' if pct is not None else ""
        blocks.append(
            f'<source_text source="{sanitize_source(e.document)}"{share} caveat="{sanitize_source(caveat)}">\n'
            f"{sanitize_source(e.text)}\n"
            "</source_text>"
        )
    return "\n\n".join(blocks)


def build_user_content(f: FactsheetData) -> str:
    """Per-ecoregion VARIABLE content only. All stable instructions (rules, fence
    descriptions, return spec, formatting) live in the system prompt so OpenAI can
    auto-cache the shared prefix across the batch (Build 08 item 3). The variable data
    fences come last, in the user turn."""
    return f"""Ecoregion: {f.ecoregion_name} (ecozone: {f.ecozone_name}).

<authoritative_data source="nadele_ecodistrict_rollup">
{_authoritative_json(f)}
</authoritative_data>

<crosswalk_overlap source="nl_jurisdictional_crosswalk">
{_crosswalk_block(f)}
</crosswalk_overlap>

<qa_notes>
{_qa_block(f)}
</qa_notes>

{_source_block(f)}

Return the JSON object now."""


def build_messages(f: FactsheetData) -> list[dict]:
    # STABLE PREFIX (identical across the whole batch -> auto-cached by OpenAI): the master
    # prompt (rules, fence descriptions, return spec, formatting) plus the Yukon voice card,
    # which governs HOW every slot is written. Only the user turn varies per ecoregion.
    system = PROMPT_PATH.read_text(encoding="utf-8") + "\n\n---\n\n" + VOICE_PATH.read_text(encoding="utf-8")
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": build_user_content(f)},
    ]
