---
title: "Using the Quebec CERQ Package in the Multi-Jurisdiction CTEF Ecoregion Workflow"
subtitle: "Implementation and AI-drafting instructions for Covenant"
version: "1.1"
date_updated: "2026-07-16"
workflow_scope: "Requested CTEF ecoregions only; Quebec evidence module; CERQ Levels 1–4"
expected_crosswalk_pattern: "CTEF2026_PT_Crosswalk_ply_QC_<run_id>.csv"
target_input: "Explicit ordered list of CTEF ecoregions"
level_5_policy: "Excluded"
---

# Using the Quebec CERQ Package in the Multi-Jurisdiction CTEF Ecoregion Workflow

## 1. Purpose and role of this package

This package is a **Quebec evidence module** for the CTEF ecoregion factsheet workflow. It is not a Newfoundland and Labrador-only workflow, and it is not a stand-alone national factsheet generator.

For each ecoregion explicitly requested for a run, the workflow must:

1. determine whether the 2026 CTEF ecoregion has a Quebec component;
2. if it does, use the Quebec crosswalk to identify the overlapping Quebec Cadre écologique de référence du Québec (CERQ) units;
3. decode the CERQ Level 3 and Level 4 abiotic codes;
4. retrieve only the relevant Quebec narrative source sections;
5. prepare an auditable evidence bundle for the **Quebec component**; and
6. combine that bundle later with evidence from Newfoundland and Labrador, Ontario, Manitoba, Nunavut, or any other jurisdiction intersected by the same CTEF ecoregion.

A CTEF ecoregion is the national target. `PRNAME = Quebec / Québec` identifies the jurisdictional slice represented by this crosswalk; it is **not** part of the national ecoregion identity.

## 2. Non-negotiable division of work

### 2.1 Deterministic code must perform

- target-list validation and routing;
- file discovery and version selection;
- exact target matching;
- crosswalk filtering;
- domain-table joins;
- area aggregation and percentages;
- missing/unmatched-area calculations;
- unresolved-code detection;
- source-section routing; and
- output-count and QA checks.

### 2.2 The language model may perform

- controlled French-to-English working translations;
- interpretation of already decoded CERQ terms;
- synthesis of Level 1 narrative with Level 3 and Level 4 structured evidence;
- comparison of dominant and secondary Quebec patterns;
- concise drafting for the factsheet sections; and
- wording of uncertainty and jurisdictional scope.

### 2.3 The language model must not perform invisibly

- raw spatial joins;
- row counting as a substitute for area calculations;
- unverified code matching;
- arithmetic that is not returned in an auditable table;
- selection of which ecoregions to generate; or
- extrapolation from Quebec evidence to the full ecoregion without support from other jurisdictions or national data.

The production language model should receive a compact, decoded evidence bundle rather than the entire crosswalk and all full-text PDFs.

## 3. Run input: an explicit ecoregion list

Every run begins with an **ordered, explicit target list**. Do not infer the target set from the available files and do not run all ecoregions found in the Newfoundland and Labrador or Quebec crosswalks.

Recommended run manifest:

```yaml
run_id: "pilot_2026_07_16"
target_ecoregions:
  - target_id: "test_001"
    ecoregion: "Alpine Arctic Torngat Mountains"
    ecozone: "Arctic Cordillera"
    ecoprovince: null
  - target_id: "test_002"
    ecoregion: "Michikamau-Smallwood"
    ecozone: "Taiga Shield"
    ecoprovince: null
  - target_id: "test_003"
    ecoregion: "Middle and Lower Côte-Nord Plateau"
    ecozone: "Boreal Shield"
    ecoprovince: null
```

Only `ecoregion` is required for the present Quebec CSV. `target_id`, `ecozone`, and `ecoprovince` are strongly recommended because the crosswalk does not contain a durable CTEF ecoregion identifier and an ecoregion name may not always be globally unique.

### 3.1 Matching rules

For matching only:

1. normalize Unicode to NFC;
2. trim leading and trailing whitespace;
3. collapse repeated internal whitespace;
4. normalize hyphen, en dash, em dash, and minus characters to one comparison character; and
5. compare case-insensitively.

After matching, always restore and report the canonical CTEF name exactly as stored in the crosswalk.

