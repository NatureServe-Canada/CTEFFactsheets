"""Lightweight HTML dev preview.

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
import re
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
    """What a 'document'-basis section cites, from the sheet's actual sources:
    CERQ (QC-owned), Nature Atlas (NL), or 'Atlas / CERQ' when both contribute.

    Reads ``source_documents`` (the compact list of document names the pipeline records).
    The pipeline previously omitted the sources from the record entirely, so
    every sheet fell through to "Nature Atlas" and the QC sheets were mis-attributed. The
    ``excerpts`` fallback keeps records built straight from ``to_dict`` working.
    """
    docs = list(record.get("source_documents") or []) or [
        e.get("document", "") for e in record.get("excerpts", [])
    ]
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


def _class_table(metric: dict | None, heading: str, limit: int = 5) -> str:
    """One categorical variable as a labelled share table, or "" when it cannot be shown.

    A variable whose class labels are raw codes, or where several classes share a label, is
    withheld: a row reading "T: 45%" tells a reader nothing and reads as a broken sheet. The
    values stay on the record, and the reason is recorded in the internal qa notes.
    """
    if not metric or metric.get("label_quality") or not metric.get("classes"):
        return ""
    rows = []
    for s in metric["classes"][:limit]:
        pct = round(s["proportion"] * 100, 1)
        pct = int(pct) if pct == int(pct) else pct
        rows.append(f"<tr><td>{_e(s['label'])}</td><td>{pct}%</td></tr>")
    return f'<p class="subhead">{_e(heading)}</p>\n<table>{"".join(rows)}</table>'


_INDVAL_GLOSS = (
    "Higher values indicate a stronger boreal tree-species signal (balsam fir, black and white "
    "spruce, jack pine, birch, poplar, aspen)."
)


def _indval_row(record: dict) -> tuple[str, str]:
    """The tree-species indicator, folded into the land-cover panel as one more row rather than left as an orphan number under its own heading. Returns (table row,
    one-line gloss).

    The value carries a scale anchor -- the observed range across the pilot set -- because a bare
    summed indicator score is uninterpretable. It is NOT a percentage, so it never takes a `%`,
    and no invented 0 to 100 framing or named "weak/strong" threshold is implied.
    """
    m = next((c for c in record.get("continuous", []) if c.get("name") == _INDVAL_NAME), None)
    if not m or m.get("mean") is None:
        return "", ""
    val = round(m["mean"], 1)
    val = int(val) if val == int(val) else val
    rng = record.get("indval_pilot_range") or []
    anchor = f' <span class="rng">pilot range {rng[0]} to {rng[1]}</span>' if len(rng) == 2 else ""
    row = (
        '<tr class="folded"><td>Boreal tree-species indicator</td>'
        f"<td>{val}{anchor}</td></tr>"
    )
    return row, _INDVAL_GLOSS


def _juris_label(j: str) -> str:
    return "Labrador" if j == _NL else j


def _ecodistrict_block(record: dict) -> str:
    """Every constituent ecodistrict, as a jurisdiction-grouped alphabetical table. Quebec names are included now that CERQ describes them, kept in their original
    French spelling.

    A name carried by two LINKIDs, one per jurisdiction (a border-split district such as
    *Basses collines de la Rivière Mistanipisipou*, ED0740 in NL and ED1406 in QC), appears
    ONCE with both jurisdictions named, so it cannot be mistaken for a duplication bug. The
    count line states the unit/name gap explicitly for the same reason: the roll-up is computed
    over LINKID reporting units, which is why the header count can exceed the number of names.
    """
    eds = [e for e in (record.get("ecodistricts") or []) if e.get("name")]
    names = [n for n in record.get("ecodistrict_names", []) if n]
    if not eds:  # no per-ecodistrict detail on the record: fall back to the plain name list
        if not names:
            return ""
        return (
            f'<h2>Ecodistricts {_lane("det")}</h2>\n'
            f'<p style="font-size:14px;">{_e(", ".join(names))}.</p>'
        )

    # name -> {jurisdiction: area}, so a shared name is grouped under its larger jurisdiction.
    # Internal whitespace runs in the source names are collapsed for display (a typo in the
    # lookup, not a spelling variant) -- the French spelling itself is left untouched.
    by_name: dict[str, dict[str, float]] = {}
    for e in eds:
        name = re.sub(r"\s+", " ", e["name"]).strip()
        by_name.setdefault(name, {})
        j = e.get("jurisdiction") or ""
        by_name[name][j] = by_name[name].get(j, 0.0) + (e.get("area_m2") or 0.0)

    primary: dict[str, list[str]] = {}  # jurisdiction -> its names
    juris_of: dict[str, list[str]] = {}  # name -> jurisdictions, largest share first
    for name, areas in by_name.items():
        ordered = [j for j, _a in sorted(areas.items(), key=lambda kv: -kv[1])]
        juris_of[name] = ordered
        primary.setdefault(ordered[0], []).append(name)

    # Distinct-name counts per jurisdiction (a shared name counts in each), for the count line.
    counts: dict[str, int] = {}
    for name, ordered in juris_of.items():
        for j in ordered:
            counts[j] = counts.get(j, 0) + 1
    # Labrador leads on a Labrador sheet, then the rest by descending count.
    ranked = sorted(counts.items(), key=lambda kv: (kv[0] != _NL, -kv[1], kv[0]))
    shared = sum(1 for o in juris_of.values() if len(o) > 1)

    distinct, units = len(by_name), len(eds)
    lead = f"{units} ecodistricts" if units == distinct else f"{units} ecodistrict units ({distinct} distinct names)"
    if len(ranked) == 1:
        line = f"{lead}, all in {_juris_label(ranked[0][0])}."
    else:
        line = f"{lead}: " + ", ".join(f"{c} in {_juris_label(j)}" for j, c in ranked)
        if shared:
            verb = "names occur" if shared > 1 else "name occurs"
            line += f"; {shared} {verb} in both jurisdictions"
        line += "."

    rows = ["<tr><th>Ecodistrict</th><th>Jurisdiction</th></tr>"]
    for j, _c in ranked:
        for name in sorted(primary.get(j, []), key=str.casefold):
            label = "; ".join(_juris_label(x) for x in juris_of[name])
            rows.append(f"<tr><td>{_e(name)}</td><td>{_e(label)}</td></tr>")
    return (
        f'<h2>Ecodistricts {_lane("det")}</h2>\n'
        f'<p style="font-size:14px;">{_e(line)}</p>\n'
        f'<table class="eds">{"".join(rows)}</table>'
    )


def _references_block(record: dict) -> str:
    """APA 7th reference list for the datasets this sheet actually used.
    Alphabetical by author, smaller type, end of page 2. Entries are resolved deterministically
    in ``references.py`` from the citations shipped with each dataset."""
    refs = [r.get("apa") for r in (record.get("references") or []) if r.get("apa")]
    if not refs:
        return ""
    lis = "".join(f"<li>{_e(r)}</li>" for r in refs)
    return f'<h2>References {_lane("det")}</h2>\n<ul class="refs">{lis}</ul>'


def render_html(record: dict) -> str:
    cont = _by_name(record.get("continuous", []))
    cats = _by_name(record.get("categorical", []))
    slots = record.get("slots", {})
    prov = record.get("section_provenance", {})
    doc_label = _doc_label(record)  # CERQ / Nature Atlas / both

    climate_rows = []
    for key, label in _CLIMATE:
        m = cont.get(key)
        if m:
            val = f"{_fmt(m.get('mean'))} {_e(m.get('unit'))}".strip()
            rng = ""
            if m.get("min") is not None and m.get("max") is not None:
                rng = f'<span class="rng">{_fmt(m["min"])} to {_fmt(m["max"])}</span>'
            climate_rows.append(f"<tr><td>{_e(label)}</td><td>{val} {rng}</td></tr>")

    # Both land-cover classifications are shown, each under its own heading, because they use
    # different vocabularies and different denominators: printing their figures unlabelled side
    # by side is what made the prose look like an arithmetic error.
    lc_html = "".join(
        _class_table(cats.get(name), label)
        for name, label in (
            ("Land cover register", "Land cover register"),
            ("Land cover", "2020 Canada Land Cover"),
        )
    )
    # The tree-species indicator rides in the land-cover panel as one more row.
    indval_row, indval_gloss = _indval_row(record)
    if indval_row:
        lc_html += f"<table>{indval_row}</table>"
    gloss_html = f'<p class="gloss">{_e(indval_gloss)}</p>' if indval_gloss else ""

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
  th {{ font: 600 11px/1.4 Arial, sans-serif; letter-spacing: .05em; text-transform: uppercase;
       color: #8a857a; text-align: left; padding: 0 0 4px; border-bottom: 1px solid #ddd; }}
  th:last-child {{ text-align: right; }}
  tr.folded td {{ border-top: 1px solid #ddd; padding-top: 8px; }}
  .gloss {{ font: 12px/1.5 Arial, sans-serif; color: #6b6658; margin: 8px 0 0; }}
  .subhead {{ font: 600 10px/1.4 Arial, sans-serif; letter-spacing: .06em; text-transform: uppercase;
             color: #8a857a; margin: 10px 0 2px; }}
  table.eds {{ font-size: 13px; }}
  table.eds td {{ padding: 3px 0; }}
  table.eds td:last-child {{ color: #6b6658; font-size: 12px; }}
  ul.refs {{ list-style: none; padding: 0; margin: 0;
            font: 12px/1.55 Arial, sans-serif; color: #444; }}
  ul.refs li {{ padding-left: 22px; text-indent: -22px; margin-bottom: 6px; }}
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
      {lc_html}
      {gloss_html}
    </div>
  </div>

  <div class="page">Page 2</div>
  {_prose("Physical setting", slots.get("physical_setting"), prov.get("physical_setting"), doc_label)}
  {_prose("Soils, parent materials & permafrost", slots.get("soils_parent_materials_permafrost"), prov.get("soils_parent_materials_permafrost"), doc_label)}
  {_prose("Climate & hydrology", slots.get("climate_hydrology"), prov.get("climate_hydrology"), doc_label)}
  {_prose("Vegetation & land cover", slots.get("vegetation_landcover"), prov.get("vegetation_landcover"), doc_label)}
  {_bullets("Highlights and special features", slots.get("highlights"), prov.get("highlights"), doc_label)}
  {ecod_html}
  {change_html}
  {_references_block(record)}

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
