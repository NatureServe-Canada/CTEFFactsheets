"""Lightweight HTML dev preview (Build 04).

Renders an ``outputs/<slug>.json`` record into a single self-contained
``outputs/<slug>.html`` (inline CSS, no external deps) laid onto the two-page template:
page 1 (identity, distinguishing, chips) and page 2 (the five narrative sections +
highlights), plus the deterministic climate / land-cover panels. Empty slots are omitted;
``change_since_1995`` shows as a single muted "pending" line.

Not the production WeasyPrint template (deferred). Each block is tagged by lane —
prose = "LLM", numeric panels = "deterministic".
"""

from __future__ import annotations

import html
import json
from pathlib import Path

# Climate variables shown in the panel (only those we actually have).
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


_BASIS_LABEL = {"data": "data", "document": "Nature Atlas", "inference": "inferred"}


def _doc_label(record: dict) -> str:
    """What a 'document'-basis section cites, from the sheet's actual sources (Build 11):
    CERQ (QC-owned), Nature Atlas (NL), or 'Atlas / CERQ' when both contribute."""
    docs = [e.get("document", "") for e in record.get("excerpts", [])]
    has_cerq = any(d.startswith("CERQ") for d in docs)
    has_atlas = any("Atlas" in d for d in docs)
    if has_cerq and has_atlas:
        return "Atlas / CERQ"
    if has_cerq:
        return "CERQ"
    return "Nature Atlas"


def _basis(b, doc_label: str = "Nature Atlas") -> str:
    """Short per-section citation tag: data / <document source> / inferred."""
    if b not in _BASIS_LABEL:
        return ""
    label = doc_label if b == "document" else _BASIS_LABEL[b]
    return f'<span class="basis basis-{b}">{_e(label)}</span>'


def _prose(title: str, body, basis=None, doc_label: str = "Nature Atlas") -> str:
    if not body:
        return ""
    return f"<h2>{_e(title)} {_lane('llm')}{_basis(basis, doc_label)}</h2>\n<p>{_e(body)}</p>"


def _bullets(title: str, items, basis=None, doc_label: str = "Nature Atlas") -> str:
    items = [i for i in (items or []) if i]
    if not items:
        return ""
    lis = "".join(f"<li>{_e(i)}</li>" for i in items)
    return f'<h2>{_e(title)} {_lane("llm")}{_basis(basis, doc_label)}</h2>\n<ul class="hl">{lis}</ul>'


_NL = "Newfoundland and Labrador"


_INDVAL_NAME = "Indicator value (General boreal group)"


def _indval_block(record: dict) -> str:
    """Deterministic tree-species indicator row (Build 10). Summed IndVal, area-weighted; NOT a
    percentage, so no % sign. Other groups are noted negligible/withheld, not printed as ~0s."""
    m = next((c for c in record.get("continuous", []) if c.get("name") == _INDVAL_NAME), None)
    if not m or m.get("mean") is None:
        return ""
    val = round(m["mean"], 1)
    val = int(val) if val == int(val) else val
    gloss = (
        "Summed indicator value (Dufrene and Legendre 1997) for the General boreal group "
        "(balsam fir, black and white spruce, jack pine, white birch, poplar, aspen), "
        "area-weighted across ecodistricts. A relative index, not a percentage; higher means a "
        "stronger boreal tree-indicator signal. Other species groups are negligible here."
    )
    return (
        f'<h2>Boreal tree indicators {_lane("det")}</h2>\n'
        f'<p style="font-size:15px;margin:0 0 4px;"><b>IndVal (General group, area-weighted): {val}</b></p>\n'
        f'<p class="note" style="border:none;background:none;color:#6b6658;padding:0;margin:0;">{_e(gloss)}</p>'
    )


def _ecodistrict_block(record: dict) -> str:
    """Ecodistricts list. For multi-jurisdiction units, name the Labrador ecodistricts and
    summarize the rest by count and jurisdiction (Build 08 item 3) — a full dump of dozens of
    French QC names we have no descriptions for is noise."""
    eds = record.get("ecodistricts") or []
    names = [n for n in record.get("ecodistrict_names", []) if n]
    if not names and not eds:
        return ""
    jurisdictions = record.get("jurisdictions") or []
    multi = len({j for j, _ in jurisdictions}) > 1 if jurisdictions else False
    if not (multi and eds):
        body = f"{_e(', '.join(names))}."
    else:
        nl_names = sorted({e["name"] for e in eds if e.get("jurisdiction") == _NL}, key=str.casefold)
        others: dict[str, set] = {}
        for e in eds:
            j = e.get("jurisdiction")
            if j != _NL and e["name"] not in set(nl_names):
                others.setdefault(j, set()).add(e["name"])
        parts = []
        if nl_names:
            parts.append(f"{len(nl_names)} in Labrador: {_e(', '.join(nl_names))}")
        for j, ns in sorted(others.items(), key=lambda kv: -len(kv[1])):
            parts.append(f"{len(ns)} in {_e(j)}")
        body = "; ".join(parts) + "."
    return f'<h2>Ecodistricts {_lane("det")}</h2>\n<p style="font-size:14px;">{body}</p>'