Do not use fuzzy semantic matching. If normalization produces zero matches or more than one valid CTEF target, return a review status rather than choosing a unit.

### 3.2 Required list controls

- Preserve the input order.
- Return one run-status record for every requested ecoregion.
- Do not add ecoregions that were not requested.
- Do not silently drop a requested ecoregion.
- Flag duplicates in the input list.
- Confirm at the end that:

```text
number of requested targets = number of target status records
```

A target with no Quebec component still receives a status record: `QC_NOT_PRESENT`. That is not a failed factsheet run; it means the Quebec module is not applicable to that target.

## 4. Source package and file roles

Use one authoritative copy of each logical file in the run directory. If duplicate filenames such as `(1)` or `(2)` are present, do not select the newest-looking file automatically. Resolve duplicates in a source manifest or fail the preflight check.

### 4.1 Core files

| Logical source ID | Expected file | Use |
|---|---|---|
| `QC_XW_2026` | `CTEF2026_PT_Crosswalk_ply_QC_<run_id>.csv` | CTEF-to-CERQ spatial relationships and overlap areas |
| `QC_DOM_FORME` | `CR_DOM_FORME.csv` | Decode N3 and N4 landform codes |
| `QC_DOM_MORPHO` | `CR_DOM_MORPHO.csv` | Decode N3 and N4 morphology codes |
| `QC_DOM_DEPOT` | `CR_DOM_DEPOT.csv` | Decode N3 and N4 surface-deposit codes |
| `QC_DOM_GEOLOGIE` | `CR_DOM_GEOLOGIE.csv` | Decode N3 and N4 geology codes |
| `QC_DOM_STRUCTURE` | `CR_DOM_STRUCTURE_RELIEF.csv` | Decode N4 relief-structure codes |
| `QC_DOM_COURANT` | `CR_DOM_COURANT.csv` | Decode N3 current codes where applicable |
| `QC_DOM_SALINITE` | `CR_DOM_SALINITE.csv` | Decode N3 salinity codes where applicable |
| `QC_L1_NARRATIVE` | `provinces-naturelles.pdf` | Official Level 1 natural-province descriptions |
| `QC_CERQ_GUIDE` | `GUIDE_UTILISATEUR_CERQ.pdf` | Hierarchy, field interpretation, name comparison, and deposit-code guidance |

### 4.2 Conditional Level 2 source

| Logical source ID | File | Use restriction |
|---|---|---|
| `QC_L2_BTSL_2021` | `Li2021_Description-sommaire-des-regions-naturelles-des-basses-terres-du-Saint-Laurent.pdf` | Use only for Level 2 codes `B01`, `B02`, or `B03` |

Do not use the Basses-terres du Saint-Laurent descriptions for northern or Labrador-border units.

### 4.3 Reference-only source

| Logical source ID | File | Use restriction |
|---|---|---|
| `QC_CERQ_CONCEPTS_2019` | `cadre-eco-ref-perspective-historique-concepts-applications.pdf` | CERQ concepts, terminology, and methods; not a complete unit-by-unit description source |

### 4.4 Excluded from this Levels 1–4 workflow

- CERQ Level 5 or lower;
- `CR_DOM_DECLIVITE.csv`;
- `CR_DOM_DRAINAGE.csv`;
- the Lotbinière Level 5–7 publication; and
- `PT_QC_N4_ZONE_TER`, until its own approved legend or value-domain table is supplied.

N3 MORPHO and N4 MORPHO are valid and must be used.

## 5. What one crosswalk row means

One row is one polygon piece produced by an identity overlay between a Quebec slice of a 2026 CTEF ecodistrict and the Quebec CERQ source layer.

Therefore:

- a row is not a whole CTEF ecoregion;
- a row is not necessarily a whole CTEF ecodistrict;
- a row is not a whole CERQ unit; and
- row counts have no ecological meaning.

Use `XW_AREA_M2` as the primary area weight.

## 6. National target identity versus jurisdictional slice

### 6.1 National target

For the current ecoregion workflow, the national target is identified from the explicit run manifest. Within a jurisdictional crosswalk, select rows using the normalized exact value of `Ecoregion`, optionally constrained by `Ecozone` and `Ecoprovince` when supplied.

Do **not** use `PRNAME + Ecoregion` as the identity of the national target. That would split one cross-jurisdictional CTEF ecoregion into separate jurisdiction-specific targets.

