"""Lightweight HTML dev preview (Build 03).

Renders an ``outputs/<slug>.json`` record into a single self-contained
``outputs/<slug>.html`` (inline CSS, no external deps) laid onto the two-page factsheet
structure. This is explicitly **not** the production WeasyPrint template (deferred) — it
exists to see progress and keep the goal in sight.

Each block is tagged by lane — prose = "LLM", numeric panels = "deterministic" — so the
preview doubles as a visual check that numbers live in panels and prose stays qualitative.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

# Climate variables featured in the panel (display name in the record -> label shown).
# Snow has no variable in the current set -> rendered as "—" with a note.
_CLIMATE = [
    ("Mean annual temperature", "Mean annual temperature"),
    ("Mean annual precipitation", "Mean annual precipitation"),
    ("Growing degree-days", "Growing degree-days"),
]


def _fmt(v) -> str:
    if v is None:
        return "—"
    r = round(v, 0) if abs(v) >= 100 else round(v, 1)
    r = int(r) if r == int(r) else r
    return f"{r:,}" if isinstance(r, int) and abs(r) >= 1000 else str(r)


def _e(s) -> str:
    return html.escape(str(s if s is not None else ""))


def _by_name(items: list[dict]) -> dict:
    return {c["name"]: c for c in items}


def _lane(kind: str) -> str:
    label, cls = ("LLM", "lane-llm") if kind == "llm" else ("deterministic", "lane-det")
    return f'<span class="lane {cls}">{label}</span>'


def render_html(record: dict) -> str:
    cont = _by_name(record.get("continuous", []))
    cats = _by_name(record.get("categorical", []))
    slots = record.get("slots", {})

    # Climate panel rows
    climate_rows = []
    for key, label in _CLIMATE:
        m = cont.get(key)
        if m:
            val = f"{_fmt(m.get('mean'))} {_e(m.get('unit'))}".strip()
            rng = ""
            if m.get("min") is not None and m.get("max") is not None:
                rng = f'<span class="rng">{_fmt(m["min"])}–{_fmt(m["max"])}</span>'
            climate_rows.append(f"<tr><td>{_e(label)}</td><td>{val} {rng}</td></tr>")
        else:
            climate_rows.append(f"<tr><td>{_e(label)}</td><td>—</td></tr>")
    climate_rows.append(
        '<tr><td>Snow</td><td>— <span class="note">not in current variable set</span></td></tr>'
    )

    # Land-cover panel
    lc = cats.get("Land cover")
    lc_rows = []
    if lc:
        for s in lc.get("classes", [])[:6]:
            pct = round(s["proportion"] * 100, 1)
            pct = int(pct) if pct == int(pct) else pct
            lc_rows.append(f"<tr><td>{_e(s['label'])}</td><td>{pct}%</td></tr>")
    else:
        lc_rows.append('<tr><td colspan="2">—</td></tr>')

    glance = "".join(f"<li>{_e(g)}</li>" for g in slots.get("at_a_glance", []))
    qa = "".join(f"<li>{_e(n)}</li>" for n in record.get("qa_notes", [])) or "<li>none</li>"
    prov = record.get("provenance", {})
    val = record.get("validation", {})
    val_badge = (
        '<span class="ok">number-fidelity passed</span>'
        if val.get("passed")
        else '<span class="fail">flagged for review</span>'
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{_e(record.get('ecoregion_name'))} — factsheet preview</title>
<style>
  body {{ font-family: Georgia, 'Times New Roman', serif; color: #1c1c1a; background: #efece4;
         margin: 0; padding: 24px; }}
  .sheet {{ max-width: 820px; margin: 0 auto; background: #fff; border: 1px solid #d8d3c7;
           padding: 32px 40px; }}
  .banner {{ max-width: 820px; margin: 0 auto 12px; font: 12px/1.4 Arial, sans-serif;
            color: #6b6658; }}
  header {{ border-bottom: 2px solid #1c1c1a; padding-bottom: 12px; margin-bottom: 20px; }}
  .ecozone {{ font: 600 12px/1 Arial, sans-serif; letter-spacing: .08em; text-transform: uppercase;
             color: #8a5a2b; }}
  h1 {{ font-size: 28px; margin: 6px 0 4px; }}
  .meta {{ font: 13px/1 Arial, sans-serif; color: #555; }}
  h2 {{ font: 600 12px/1 Arial, sans-serif; letter-spacing: .08em; text-transform: uppercase;
       color: #444; border-bottom: 1px solid #ddd; padding-bottom: 4px; margin: 24px 0 10px; }}
  p {{ font-size: 15px; line-height: 1.6; margin: 0 0 8px; }}
  .glance {{ list-style: none; padding: 0; margin: 0; display: grid;
            grid-template-columns: 1fr 1fr; gap: 8px; }}
  .glance li {{ background: #f4f1ea; border-left: 3px solid #8a5a2b; padding: 8px 12px;
               font: 14px/1.4 Arial, sans-serif; }}
  .cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 28px; }}
  table {{ width: 100%; border-collapse: collapse; font: 14px/1.5 Arial, sans-serif; }}
  td {{ padding: 5px 0; border-bottom: 1px solid #eee; vertical-align: top; }}
  td:last-child {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .rng {{ color: #888; font-size: 12px; margin-left: 4px; }}
  .note {{ color: #b8860b; font-size: 12px; }}
  .placeholder {{ background: #faf7f0; border: 1px dashed #c9b98f; color: #8a7a4a;
                 padding: 14px; font: italic 14px Arial, sans-serif; }}
  ul.qa {{ font: 12px/1.5 Arial, sans-serif; color: #6b6658; padding-left: 18px; margin: 0; }}
  .lane {{ font: 600 10px/1 Arial, sans-serif; letter-spacing: .05em; text-transform: uppercase;
          padding: 2px 7px; border-radius: 3px; margin-left: 8px; vertical-align: middle; }}
  .lane-llm {{ background: #ece8fb; color: #4a3f9e; }}
  .lane-det {{ background: #def0e9; color: #0f6e56; }}
  .ok {{ background: #def0e9; color: #0f6e56; font: 600 11px Arial, sans-serif; padding: 3px 9px;
        border-radius: 3px; }}
  .fail {{ background: #fde3e3; color: #a32d2d; font: 600 11px Arial, sans-serif; padding: 3px 9px;
          border-radius: 3px; }}
  footer {{ margin-top: 26px; padding-top: 10px; border-top: 1px solid #ddd;
           font: 11px/1.5 Arial, sans-serif; color: #8a857a; }}
</style></head><body>
<div class="banner">DEV PREVIEW — not the production template. Prose blocks are LLM-generated;
numeric panels are deterministic roll-up. Draft pilot data.</div>
<div class="sheet">
  <header>
    <div class="ecozone">{_e(record.get('ecozone_name'))} ecozone</div>
    <h1>{_e(record.get('ecoregion_name'))}</h1>
    <div class="meta">{_fmt(record.get('total_area_km2'))} km² · {_e(record.get('ecodistrict_count'))} ecodistricts &nbsp; {val_badge}</div>
  </header>

  <h2>Identity {_lane('llm')}</h2>
  <p>{_e(slots.get('summary'))}</p>

  <h2>At a glance {_lane('llm')}</h2>
  <ul class="glance">{glance}</ul>

  <div class="cols">
    <div>
      <h2>Climate profile {_lane('det')}</h2>
      <table>{''.join(climate_rows)}</table>
    </div>
    <div>
      <h2>Land cover {_lane('det')}</h2>
      <table>{''.join(lc_rows)}</table>
    </div>
  </div>

  <h2>Ecozone context</h2>
  <div class="placeholder">Not built — ecozone-level context is a later deliverable.</div>

  <h2>What changed since 1995 {_lane('llm')}</h2>
  <p>{_e(slots.get('change_since_1995'))}</p>

  <h2>Data-quality flags {_lane('det')}</h2>
  <ul class="qa">{qa}</ul>

  <footer>
    Generated by {_e(prov.get('provider'))} · {_e(prov.get('model'))} · {_e(prov.get('generated_at'))}<br>
    {_e(prov.get('data_status'))}
  </footer>
</div></body></html>
"""


def render_preview(json_path: str | Path) -> Path:
    """Render outputs/<slug>.json -> outputs/<slug>.html; return the HTML path."""
    json_path = Path(json_path)
    record = json.loads(json_path.read_text(encoding="utf-8"))
    html_path = json_path.with_suffix(".html")
    html_path.write_text(render_html(record), encoding="utf-8")
    return html_path
