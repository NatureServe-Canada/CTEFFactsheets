# Labrador pilot data — inventory

Everything Claude Code needs for Build 02 (ecodistrict → ecoregion roll-up) is in this folder.
Copied from the team Teams/OneDrive `CTEF info` package on 2026-06-24. Treat as working analysis
data for the pilot, not final published data.

## `tables/` - the authoritative numbers and lookups (numbers come ONLY from here)

- **`Ecodistrict_ply83_pnt23.csv`** — the join/lookup. One row per ecodistrict.
  Columns: `PRNAME, Ecophy, Ecodomain, Ecozone, Ecoprovince, Ecoregion, Ecodistrict,
  Shape_Length, Shape_Area, LINKID`. Join key = **`LINKID`** (e.g. `ED0706`). An ecoregion is
  selected by its **`Ecoregion` name string** (no CL code in this draft).
- **`ecodistrict_metrics/<VAR>_ecodistrict_metrics.csv`** — 30 ClORP variables, one table each,
  keyed by `LINKID`. Two shapes:
  - *Continuous* (`MAT, MWMT, MCMT, MAP, MSP, DD_0, DD5, CMI, CMD, RH, TD, Tave_wt/sp/sm/at,
    PPT_wt/sp/sm/at, Elev, Slope90, TRI90, VD300, DevBroad`): `mean, median, p10_threshold,
    p90_threshold, min, max, cell_count, zone_area_m2, area_from_cells_m2, data_coverage_prop, method`.
  - *Categorical* (`Landcov, LandReg, Surf, Gice, BedGeo, GeoMor90`): `data_area_m2`,
    `data_coverage_prop`, then `<class>_area_m2` / `<class>_prop` pairs.
- **`ecodistrict_metrics/<VAR>_class_columns.csv`** — decodes categorical class fields:
  `class_value, class_label, area_field, proportion_field`. Always use these for labels.
- **`README_ClORP_ecodistrict_metrics_20260622.md`** - the metrics package field definitions, QA notes,
  and roll-up guidance. Authoritative; read it.
- **`ClORP_ecodistrict_metrics_v14_WIDE_CATEGORICAL.py`** — the ArcPy script that generated the
  tables (reference for methodology; not run here).
- **`reference/`** — small lookups: `01_ClORP_Dataset_clean_comma.csv` (variable dictionary),
  `CTEF2019_LU.csv` / `Ecoregion2019_LU.csv` / `Ecozone2019_LU.csv` (2019 taxonomy, EN/FR),
  `Bedrock_Xwalk.csv` / `SurfGeo_Xwalk.csv` / `geomorphon_types.csv` / `Ground_ice_abundance_v1_1.csv`
  (class group crosswalks), and **`OLD_Labrador_ecoregions_summary.csv`** (the 10 old ecoregions
  A–J with names + area — for the change narrative / crosswalk).

## `sources/parks_ecoregions/` — qualitative source text (style + facts ONLY, never numbers)

Ten parks PDFs, one per OLD Labrador ecoregion. Map to the old codes in
`reference/OLD_Labrador_ecoregions_summary.csv`:

| file | old ecoregion |
|---|---|
| lab-1-low-arctic-tundra | A Low Arctic Tundra (Cape Chidley) |
| lab-2-alpine-tundra | B Alpine Tundra (Torngat) ← maps to new **Alpine Arctic Torngat Mountains** |
| lab-3-high-subarctic-tundra | C High Subarctic Tundra (Kingurutik-Fraser) |
| lab-4-coastal-barrens | D Coastal Barrens (Okak-Battle Harbour) |
| lab-5-mid-subarctic | E Mid Subarctic Forest (Lake Michikamau) |
| lab-6-high-boreal | F High Boreal Forest (Lake Melville) |
| lab-7-boreal-forest | G Mid Boreal Forest (Paradise River) |
| lab-8-low-subarctic | H Low Subarctic Forest (Mecatina River) |
| lab-9-string-bog | I String Bog (Eagle River Plateau) |
| lab10-forteau-barrens | J Forteau Barrens |

## `labrador_ecoregions.txt` — the pilot batch manifest (11 Labrador-mainland ecoregions)

## Git tracking
The heavy data is **git-ignored** (see the repo `.gitignore`) and must be pulled from the
Teams/OneDrive `CTEF info` package (path above): the ~14 MB metric tables under
`tables/ecodistrict_metrics/`, and the ~7.6 MB parks-ecoregion PDFs under
`sources/parks_ecoregions/` (PDF parsing is deferred — not yet used by the pipeline). The
small lookup, manifest, and `reference/` CSVs are committed. Roll-up tests
(`tests/test_rollup.py`) skip cleanly when the metric tables are absent.

## Arrived — the NL jurisdictional crosswalk (2026-06-30)
`tables/crosswalk/CTEF2026_PT_Crosswalk_ply_NL_20260630T160557Z.csv` + `NL_CTEF2026_Crosswalk_AI_Ready_Guide.md`.
Area-weighted Identity-overlay of each 2026 CTEF ecodistrict against the NL jurisdictional units
(`NL_LABRADOR_ECODISTRICTS` + the island `NL_NEWFOUNDLAND_ECOREGIONS_2022`). Gives, per CTEF ecoregion, the
dominant + secondary NL unit(s) with two-way overlap % and a split/merge/one-to-one relationship + a
description-reliance signal. This is the **jurisdictional** crosswalk (for description selection) — verified:
Torngat → NL Torngat 99.0% / 49.6% (a refinement). Read the guide; aggregate per its §11.2. Used by Build 05.

## Not copied (and why)
- **Labrador Nature Atlas Vol 1 & 2** (~120 MB) — too large for the repo. Location:
  `CTEF info/Template and Database/Reference examples/`. Extract text on demand if richer excerpts
  are needed.

## Still outstanding (NOT here yet — do not fabricate)
- **Nature Atlas Volume Two text, keyed to the NL units** — now the main gap. The crosswalk names the NL
  jurisdictional units, but the authoritative *descriptions* for them live in Nature Atlas Vol 2, which the
  repo's parks PDFs (an older, different delineation) do not cleanly match. Requested upstream.
- The **1995-framework stats crosswalk** + **1995/96 parallel metric values** — for the numeric old-vs-new
  comparison. Until these arrive, the "what changed since 1995" slot stays pending for *numbers* (the NL
  crosswalk can still supply a jurisdictional-relationship sentence).