### 6.2 Quebec evidence slice

The Quebec module output must retain:

```text
TARGET_ECOREGION = canonical CTEF ecoregion name
EVIDENCE_JURISDICTION = Quebec
CROSSWALK_PRNAME = Quebec / Québec
```

Other jurisdiction modules should return evidence bundles using the same national target key and their own `EVIDENCE_JURISDICTION`.

## 7. Preflight validation

Before processing the target list, verify the following.

### 7.1 File checks

- exactly one authoritative crosswalk is selected;
- all required domain files are present;
- Level 1 and guide PDFs are present;
- conditional and reference-only files are registered correctly; and
- source file hashes or modification metadata are recorded in the run manifest.

### 7.2 Crosswalk checks

Required columns include:

```text
PRNAME
Ecozone
Ecoprovince
Ecoregion
Ecodistrict
LINKID
XW_UID
XW_RUN_ID
XW_RUN_UTC
XW_PT_CODE
XW_PT_INPUT_ID
XW_MATCHED
XW_AREA_M2
XW_CTEF_AREA_M2
PT_QC_N1_ID_NIV_01
PT_QC_N2_ID_NIV_02
PT_QC_N3_ID_NIV_03
PT_QC_N4_ID_NIV_04
```

Also verify:

- `XW_UID` is unique;
- only one `XW_RUN_ID` is present;
- `XW_PT_CODE = QC` for all rows;
- `PRNAME = Quebec / Québec` for all rows;
- `XW_AREA_M2` is numeric and greater than zero;
- no duplicate overlay rows exist; and
- rows with blank `XW_PT_INPUT_ID` also have blank CERQ IDs and are retained as unmatched Quebec coverage.

### 7.3 Area-balance check

For each selected target, compare:

```text
A = sum(XW_AREA_M2 for all selected rows)
B = sum(one validated XW_CTEF_AREA_M2 value per unique LINKID)
```

The difference should be within a documented numeric tolerance. A material difference indicates duplicated rows, missing overlay pieces, or inconsistent source areas and must be reviewed before drafting.

### 7.4 Domain-coverage check

At the start of every run, compare every unique field-and-code combination used by the selected targets with its assigned domain table. Do not rely only on a hard-coded list of known unresolved values.

## 8. Selecting valid Quebec CERQ records

For a requested ecoregion, first retain **all** rows matching the target for Quebec-slice area accounting.

A row is valid for CERQ interpretation when:

```text
XW_PT_CODE = QC
XW_PT_INPUT_ID = QC_CERQ2026_NIV4_DISTRICT_ECOLOGIQUE
PT_QC_N1_ID_NIV_01 is not blank
PT_QC_N2_ID_NIV_02 is not blank
PT_QC_N3_ID_NIV_03 is not blank
PT_QC_N4_ID_NIV_04 is not blank
```

Do not rely on `XW_MATCHED` alone. In the current package, blank-source rows may still carry `XW_MATCHED = 1`.

Calculate:

```text
QC_SLICE_AREA_M2 = sum(XW_AREA_M2 for all target rows)
QC_CERQ_MATCHED_AREA_M2 = sum(XW_AREA_M2 for valid CERQ rows)
QC_UNMATCHED_AREA_M2 = QC_SLICE_AREA_M2 - QC_CERQ_MATCHED_AREA_M2
QC_CERQ_COVERAGE_PCT = 100 * QC_CERQ_MATCHED_AREA_M2 / QC_SLICE_AREA_M2
```

For each CERQ unit or observed joint signature, calculate both:

```text
PCT_OF_QC_SLICE = 100 * grouped_area / QC_SLICE_AREA_M2
PCT_OF_MATCHED_QC = 100 * grouped_area / QC_CERQ_MATCHED_AREA_M2
```

Use the first percentage to communicate coverage of the Quebec slice and the second to compare mapped CERQ patterns after excluding unmatched areas.

Do not use `XW_CTEF_PCT` or `XW_PT_PCT` by summing row values. Recompute all reported percentages from area.

The Quebec crosswalk alone does not provide the denominator for the full Canada-wide ecoregion. A final Quebec jurisdiction share may be calculated only with an authoritative full-ecoregion area supplied by the national workflow.

