# Data

Every input this system reads, how the pieces join, and what is wrong with them today.

Large tables are git-ignored and must be copied in from the data package;
`data/labrador/DATA_INVENTORY.md` records what belongs where. Code that needs them fails with a
clear message, and tests that need them skip.

## Inputs

### Ecodistrict attribute lookup

- **What:** one row per ecodistrict polygon, carrying its name, its place in the hierarchy
  (ecozone, ecoregion), its jurisdiction and its area.
- **Grain:** one ecodistrict polygon.
- **Join key:** `LINKID`.
- **Where:** `data/labrador/tables/Ecodistrict_ply83_pnt23.csv`.
- **Role:** the allowlist for ecoregion names and the source of the jurisdiction split. A name
  that does not resolve here is rejected rather than guessed at.

### ClORP ecodistrict metric tables

- **What:** the measured environmental variables, pre-summarised per ecodistrict. Continuous
  variables carry a mean, minimum, maximum and the area the raster covered; categorical
  variables carry per-class areas plus a legend file mapping class values to labels.
- **Grain:** one ecodistrict per row, one file per variable.
- **Join key:** `LINKID`.
- **Where:** `data/labrador/tables/ecodistrict_metrics/`.
- **Citation:** CTEF Update Project. (2026). *CTEF ClORP ecodistrict metrics package*
  (Version 14) [Data set].
- **Underlying sources**, each cited separately in a sheet's reference list when used: ClimateNA
  for climate variables; the Medium Resolution Digital Elevation Model for elevation; terrain
  derivatives computed from that model with WhiteboxTools and SAGA GIS; the 2020 Canada Land
  Cover and the Statistics Canada Land Cover Register for land cover; the Geological Survey of
  Canada surficial geology map; a bedrock geology layer; and the Ground Ice Map of Canada.

### Jurisdictional crosswalks

- **What:** area of overlap between each new ecodistrict and each unit of a previous
  jurisdictional delineation.
- **Grain:** one intersection between a new polygon and a previous one.
- **Join keys:** `LINKID` on our side, the previous unit's identifier on theirs; the shared
  quantity is the intersected area.
- **Where:** `data/labrador/tables/crosswalk/` and `data/quebec/tables/crosswalk/`.
- **Role:** the only basis for saying what a new unit is composed of.

### Qualitative description sources

- **What:** published ecoregion and ecodistrict descriptions, extracted to plain text, one file
  per former unit. Each file is an ecoregion-level overview followed by per-ecodistrict
  sections.
- **Where:** `data/labrador/sources/nature_atlas/`, mapped to former unit names by
  `data/labrador/nature_atlas_map.json`.
- **Citation:** Riley, J. L., Notzl, L., and Greene, R. (2013). *Labrador Nature Atlas: Volume
  two. Ecozones, ecoregions and ecodistricts.* Nature Conservancy of Canada.
- **Role:** voice and qualitative facts only. These describe the **former** delineation, so
  every number in them is stale by construction and must never reach the output.

### Quebec CERQ decode tables

- **What:** lookup tables mapping Quebec's coded abiotic attributes (landform, morphology,
  surface deposit, geology, relief structure) to their French descriptions.
- **Join key:** the attribute code carried on each crosswalk row.
- **Where:** `data/quebec/tables/cr_dom/`, with the user guide at
  `data/quebec/QC_CTEF2026_Crosswalk_AI_Ready_Guide_v1.1.md`.
- **Citation:** Gouvernement du Quebec, MDDELCC, Direction de l'expertise en biodiversite.
  (2018). *Cadre ecologique de reference du Quebec (CERQ)* (Version de diffusion CERQ-VD201804).
- **Role:** supplies abiotic description for the Quebec part of a cross-border unit. Abiotic
  only, and coarser than the narrative sources, which is why sheets say so.

### Species indicator tables

- **What:** indicator values per ecodistrict for five species groups.
- **Grain:** one ecodistrict per row.
- **Join key:** see the pitfall below.
- **Where:** `data/labrador/tables/species/`.
- **Citations:** the forest inventory the values derive from (SCANFI, Guindon et al., 2023) and
  the method (Dufrene, M., and Legendre, P., 1997, *Journal of Vegetation Science*, 8(6),
  965-974).

## Join keys and their pitfalls

**The reporting key is `LINKID`.** Everything measured joins on it. It identifies a polygon,
not a name.

**The species table uses a parallel key.** Its ecodistrict codes carry a different alphabetic
prefix from the ones in the metric tables, while the numeric part is the same. The join is on
the numeric part, with the prefix stripped. This is load-bearing and easy to get wrong: a
prefix-sensitive join silently matches nothing.

**Polygon counts exceed distinct name counts.** An ecodistrict that spans a jurisdictional
boundary appears as two polygons with two `LINKID` values and one name. On the largest
cross-border unit in the pilot there are 39 polygons but 37 distinct names. Both numbers are
correct and neither is a bug:

