"""End-to-end orchestration.

    python -m ctef.pipeline --ecoregion "Alpine Arctic Torngat Mountains"
    python -m ctef.pipeline --list            # pilot manifest names
    python -m ctef.pipeline --list --all      # every ecoregion in the lookup
    python -m ctef.pipeline --batch           # run the whole pilot manifest
    python -m ctef.pipeline --ecoregion "..." --preview   # also emit HTML dev preview

Loads one ecoregion -> rolls up real numbers -> generates the three prose slots ->
validates number fidelity -> writes an auditable JSON record to ``outputs/``. On a
validation failure it regenerates once, then surfaces the result for human review.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from config.settings import get_settings

from .crosswalk import change_section
from .datacontract import to_dict
from .generate import generate_slots
from .ingest import load_factsheet_data
from .rollup import load_manifest, valid_ecoregion_names
from .species import indval_pilot_range
from .validate import validate_slots

OUTPUT_DIR = Path(__file__).resolve().parents[2] / "outputs"


def run_one(ecoregion: str) -> dict:
    settings = get_settings()
    fdata = load_factsheet_data(ecoregion)

    def _generate() -> tuple[dict, dict]:
        s, p = generate_slots(fdata, provider=settings.provider, model=settings.model)
        # change_since_1995 is deterministic: built only from the crosswalk + roll-up
        # (per-ecodistrict origin, jurisdiction scoping), never the LLM (Build 08 item 5).
        s["change_since_1995"] = change_section(fdata)
        p["change_since_1995"] = "data"
        return s, p

    slots, provenance = _generate()
    result = validate_slots(slots, fdata)
    regenerated = False
    if not result.passed:
        # Default policy: regenerate once, then surface for human review.
        regenerated = True
        slots, provenance = _generate()
        result = validate_slots(slots, fdata)

    rolled = to_dict(fdata)
    return {
        "ecoregion_id": fdata.ecoregion_id,
        "ecoregion_name": fdata.ecoregion_name,
        "ecozone_name": fdata.ecozone_name,
        "total_area_km2": fdata.total_area_km2,
        "ecodistrict_count": len(fdata.ecodistrict_ids),
        "ecodistrict_names": fdata.ecodistrict_names,
        "ecodistricts": rolled["ecodistricts"],
        "jurisdictions": rolled["jurisdictions"],
        # Owning jurisdiction = largest area share (Build 09 B1); decides which region set it belongs to.
        "owning_jurisdiction": fdata.jurisdictions[0][0] if fdata.jurisdictions else "",
        "scenario": fdata.crosswalk.change_type if fdata.crosswalk else "pending-crosswalk",
        "old_ecoregion": fdata.old_ecoregion,
        "slots": slots,
        "section_provenance": provenance,  # data / document / inference per slot
        "validation": {
            "passed": result.passed,
            "flagged": result.flagged,
            "regenerated_once": regenerated,
        },
        # Deterministic roll-up + crosswalk (audit trail + source for the preview panels).
        "continuous": rolled["continuous"],
        "categorical": rolled["categorical"],
        "crosswalk_matches": rolled["crosswalk_matches"],
        "source_note": fdata.source_note,
        "qa_notes": fdata.qa_notes,
        # Which documents were fed, by name only (never the source text itself). The preview needs
        # this for the per-section citation tag; Build 11 shipped without it, so every sheet fell
        # back to "Nature Atlas" and the Quebec sheets were mis-attributed.
        "source_documents": [e.document for e in fdata.excerpts],
        # How much of each source was read (Build 13). Audit trail, never rendered.
        "source_budget": fdata.source_budget,
        "references": fdata.references,
        # Scale anchor for the tree-species indicator: the observed pilot-set range (Build 12).
        "indval_pilot_range": list(indval_pilot_range() or []),
        "provenance": {
            "provider": settings.provider,
            "model": settings.model,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "data_status": fdata.status,
        },
    }


def _write_record(record: dict, out_path: Path, preview: bool) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    if preview:
        from .preview import render_preview

        html = render_preview(out_path)
        print(f"  preview -> {html}")


def _resolve_only(only: str) -> tuple[list[str] | None, int]:
    """Resolve a comma-separated --only subset to canonical names. Returns (names, exit_code);
    names is None on error. Every requested name must resolve, else we fail loudly (item 1)."""
    from .rollup import resolve_name

    requested = [n.strip() for n in only.split(",") if n.strip()]
    if not requested:
        print("[ERROR] --only was given but lists no names", file=sys.stderr)
        return None, 2
    selected: list[str] = []
    for req in requested:
        canonical = resolve_name(req)
        if canonical is None:
            print(f"[ERROR] --only: unknown ecoregion {req!r} (not in the lookup)", file=sys.stderr)
            return None, 2
        selected.append(canonical)
    return selected, 0


# Region codes -> owning-jurisdiction names (Build 09 B2). ALL is an explicit escape hatch.
REGION_NAMES = {"NL": "Newfoundland and Labrador", "QC": "Quebec"}


def _run_batch(preview: bool, only: str | None = None, region: str | None = None) -> int:
    if only:
        # Explicit names win: --only targets a subset regardless of owning jurisdiction.
        names, code = _resolve_only(only)
        if names is None:
            return code
    else:
        names = load_manifest()
        if not names:
            print("[ERROR] manifest is empty (data/labrador/labrador_ecoregions.txt)", file=sys.stderr)
            return 2
        # Default to the Labrador (NL) deliverable; always announce which region ran so a bare
        # --batch is never silently scoped.
        region = region or "NL"
        print(f"[region] {region}: generating manifest ecoregions owned by "
              f"{REGION_NAMES.get(region, 'every jurisdiction')}")
        if region != "ALL":
            from .rollup import owning_jurisdiction

            target = REGION_NAMES[region]
            names = [n for n in names if owning_jurisdiction(n) == target]
            if not names:
                print(f"[ERROR] no manifest ecoregions are owned by {target}", file=sys.stderr)
                return 2
    # Always announce the provider. PROVIDER defaults to `mock`, so a batch launched without it
    # set produces a full set of placeholder sheets that look exactly like real ones in the
    # summary line. Saying so up front is the cheapest guard against shipping mock text.
    settings = get_settings()
    print(f"[provider] {settings.provider} / {settings.model}")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results: list[tuple[str, str, str]] = []
    for name in names:
        try:
            record = run_one(name)
            out_path = OUTPUT_DIR / f"{record['ecoregion_id']}.json"
            _write_record(record, out_path, preview)
            ok = record["validation"]["passed"]
            results.append((name, "PASS" if ok else "FAIL", str(record["validation"]["flagged"])))
        except Exception as e:  # continue the batch on any failure
            if os.environ.get("CTEF_DEBUG"):
                raise
            results.append((name, "ERROR", f"{type(e).__name__}: {e}"))
        print(f"  [{results[-1][1]}] {name}")

    failures = [r for r in results if r[1] != "PASS"]
    print(f"\nBatch summary: {len(results) - len(failures)}/{len(results)} passed.")
    for name, status, info in failures:
        print(f"  [{status}] {name} — {info}")
    return 0 if not failures else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ctef.pipeline")
    parser.add_argument("--ecoregion", help='ecoregion name, e.g. "Alpine Arctic Torngat Mountains"')
    parser.add_argument("--out", default=None, help="output path (default: outputs/<slug>.json)")
    parser.add_argument("--list", action="store_true", help="list pilot manifest names and exit")
    parser.add_argument("--all", action="store_true", help="with --list: list every ecoregion in the lookup")
    parser.add_argument("--batch", action="store_true", help="run every ecoregion in the manifest")
    parser.add_argument("--only", default=None, help='with --batch: run only this comma-separated subset of ecoregions')
    parser.add_argument("--region", choices=["NL", "QC", "ALL"], default=None,
                        help="with --batch: generate ecoregions owned by this jurisdiction (default: NL)")
    parser.add_argument("--preview", action="store_true", help="also emit a self-contained HTML dev preview")
    args = parser.parse_args(argv)

    if args.list or args.all:
        names = sorted(valid_ecoregion_names()) if args.all else load_manifest()
        for n in names:
            print(n)
        return 0

    if args.batch:
        return _run_batch(preview=args.preview, only=args.only, region=args.region)

    if args.only:
        parser.error("--only is only valid together with --batch")
    if args.region:
        parser.error("--region is only valid together with --batch")

    if not args.ecoregion:
        parser.error("one of --ecoregion, --list, or --batch is required")

    try:
        record = run_one(args.ecoregion)
    except ValueError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 2
    except Exception as e:
        if os.environ.get("CTEF_DEBUG"):
            raise
        print(f"[ERROR] {type(e).__name__}: {e}", file=sys.stderr)
        print("  (set CTEF_DEBUG=1 for a full traceback)", file=sys.stderr)
        return 3

    out_path = Path(args.out) if args.out else OUTPUT_DIR / f"{record['ecoregion_id']}.json"
    _write_record(record, out_path, args.preview)

    passed = record["validation"]["passed"]
    status = "PASS" if passed else "FAIL — flagged for human review"
    print(f"[{status}] {record['ecoregion_id']} -> {out_path}")
    if not passed:
        print(f"  flagged: {record['validation']['flagged']}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