## 9. CERQ Levels 1–4 and their use

| CERQ level | French term | Working English term | Use in the CTEF ecoregion workflow |
|---:|---|---|---|
| 1 | Province naturelle | Natural province | Broad Quebec geological, physiographic, climatic, and landscape context |
| 2 | Région naturelle | Natural region | Main regional setting for the Quebec component; not a formal CTEF equivalence |
| 3 | Ensemble physiographique | Physiographic unit | Intermediate physiographic composition and dominant abiotic attributes |
| 4 | District écologique | Ecological district | Fine-scale physical-setting variability and contributing district detail |

CERQ levels are nested, and their percentages describe the same Quebec area at different levels. Do not add percentages across levels.

Do not state or imply:

```text
CERQ Level 1 = CTEF ecozone
CERQ Level 2 = CTEF ecoregion
CERQ Level 3 = CTEF ecodistrict
```

Relationships are established by spatial overlap only.

## 10. Crosswalk fields

### 10.1 CERQ Level 1

```text
ID:            PT_QC_N1_ID_NIV_01
French name:   PT_QC_N1_NOM_PROV_N
English name:  PT_QC_N1_NAM_PROV_N
```

### 10.2 CERQ Level 2

```text
ID:            PT_QC_N2_ID_NIV_02
French name:   PT_QC_N2_NOM_REG_NA
English name:  PT_QC_N2_NAM_REG_NA
```

### 10.3 CERQ Level 3

```text
ID:             PT_QC_N3_ID_NIV_03
French name:    PT_QC_N3_NOM_ENS_PH
Landform:       PT_QC_N3_FORME
Morphology:     PT_QC_N3_MORPHO
Surface deposit:PT_QC_N3_DEPOT
Geology:        PT_QC_N3_GEOLO
Salinity:       PT_QC_N3_SALINITE
Current:        PT_QC_N3_COURANT
```

### 10.4 CERQ Level 4

```text
ID:               PT_QC_N4_ID_NIV_04
French name:      PT_QC_N4_NOM_DIST_E
Relief structure: PT_QC_N4_STRUCTURE
Landform:         PT_QC_N4_FORME
Morphology:       PT_QC_N4_MORPHO
Surface deposit:  PT_QC_N4_DEPOT
Geology:          PT_QC_N4_GEOLO
Do not interpret: PT_QC_N4_ZONE_TER
```

## 11. Field-to-domain lookup manifest

Match using the composite key **crosswalk field + code**.

| Crosswalk field | Domain file |
|---|---|
| `PT_QC_N3_FORME` | `CR_DOM_FORME.csv` |
| `PT_QC_N4_FORME` | `CR_DOM_FORME.csv` |
| `PT_QC_N3_MORPHO` | `CR_DOM_MORPHO.csv` |
| `PT_QC_N4_MORPHO` | `CR_DOM_MORPHO.csv` |
| `PT_QC_N3_DEPOT` | `CR_DOM_DEPOT.csv` |
| `PT_QC_N4_DEPOT` | `CR_DOM_DEPOT.csv` |
| `PT_QC_N3_GEOLO` | `CR_DOM_GEOLOGIE.csv` |
| `PT_QC_N4_GEOLO` | `CR_DOM_GEOLOGIE.csv` |
| `PT_QC_N3_SALINITE` | `CR_DOM_SALINITE.csv` |
| `PT_QC_N3_COURANT` | `CR_DOM_COURANT.csv` |
| `PT_QC_N4_STRUCTURE` | `CR_DOM_STRUCTURE_RELIEF.csv` |

## 12. Domain lookup rules

1. Read all code columns as text.
2. Preserve leading zeros.
3. Preserve the original crosswalk value.
4. Trim surrounding whitespace before lookup.
5. Treat `NA` and `na` as `NOT_APPLICABLE`.
6. Treat blank values as `MISSING`, not as `NOT_APPLICABLE`.
7. Where a domain row has a blank `CODE` but `DESCRIPTIO` begins with `NA :`, use it as the NA definition.
8. Use `DESCRIPTIO` as the official French decoded label.
9. Use `DEFINITION` as supporting interpretive detail where present.
10. Do not use the older `NIV_3` and `NIV_4` flags as hard rejection rules. The domain dictionary predates the updated spatial linework.
11. If a code is not found in its assigned domain, return `UNRESOLVED_CODE`.
12. Never borrow the meaning of the same code from a different field.
13. Never choose the closest-looking code.
14. Retain the official French term in the evidence bundle.
15. Mark an AI-produced English rendering as `WORKING_TRANSLATION` unless a controlled English label is supplied.