- Aggregate over **polygons**, because the roll-up is computed per reporting unit. The header
  count on a sheet is the polygon count for this reason.
- Display **distinct names**, once, with both jurisdictions noted. Two rows carrying the same
  name would read as a duplication bug.

**Crosswalk percentages are shares of the unit's area within that crosswalk's jurisdiction,
not of the whole unit.** The Labrador crosswalk's input is the Labrador ecodistricts only, so
for a cross-border unit its denominator excludes the rest. Any sentence quoting one of these
percentages must name that denominator in words. This was a real defect: cross-border units
once reported these shares as fractions "of total area", which was wrong.

## Why two land-cover registers

Two land-cover classifications are carried, and they disagree in a way that is not an error:

- The **Land cover register** is a land-accounting classification. Its class names are
  accounting terms such as "treed non-wetland". It is the authoritative land-cover source for
  the project, by an earlier project decision, and it stays prominent in the deterministic
  panel.
- The **2020 Canada Land Cover** is a satellite classification whose class names are ecological:
  "temperate or sub-polar needleleaf forest", "wetland", "water".

They use different vocabularies and different denominators, so quoting one figure from each in
the same sentence produced text that looked like an arithmetic error, and the two figures could
exceed 100 percent together.

The split adopted here is deliberate and narrow: **the register stays authoritative and stays in
the panel; the satellite classification supplies the prose vocabulary**, because its labels read
as English. Only one of the two is fed to the prompt, so no sentence can mix them. This resolves
a presentation problem without reversing the decision about which dataset is authoritative.

**Open item for the team to confirm:** that this split is the intended reading of the original
decision. If the register must also narrate, its class labels need rewriting into readable
English first.

## Known data issues

Each of these is handled today in a stated way. None is silently ignored.

### Suspect western species-indicator columns

Two of the five species groups (`WesternTemperate`, `WesternMontane`) carry substantial values
across the pilot region. This is ecologically impossible: the species defining those groups
(Douglas-fir, subalpine fir, lodgepole and ponderosa pine, Engelmann spruce, western larch and
hemlock) do not occur there.

- **Impact:** publishing them would put a confident, well-formed, false ecological claim on a
  government sheet.
- **Today:** only the General boreal group is reported. All five are computed into the record.
  The anomaly is recorded as an internal note and never rendered.
- **Confirm upstream:** whether these columns are mis-mapped in the source extraction. The fact
  that the General group is coherent and the Eastern groups are correctly near zero, while only
  the Western ones are impossible, points to a source-column problem rather than a broken join:
  a scrambled join would corrupt every group.

### Bedrock geology class labels collapse to one value

Several distinct bedrock classes all carry the label "Low". A share cannot then be attributed
to a class.

- **Impact:** unusable in both prose and the panel. It is the more suspicious of the two label
  problems, and looks like a **column mapping error** rather than merely missing labels: the
  label appears to have been taken from a soil-pH indicator column rather than from the class
  name column.
- **Today:** the variable is withheld from prose, from the panel and from the reference list,
  with the reason recorded as an internal note. Values stay on the record.
- **Confirm upstream:** which source column should supply the class label.

### Surficial geology labels are raw codes

Class labels arrive as one-character codes such as "T" and "R" rather than class names.

- **Impact:** a panel row reading "T: 45%" teaches a reader nothing and reads as a broken sheet.
- **Today:** withheld exactly as bedrock geology is.
- **Confirm upstream:** the code-to-name decode table for this layer.

### Ground-ice coverage gaps

Ground ice is mapped over only part of some units.

- **Impact:** absence of mapping could be misread as measured absence of ground ice.
- **Today:** the share is computed over the mapped area only, and every sheet carries an
  internal note stating that ground ice is shown where mapped and that absence is not evidence
  of zero.

### Ecodistricts with no metric coverage

A few ecodistricts have no raster data for some variables, and at least one has a zero data
area.

- **Today:** they self-exclude from the weighted mean rather than contributing a zero, and the
  count of excluded districts is recorded per variable.
- **Confirm upstream:** whether these are genuine no-data zones or extraction failures.

### Quebec overlay pieces lacking attributes

A small number of Quebec crosswalk rows carry no CERQ attribute codes, and one attribute code
in the pilot set has no entry in its decode table.

- **Today:** blank pieces are excluded and recorded as a coverage gap rather than as absence.
  The unresolved code is left undecoded and named in an internal note, never guessed.

### Draft quantitative inputs

The metric tables are drafts pending final delivery.

- **Impact:** every number in the current output set is provisional.
- **Today:** each record carries a status field saying so.

## A note on third-party authorship

Project-authored files carry no personal names. Supplied third-party documents keep their
original authorship by design: the extracted description text, the metrics package README and
the Quebec user guide all name their authors, and editing that out would destroy the provenance
of the data. If a name search returns hits in those files, that is intended, not an oversight.
