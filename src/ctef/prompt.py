"""Assemble the structured, delimited, provenance-tagged prompt (brief §4).

Long-context concatenation, no RAG. Authoritative numbers, the crosswalk, and the
old/new comparisons are injected as JSON inside provenance fences with explicit
INSTRUCTION comments. Source text is injected for STYLE / qualitative facts only.

Prompt-injection hardening: source excerpts are untrusted input. Before injection
we neutralise any fence-closing or instruction-like tokens inside them, so a
poisoned source document cannot break out of its ``<source_text>`` fence or
impersonate authoritative data. (The number-fidelity validator in ``validate.py``
is the hard backstop regardless.)
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .datacontract import FactsheetData

PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "master_prompt.md"

# Any opening/closing provenance tag, however spaced/attributed.
_FENCE_TOKENS = re.compile(
    r"</?\s*(authoritative_data|crosswalk|comparisons|source_text|identity)\b[^>]*>",
    re.I,
)
# Instruction-comment lines the model is told to obey.
_INSTRUCTION_LINE = re.compile(r"(?im)^\s*#\s*INSTRUCTION\b.*$")


def sanitize_source(text: str) -> str:
    """Neutralise fence/instruction tokens in untrusted source text."""
    if not text:
        return ""
    cleaned = _FENCE_TOKENS.sub("[removed-tag]", text)
    cleaned = _INSTRUCTION_LINE.sub("[removed-instruction]", cleaned)
    return cleaned


def _metrics_json(f: FactsheetData) -> str:
    return json.dumps(
        [{"name": m.name, "value": m.value, "unit": m.unit, "source": m.source} for m in f.metrics],
        ensure_ascii=False,
        indent=2,
    )


def _crosswalk_json(f: FactsheetData) -> str:
    c = f.crosswalk
    return json.dumps(
        {
            "new_id": c.new_id,
            "new_name": c.new_name,
            "old_names": c.old_names,
            "proportions": c.proportions,
            "change_type": c.change_type,
            "note": c.note,
        },
        ensure_ascii=False,
        indent=2,
    )


def _comparisons_json(f: FactsheetData) -> str:
    return json.dumps(
        [
            {
                "metric_name": c.metric_name,
                "value_1995": c.value_1995,
                "value_now": c.value_now,
                "pct_change": c.pct_change,
            }
            for c in f.comparisons
        ],
        ensure_ascii=False,
        indent=2,
    )


def _source_block(f: FactsheetData) -> str:
    return "\n\n".join(
        f"[{sanitize_source(e.document)}] {sanitize_source(e.text)}" for e in f.excerpts
    )


def build_user_content(f: FactsheetData) -> str:
    return f"""Ecoregion identity: {f.ecoregion_name} (ecozone: {f.ecozone_name}). Scenario (change_type): {f.crosswalk.change_type}.

<authoritative_data source="nadele_tables">
{_metrics_json(f)}
</authoritative_data>
# INSTRUCTION: use these numbers verbatim. Never alter, round, or substitute. These are the ONLY permitted source of quantities.

<crosswalk>
{_crosswalk_json(f)}
</crosswalk>
# INSTRUCTION: this is the change ledger. Base the "what changed" paragraph only on this and on the comparisons block below.

<comparisons>
{_comparisons_json(f)}
</comparisons>
# INSTRUCTION: old (1995) vs new values. Reproduce these numbers verbatim in change_since_1995.

<source_text source="labrador_nature_atlas">
{_source_block(f)}
</source_text>
# INSTRUCTION: use ONLY for writing style and qualitative facts. Never take a number or a citation from here.

Return ONLY a JSON object with exactly these keys:
  "summary": string — the page-1 identity / distinguishing paragraph.
  "at_a_glance": array of 4-5 short strings — distinguishing characteristics.
  "change_since_1995": string — boundary same/changed, by how much, what merged/split, why it matters.
No text outside the JSON object."""


def build_messages(f: FactsheetData) -> list[dict]:
    system = PROMPT_PATH.read_text(encoding="utf-8")
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": build_user_content(f)},
    ]