Recommended decoded record:

```json
{
  "cerq_level": 4,
  "unit_id": "L060109",
  "unit_name_fr": "Massif de Vallée de la rivière Du Vent D'Ouest",
  "field": "PT_QC_N4_FORME",
  "code": "MA",
  "label_fr": null,
  "definition_fr": null,
  "lookup_status": "UNRESOLVED_CODE",
  "dictionary_source": "QC_DOM_FORME",
  "overlap_area_m2": 54076570.03
}
```

## 13. How to use each CERQ level

### 13.1 Level 1 — official broad narrative

1. Group valid records by Level 1 ID and names.
2. Sum overlap area and calculate shares of the Quebec slice.
3. Retrieve only the matching Level 1 profile from `provinces-naturelles.pdf`.
4. Use it for broad context: geological framework, large-scale relief, regional climate, glacial history, hydrological setting, and broad landscape/vegetation pattern.
5. Scope every statement to the natural province or Quebec component.
6. Do not apply every Level 1 characteristic to every nested CTEF polygon.
7. If several natural provinces contribute, distinguish dominant and secondary contexts by area and ecological relevance.

Source status:

```text
OFFICIAL_QC_NARRATIVE
```

### 13.2 Level 2 — official narrative where available; otherwise controlled synthesis

1. Group by Level 2 ID and names.
2. Use the French and English names supplied in the crosswalk as the controlled labels.
3. Use `QC_L2_BTSL_2021` only for `B01`, `B02`, or `B03` and retrieve only the matching section.
4. For all other Level 2 units, do not claim an official narrative is present in this package.
5. Build a Level 2 interpretation from:
   - its parent Level 1 narrative;
   - nested area-weighted Level 3 evidence;
   - nested area-weighted Level 4 evidence; and
   - any separately approved, geographically relevant source.
6. Label derived Level 2 text:

```text
CTEF_SYNTHESIS_FROM_CERQ_STRUCTURED_DATA
```

Never label it as an official Quebec Level 2 description.

### 13.3 Level 3 — physiographic units

1. Group by `PT_QC_N3_ID_NIV_03` and `PT_QC_N3_NOM_ENS_PH`.
2. Decode `FORME`, `MORPHO`, `DEPOT`, `GEOLO`, `SALINITE`, and `COURANT`.
3. Treat these as general or dominant attributes assigned to the Level 3 unit.
4. Use Level 3 to describe the main physiographic components of the Quebec slice.
5. Use `SALINITE` and `COURANT` only when applicable and relevant to a coastal or marine component.
6. Preserve the actual attribute combination attached to each Level 3 unit.

Source status:

```text
CERQ_STRUCTURED_ATTRIBUTE
```

### 13.4 Level 4 — ecological districts

1. Group by `PT_QC_N4_ID_NIV_04` and `PT_QC_N4_NOM_DIST_E`.
2. Decode `STRUCTURE`, `FORME`, `MORPHO`, `DEPOT`, and `GEOLO`.
3. Treat these as dominant/general physical attributes assigned to the ecological district.
4. Use Level 4 to describe district-scale variability and differences among CTEF ecodistricts nested in the requested ecoregion.
5. Preserve actual joint signatures:

```text
STRUCTURE + FORME + MORPHO + DEPOT + GEOLO
```

6. Aggregate the area of observed signatures.
7. Do not create a synthetic signature by combining independent modal values that never co-occur in a source record.

Source status:

```text
CERQ_STRUCTURED_ATTRIBUTE
```

## 14. Correct interpretation of overlap percentages

The crosswalk can support a statement such as:

> Within the Quebec component, districts assigned a dominant thin-till deposit code account for X% of the mapped CERQ overlap.

It does not by itself support:

> X% of the ground is covered by thin till.

The first statement describes the overlap area of districts classified by their dominant/general attribute. The second claims actual surface coverage and would require the detailed CERQ composition tables or another spatial source.

Preferred wording:

