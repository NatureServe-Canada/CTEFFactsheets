"""End-to-end orchestration (brief §7).

    python -m ctef.pipeline --ecoregion labrador_eco_01

Loads one ecoregion -> generates the three slots -> validates number fidelity ->
writes an auditable JSON record to ``outputs/``. On a validation failure it
regenerates once, then surfaces the result for human review (and exits non-zero).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from config.settings import get_settings

from .generate import generate_slots
from .ingest import load_factsheet_data
from .validate import validate_slots

OUTPUT_DIR = Path(__file__).resolve().parents[2] / "outputs"


def run_one(ecoregion_id: str) -> dict:
    settings = get_settings()
    fdata = load_factsheet_data(ecoregion_id)

    slots = generate_slots(fdata, provider=settings.provider, model=settings.model)
    result = validate_slots(slots, fdata)
    regenerated = False
    if not result.passed:
        # Default policy: regenerate once, then surface for human review.
        regenerated = True
        slots = generate_slots(fdata, provider=settings.provider, model=settings.model)
        result = validate_slots(slots, fdata)

    return {
        "ecoregion_id": fdata.ecoregion_id,
        "ecoregion_name": fdata.ecoregion_name,
        "ecozone_name": fdata.ecozone_name,
        "scenario": fdata.crosswalk.change_type,
        "slots": slots,
        "validation": {
            "passed": result.passed,
            "flagged": result.flagged,
            "regenerated_once": regenerated,
        },
        "provenance": {
            "provider": settings.provider,
            "model": settings.model,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ctef.pipeline")
    parser.add_argument("--ecoregion", required=True, help="ecoregion id, e.g. labrador_eco_01")
    parser.add_argument("--out", default=None, help="output path (default: outputs/<id>.json)")
    args = parser.parse_args(argv)

    record = run_one(args.ecoregion)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = Path(args.out) if args.out else OUTPUT_DIR / f"{record['ecoregion_id']}.json"
    out_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

    passed = record["validation"]["passed"]
    status = "PASS" if passed else "FAIL — flagged for human review"
    print(f"[{status}] {record['ecoregion_id']} -> {out_path}")
    if not passed:
        print(f"  flagged: {record['validation']['flagged']}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