def render_html(record: dict) -> str:
    cont = _by_name(record.get("continuous", []))
    cats = _by_name(record.get("categorical", []))
    slots = record.get("slots", {})
    prov = record.get("section_provenance", {})
    doc_label = _doc_label(record)  # CERQ / Nature Atlas / both (Build 11)

    climate_rows = []
    for key, label in _CLIMATE:
        m = cont.get(key)
        if m:
            val = f"{_fmt(m.get('mean'))} {_e(m.get('unit'))}".strip()
            rng = ""
            if m.get("min") is not None and m.get("max") is not None:
                rng = f'<span class="rng">{_fmt(m["min"])} to {_fmt(m["max"])}</span>'
            climate_rows.append(f"<tr><td>{_e(label)}</td><td>{val} {rng}</td></tr>")

    lc = cats.get("Land cover")
    lc_rows = []
    if lc:
        for s in lc.get("classes", [])[:6]:
            pct = round(s["proportion"] * 100, 1)
            pct = int(pct) if pct == int(pct) else pct
            lc_rows.append(f"<tr><td>{_e(s['label'])}</td><td>{pct}%</td></tr>")

    chips = [c for c in slots.get("chips", []) if c]
    chips_html = ""
    if chips:
        lis = "".join(f"<li>{_e(c)}</li>" for c in chips)
        chips_html = f'<h2>Distinguishing tags {_lane("llm")}{_basis(prov.get("chips"))}</h2>\n<ul class="chips">{lis}</ul>'

    note = record.get("source_note")
    note_html = f'<div class="note">{_e(note)}</div>' if note else ""

    ecod_html = _ecodistrict_block(record)

    change = slots.get("change_since_1995")
    change_html = (
        f'<div class="changed"><b>Change since the former delineation</b> {_basis(prov.get("change_since_1995"))}<br>{_e(change)}</div>'
        if change
        else ""
    )

    juris = record.get("jurisdictions") or []
    juris_html = ""
    if len({j for j, _ in juris}) > 1:
        def _p(x):
            r = round(x, 1)
            return int(r) if r == int(r) else r
        juris_html = (
            '<div class="meta" style="margin-top:4px;">'
            + " · ".join(f"{_p(p)}% {_e(j)}" for j, p in juris)
            + "</div>"
        )

    meta = record.get("provenance", {})

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{_e(record.get('ecoregion_name'))} factsheet preview</title>
<style>
  body {{ font-family: Georgia, 'Times New Roman', serif; color: #1c1c1a; background: #efece4;
         margin: 0; padding: 24px; }}
  .sheet {{ max-width: 800px; margin: 0 auto; background: #fff; border: 1px solid #d8d3c7;
           padding: 32px 44px; }}
  .banner {{ max-width: 800px; margin: 0 auto 12px; font: 12px/1.4 Arial, sans-serif; color: #6b6658; }}
  header {{ border-bottom: 2px solid #1c1c1a; padding-bottom: 12px; margin-bottom: 18px; }}
  .ecozone {{ font: 600 12px/1 Arial, sans-serif; letter-spacing: .08em; text-transform: uppercase; color: #8a5a2b; }}
  h1 {{ font-size: 28px; margin: 6px 0 4px; }}
  .meta {{ font: 13px/1 Arial, sans-serif; color: #555; }}
  .page {{ font: 600 11px/1 Arial, sans-serif; letter-spacing: .12em; text-transform: uppercase;
          color: #b07a3a; margin: 26px 0 4px; border-top: 1px solid #e7dfce; padding-top: 14px; }}
  h2 {{ font: 600 12px/1 Arial, sans-serif; letter-spacing: .06em; text-transform: uppercase;
       color: #444; margin: 18px 0 8px; }}
  p {{ font-size: 15px; line-height: 1.6; margin: 0 0 8px; }}
  .chips {{ list-style: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 6px; }}
  .chips li {{ background: #efe7d6; color: #5c4a22; border-radius: 12px; padding: 4px 12px;
              font: 13px/1.3 Arial, sans-serif; }}
  ul.hl {{ margin: 0; padding-left: 18px; font-size: 15px; line-height: 1.55; }}
  .cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 28px; margin-top: 8px; }}
  table {{ width: 100%; border-collapse: collapse; font: 14px/1.5 Arial, sans-serif; }}
  td {{ padding: 5px 0; border-bottom: 1px solid #eee; vertical-align: top; }}
  td:last-child {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .rng {{ color: #888; font-size: 12px; margin-left: 4px; }}
  .changed {{ font: italic 13px/1.55 Arial, sans-serif; color: #6b6658; background: #faf7f0;
             border-left: 3px solid #c9b98f; padding: 8px 12px; margin-top: 18px; }}
  .lane {{ font: 600 10px/1 Arial, sans-serif; letter-spacing: .05em; text-transform: uppercase;
          padding: 2px 7px; border-radius: 3px; margin-left: 6px; vertical-align: middle; }}
  .lane-llm {{ background: #ece8fb; color: #4a3f9e; }}
  .lane-det {{ background: #def0e9; color: #0f6e56; }}
  .basis {{ font: 600 10px/1 Arial, sans-serif; letter-spacing: .04em; text-transform: uppercase;
           padding: 2px 7px; border-radius: 3px; margin-left: 5px; vertical-align: middle; }}
  .basis-data {{ background: #def0e9; color: #0f6e56; }}
  .basis-document {{ background: #e6f1fb; color: #185fa5; }}
  .basis-inference {{ background: #faeeda; color: #854f0b; }}
  .crosswalk {{ font: 13px/1.5 Arial, sans-serif; color: #444; background: #f4f1ea;
               border-left: 3px solid #8a5a2b; padding: 8px 12px; margin: 8px 0; }}
  .note {{ font: italic 12px/1.5 Arial, sans-serif; color: #8a6d3b; background: #fbf6ea;
          border-left: 3px solid #e0c98a; padding: 8px 12px; margin: 8px 0; }}
  .ok {{ background: #def0e9; color: #0f6e56; font: 600 11px Arial, sans-serif; padding: 3px 9px; border-radius: 3px; }}
  .fail {{ background: #fde3e3; color: #a32d2d; font: 600 11px Arial, sans-serif; padding: 3px 9px; border-radius: 3px; }}
  footer {{ margin-top: 26px; padding-top: 10px; border-top: 1px solid #ddd; font: 11px/1.5 Arial, sans-serif; color: #8a857a; }}
</style></head><body>
<div class="banner">Dev preview. Prose blocks are LLM-generated (from source-document voice); numeric panels are deterministic roll-up. Draft pilot data.</div>
<div class="sheet">
  <header>
    <div class="ecozone">{_e(record.get('ecozone_name'))} ecozone</div>
    <h1>{_e(record.get('ecoregion_name'))}</h1>
    <div class="meta">{_fmt(record.get('total_area_km2'))} km² · {_e(record.get('ecodistrict_count'))} ecodistricts</div>
    {juris_html}
  </header>

  {note_html}

  <div class="page">Page 1</div>
  {_prose("Identity", slots.get("identity"), prov.get("identity"), doc_label)}
  {_prose("Distinguishing characteristics", slots.get("distinguishing"), prov.get("distinguishing"), doc_label)}
  {chips_html}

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
  {_indval_block(record)}

  <div class="page">Page 2</div>
  {_prose("Physical setting", slots.get("physical_setting"), prov.get("physical_setting"), doc_label)}
  {_prose("Soils, parent materials & permafrost", slots.get("soils_parent_materials_permafrost"), prov.get("soils_parent_materials_permafrost"), doc_label)}
  {_prose("Climate & hydrology", slots.get("climate_hydrology"), prov.get("climate_hydrology"), doc_label)}
  {_prose("Vegetation & land cover", slots.get("vegetation_landcover"), prov.get("vegetation_landcover"), doc_label)}
  {_bullets("Highlights and special features", slots.get("highlights"), prov.get("highlights"), doc_label)}
  {ecod_html}
  {change_html}

  <footer>
    Generated by {_e(meta.get('provider'))} · {_e(meta.get('model'))} · {_e(meta.get('generated_at'))}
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