- “The Quebec component intersects…”
- “Contributing Quebec CERQ units are predominantly characterized by…”
- “The dominant mapped CERQ classification is…”
- “The structured CERQ attributes indicate…”

Avoid:

- “X% of the landscape consists of…” when X is only an overlap share of classified units;
- “the entire ecoregion is…” based on Quebec evidence alone; and
- unsupported causal statements.

## 15. Routing Quebec evidence into the factsheet sections

| Factsheet section | Quebec evidence that may be used | Limits |
|---|---|---|
| Distinguishing characteristics | Strong Level 1 narrative plus distinctive, corroborated N3/N4 patterns | Generalize to the full ecoregion only when supported beyond Quebec |
| Physical setting | N1 narrative; N3/N4 structure, form, morphology, geology | Primary use of the CERQ package |
| Soils and parent materials | N3/N4 deposit codes and definitions | Do not infer soil orders, fertility, drainage, or permafrost from deposit codes alone |
| Climate and hydrology | Broad N1 narrative; applicable N3 current/salinity | Do not replace controlled national climate statistics |
| Vegetation and land cover | Broad N1 narrative only when relevant and carefully scoped | Do not replace controlled land-cover summaries or infer vegetation from abiotic codes |
| Ecodistrict variability | N4 districts, joint signatures, and area shares | Preserve Quebec scope and CTEF ecodistrict names separately |
| Changes/crosswalk context | CERQ IDs/names and overlap relationships | Do not confuse current CTEF names with Quebec source-unit names |
| Sources | Only Quebec files actually used for the target | Keep internal statement-level traceability even if the public citation list is shorter |

## 16. Multi-jurisdiction synthesis rules

The final ecoregion writer should receive one evidence bundle per intersecting jurisdiction.

Each statement candidate must carry:

```text
TARGET_ECOREGION
EVIDENCE_JURISDICTION
SOURCE_ID
SOURCE_TYPE
SOURCE_SCOPE
ECOLEVEL
UNIT_ID
OVERLAP_AREA
OVERLAP_SHARE
DESCRIPTION_STATUS
```

When merging jurisdiction bundles:

1. **Common pattern:** If Quebec and another jurisdiction independently support the same characteristic, it may be stated for the broader ecoregion with both sources attached.
2. **Jurisdiction-specific pattern:** If the characteristic is supported only in Quebec, scope it to “the Quebec portion” or an identified part of the ecoregion.
3. **Contrasting pattern:** If jurisdictions differ, describe the variation rather than selecting one account.
4. **Minor but distinctive component:** A smaller jurisdictional share may still merit mention when it contains a feature important to the identity or variability of the ecoregion.
5. **Broad-parent caution:** Level 1 context has lower spatial specificity than an overlapping Level 3 or Level 4 unit and should not override finer evidence.
6. **No majority shortcut:** Do not assume the jurisdiction occupying the largest area supplies the only valid description.
7. **No source leakage:** Do not use Quebec text to describe a non-Quebec portion unless another source supports the same interpretation.
8. **No duplicate prose:** Consolidate repeated characteristics while retaining all supporting jurisdiction/source links.

The final national synthesis should distinguish:

```text
SUPPORTED_ACROSS_ECOREGION
SUPPORTED_FOR_QUEBEC_COMPONENT
SUPPORTED_FOR_OTHER_JURISDICTION_COMPONENT
CONTRAST_OR_VARIABILITY
INSUFFICIENT_EVIDENCE
```

## 17. Source retrieval and context control

For each requested target:

1. identify the overlapping Level 1 and Level 2 codes from the crosswalk;
2. extract only the relevant profile or section from each approved PDF;
3. decode only the N3/N4 codes used by that target;
4. construct compact, area-weighted tables;
5. pass those excerpts and tables to the language model; and
6. retain file, page/section, unit ID, field, code, and area in the source trace.

Do not pass every Quebec PDF in full to every target. Irrelevant context increases cost and the risk of geographic source leakage.

## 18. Required Quebec evidence bundle

Return one Quebec module record for every requested target.

### 18.1 When Quebec is not present

```json
{
  "target_id": "test_004",
  "target_ecoregion": "Example Ecoregion",
  "jurisdiction": "Quebec",
  "status": "QC_NOT_PRESENT",
  "qc_slice_area_m2": 0,
  "evidence": []
}
```

### 18.2 When Quebec is present

Return:

1. target identification and canonical CTEF name;
2. module status;
3. Quebec slice area;
4. matched and unmatched CERQ area;
5. coverage percentage;
6. Level 1 table and relevant official narrative excerpt references;
7. Level 2 table and description status;
8. Level 3 decoded table;
9. Level 4 decoded table;
10. observed N3 and N4 joint signatures;
11. concise Quebec physical-setting synthesis;
12. CTEF ecodistrict variability notes;
13. unresolved-code report;
14. source-use list; and
15. statement-level source trace.

Recommended statuses:

```text
QC_PROCESSED
QC_PROCESSED_WITH_WARNINGS
QC_NOT_PRESENT
TARGET_NOT_FOUND
TARGET_AMBIGUOUS
SOURCE_PACKAGE_ERROR
AREA_BALANCE_ERROR
NO_VALID_CERQ_RECORDS
```

## 19. Known gaps and current-package warnings

### 19.1 Version difference

Record the versions separately:

```text
SPATIAL_SOURCE_VERSION = updated Quebec linework used in the 2026 crosswalk
DOMAIN_DICTIONARY_VERSION = CERQ 2018 CR_DOM tables
```

A successful code match suggests continuity but does not prove that every definition is unchanged. Preserve this version note in internal QA.

### 19.2 Known unresolved codes in the supplied province-wide crosswalk

The current package has these unresolved field-and-code combinations and they must be recomputed during preflight:

```text
PT_QC_N4_FORME = MA
PT_QC_N4_DEPOT = 10
PT_QC_N4_DEPOT = 10AG
PT_QC_N4_DEPOT = 8AA
```

Do not guess their meanings. `PT_QC_N4_FORME = MA` occurs in a Labrador-border target and is relevant to testing.

### 19.3 Level 2 narrative gap

Only B01, B02, and B03 have an approved unit-specific Level 2 narrative in this package. Other Level 2 prose is a CTEF synthesis from structured evidence unless another approved regional source is added.

### 19.4 Unmatched Quebec areas

Some Quebec slice rows lack CERQ attributes. Retain their area in QA and disclose the coverage gap. Do not treat them as absence of a physical characteristic.

### 19.5 N4 `ZONE_TER`

Exclude this field from interpretation until a controlled dictionary is provided.

## 20. Source classification and citations

Use these source classes internally:

```text
OFFICIAL_QC_NARRATIVE
CERQ_STRUCTURED_ATTRIBUTE
CTEF_CROSSWALK_CALCULATION
CTEF_SYNTHESIS
WORKING_TRANSLATION
UNRESOLVED
```

Recommended Quebec references for the source manifest:

### CERQ user guide

Direction de l’expertise en biodiversité. (2018). *Guide d’utilisation du Cadre écologique de référence du Québec (CERQ), version de diffusion 2018*. Ministère du Développement durable, de l’Environnement et de la Lutte contre les changements climatiques.

### Level 1 natural provinces

Li, T., Ducruc, J.-P., Côté, M.-J., Bellavance, D., & Poisson, F. (2019). *Les provinces naturelles : première fenêtre sur l’écologie du Québec*. Ministère de l’Environnement et de la Lutte contre les changements climatiques, Direction de la connaissance écologique.

### Conditional Level 2 source

Li, T. (2021). *Le cadre écologique de référence du Québec : description sommaire des régions naturelles des basses-terres du Saint-Laurent*. Ministère de l’Environnement et de la Lutte contre les changements climatiques, Direction de la connaissance écologique.

### Concepts and methods

Ducruc, J.-P., Poisson, F., Gerardin, V., Domon, G., Ruiz, J., & Medina Mena, J. E. (2019). *Le cadre écologique de référence du Québec : perspectives historiques, concepts et applications*. Ministère de l’Environnement et de la Lutte contre les changements climatiques.

### Internal crosswalk

Use the official project-author and data-custodian wording supplied by CTEF-IST. At minimum, record the CSV filename, `XW_RUN_ID`, `XW_RUN_UTC`, and the Quebec source-layer identifier.

Only list a narrative publication as used for a target when the workflow actually retrieved evidence from it.

## 21. Covenant implementation checklist

- [ ] Read an explicit ordered ecoregion target list.
- [ ] Do not let the AI choose or expand the target set.
- [ ] Produce one status record per requested target.
- [ ] Treat Quebec as an optional jurisdictional evidence module.
- [ ] Match national targets without using `PRNAME` as part of national identity.
- [ ] Return `QC_NOT_PRESENT` when appropriate and continue the run.
- [ ] Validate one authoritative copy of each source file.
- [ ] Perform domain joins and area calculations in deterministic code.
- [ ] Use N3 and N4 MORPHO.
- [ ] Exclude DECLIVITE, DRAINAGE, Level 5+, and N4 ZONE_TER.
- [ ] Preserve French names, codes, and source versions.
- [ ] Flag every unresolved code.
- [ ] Retrieve only relevant PDF sections.
- [ ] Scope Quebec-only evidence to the Quebec component.
- [ ] Merge Quebec evidence with other jurisdiction bundles only after jurisdiction-specific processing.
- [ ] Keep statement-level source traceability.
- [ ] Require human ecological review before acceptance.

## 22. Copy-ready contract for the Quebec preprocessor

```text
INPUT
- ordered TARGET_ECOREGIONS manifest
- one authoritative Quebec crosswalk CSV
- seven authoritative CERQ domain CSVs
- approved Quebec narrative/reference PDFs

FOR EACH REQUESTED TARGET
1. Resolve the target to exactly one canonical CTEF ecoregion value.
2. If no row exists in the Quebec crosswalk, return QC_NOT_PRESENT.
3. Otherwise retain all Quebec target rows for slice-area accounting.
4. Separate valid CERQ rows using XW_PT_INPUT_ID and complete N1-N4 IDs.
5. Calculate Quebec slice, matched, unmatched, and coverage areas.
6. Decode all target-used codes using FIELD + CODE.
7. Flag unresolved codes; never infer them.
8. Aggregate N1, N2, N3, N4 units and observed joint signatures by XW_AREA_M2.
9. Retrieve only the source sections applicable to the overlapping N1/N2 units.
10. Build a compact Quebec evidence bundle with source scope and traceability.
11. Return exactly one Quebec module status record for the target.

POST-RUN
- verify output target count equals requested target count;
- verify no unrequested target was generated;
- write a run-level unresolved-code report;
- write a run-level source-use report; and
- preserve the requested target order.
```

## 23. Copy-ready prompt for the drafting model

```text
You are drafting ecological text from a preprocessed Quebec evidence bundle for
one requested 2026 CTEF ecoregion.

The national target ecoregion may cross several jurisdictions. The supplied bundle
contains evidence only for the Quebec component. Do not describe Quebec evidence
as applying to the full ecoregion unless the bundle explicitly marks the statement
SUPPORTED_ACROSS_ECOREGION.

Use CERQ Levels 1–4 only. CERQ levels are not direct equivalents of CTEF levels.

Use official Level 1 narrative as broad context. Use an official Level 2 narrative
only when the source status says OFFICIAL_QC_NARRATIVE. Otherwise identify Level 2
text as CTEF synthesis from structured CERQ evidence.

Interpret decoded Level 3 and Level 4 values as general/dominant attributes assigned
to the overlapping CERQ units. Do not convert their overlap shares into actual
surface-cover percentages. Preserve actual joint attribute signatures and do not
combine unrelated modal values.

Use N3 and N4 morphology where supplied. Do not use Level 5+, declivity, drainage,
or N4 ZONE_TER. Do not interpret an UNRESOLVED_CODE.

Preserve official French unit names in the source trace. Use controlled English names
for Levels 1 and 2. Mark any Level 3 or Level 4 English rendering as a working
translation.

Do not infer vegetation, soils, drainage, fertility, permafrost, hydrological behaviour,
or causal ecological effects solely from landform, morphology, deposit, structure, or
geology codes.

Draft only the factsheet sections supported by the bundle. Prefer concise statements
that explain physical setting and within-ecoregion variability. Clearly distinguish:
- characteristics supported across the full ecoregion;
- characteristics supported for the Quebec component only; and
- contrasts among jurisdictions or CTEF ecodistricts.

For every sentence, return its statement ID and supporting evidence IDs. If the evidence
is insufficient, return INSUFFICIENT_EVIDENCE rather than filling the gap.
```
