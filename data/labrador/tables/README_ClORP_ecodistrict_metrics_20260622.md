# CTEF ClORP Ecodistrict Metrics Package README

Prepared for: CTEF Update Project team  
Prepared by: Nadele Flynn  
Date: June 22, 2026  
Processing script: `ClORP_ecodistrict_metrics_v14_WIDE_CATEGORICAL.py`

## 1. Purpose

This package contains summarized ClORP metrics for draft CTEF ecodistrict polygons. The outputs are intended to support CTEF review, comparison, modelling, evidence summaries, and roll-ups to broader ecolevels or jurisdictional summaries.

ClORP refers to the main environmental evidence groups being compiled for the CTEF update:

- **Cl** = Climate
- **O** = Organisms / land cover
- **R** = Relief / terrain
- **P** = Parent material / surficial, bedrock, and permafrost-related inputs

The metrics are summarized at the ecodistrict reporting unit using the `LINKID` field. To summarize results by jurisdiction, ecozone, ecoregion, ecoprovince, ecodivision, ecodomain, or any other hierarchy level, users should join these tables to a `LINKID` crosswalk or ecodistrict attribute table containing the hierarchy and jurisdiction fields.

## 2. Processing summary

I used the ArcGIS Pro / ArcPy script `ClORP_ecodistrict_metrics_v14_WIDE_CATEGORICAL.py` to process 30 ClORP input datasets listed in `01_ClORP_Dataset_clean_comma.csv` where `Use = Yes`.

The base polygon feature class used for the summary was:

`Z:\\CTEF\\00 proj\\CTEF Hierarchy mapped\\EditingCTEFupdate.gdb\\Ecodistrict_ply83_pnt23`

The reporting key is:

`LINKID`

The script checked each input from the inventory table, projected inputs to the polygon projection when needed, and then summarized raster or vector inputs according to whether they were continuous or categorical.

### Continuous raster inputs

Continuous raster variables were summarized using zonal statistics. The output fields include:

- `mean`
- `median`
- `p10_threshold`
- `p90_threshold`
- `min`
- `max`
- `cell_count`
- `zone_area_m2`
- `raster_cell_area_m2`
- `area_from_cells_m2`
- `data_coverage_prop`
- `method`

The `p10_threshold` and `p90_threshold` fields are percentile thresholds. They are not lower- or upper-tail means. The fields `lower10_tail_mean` and `upper10_tail_mean` are present for schema consistency but are intentionally blank for most raster zonal outputs. They are only populated where a missing-zone representative-point backstop was used.

### Categorical raster inputs

Categorical raster variables were summarized using tabulated area. The outputs are in wide format, with one area field and one proportion field for each class.

Example pattern:

- `class_<class_name>_area_m2`
- `class_<class_name>_prop`

Each categorical raster output has a companion `*_class_columns.csv` file that maps the sanitized wide-column names back to the original class values and class labels.

### Categorical vector inputs

Categorical vector variables were intersected with the ecodistrict polygons. Area was calculated for each intersected class within each `LINKID`, and results were written in the same wide format as the categorical raster outputs.

### Missing-zone backstop for rasters

For raster datasets, very small polygons can disappear from zonal tools if they do not contain a raster cell centre. The script includes a representative-point backstop for zones missing from the main zonal output. These records are identified in the `method` field as:

`BACKSTOP_REPRESENTATIVE_POINT`

This is useful for retaining a value where possible, but it should not be treated as equivalent to a full polygonal zonal statistic.

## 3. What was produced

The package contains:

- 30 ecodistrict metric tables, one per input variable.
- 6 categorical class-column legend tables.
- The input inventory table used to drive the run.
- The processing script used to generate the tables.
- QA files and logs from the processing run, if included in the posted package.
- A recommended `LINKID` crosswalk table should also be posted with the package so the team can summarize results by jurisdiction and ecolevel.

All metric tables use `LINKID` as the join field.

## 4. Recommended files to provide to the team

### A. Documentation and reproducibility files

| File | Description |
|---|---|
| `README_ClORP_ecodistrict_metrics_20260622.md` | This README file. Describes the workflow, outputs, file naming, fields, limitations, and recommended use. |
| `01_ClORP_Dataset_clean_comma.csv` | Input inventory used by the script. Identifies each ClORP input, source path, input field, lookup table, data type, and metadata reference. |
| `ClORP_ecodistrict_metrics_v14_WIDE_CATEGORICAL.py` | ArcPy processing script used to generate the metric outputs. |
| `clorp_ecodistrict_metrics_v14_<runstamp>.log` | Processing log. Include the latest run log if available. |
| `LINKID_to_ecolevel_crosswalk.csv` | Recommended additional export. This should contain `LINKID`, jurisdiction, and all available ecolevel fields needed for roll-ups. This file was not included in the uploaded set but should be added before posting for team use. |

### B. Metric output tables

Each file has one row per `LINKID`. There are 2,006 rows per metric table in the uploaded outputs.

| File | ClORP group | Type | Description |
|---|---|---|---|
| `MAT_ecodistrict_metrics.csv` | Climate | Continuous raster | Mean Annual Temperature (°C). |
| `MWMT_ecodistrict_metrics.csv` | Climate | Continuous raster | Mean Warmest Month Temperature (°C). |
| `MCMT_ecodistrict_metrics.csv` | Climate | Continuous raster | Mean Coldest Month Temperature (°C). |
| `MAP_ecodistrict_metrics.csv` | Climate | Continuous raster | Mean Annual Precipitation (mm). |
| `MSP_ecodistrict_metrics.csv` | Climate | Continuous raster | Mean Summer, May–September, Precipitation (mm). |
| `DD_0_ecodistrict_metrics.csv` | Climate | Continuous raster | Degree-days below 0°C, or chilling degree-days. |
| `DD5_ecodistrict_metrics.csv` | Climate | Continuous raster | Degree-days above 5°C, or growing degree-days. |
| `CMI_ecodistrict_metrics.csv` | Climate | Continuous raster | Hogg’s Climate Moisture Index (mm). |
| `CMD_ecodistrict_metrics.csv` | Climate | Continuous raster | Hargreaves Climatic Moisture Deficit (mm). |
| `RH_ecodistrict_metrics.csv` | Climate | Continuous raster | Mean Annual Relative Humidity (%). |
| `TD_ecodistrict_metrics.csv` | Climate | Continuous raster | Temperature difference between MWMT and MCMT (°C), used as a continentality measure. |
| `Tave_wt_ecodistrict_metrics.csv` | Climate | Continuous raster | Mean winter temperature (°C). |
| `Tave_sp_ecodistrict_metrics.csv` | Climate | Continuous raster | Mean spring temperature (°C). |
| `Tave_sm_ecodistrict_metrics.csv` | Climate | Continuous raster | Mean summer temperature (°C). |
| `Tave_at_ecodistrict_metrics.csv` | Climate | Continuous raster | Mean autumn temperature (°C). |
| `PPT_wt_ecodistrict_metrics.csv` | Climate | Continuous raster | Winter precipitation (mm). |
| `PPT_sp_ecodistrict_metrics.csv` | Climate | Continuous raster | Spring precipitation (mm). |
| `PPT_sm_ecodistrict_metrics.csv` | Climate | Continuous raster | Summer precipitation (mm). |
| `PPT_at_ecodistrict_metrics.csv` | Climate | Continuous raster | Autumn precipitation (mm). |
| `LandReg_ecodistrict_metrics.csv` | Organisms / land cover | Categorical raster | Land Cover Register classes summarized as area and proportion by ecodistrict. |
| `Landcov_ecodistrict_metrics.csv` | Organisms / land cover | Categorical raster | 2020 Canada Land Cover classes summarized as area and proportion by ecodistrict. |
| `GeoMor90_ecodistrict_metrics.csv` | Relief | Categorical raster | Geomorphon terrain-form classes summarized as area and proportion by ecodistrict. |
| `Slope90_ecodistrict_metrics.csv` | Relief | Continuous raster | Slope gradient summarized by ecodistrict. |
| `TRI90_ecodistrict_metrics.csv` | Relief | Continuous raster | Terrain Ruggedness Index summarized by ecodistrict. |
| `VD300_ecodistrict_metrics.csv` | Relief | Continuous raster | Valley depth summarized by ecodistrict. |
| `DevBroad_ecodistrict_metrics.csv` | Relief | Continuous raster | Broad-scale deviation from mean elevation summarized by ecodistrict. |
| `Elev_ecodistrict_metrics.csv` | Relief | Continuous raster | Medium Resolution Elevation summarized by ecodistrict. |
| `Gice_ecodistrict_metrics.csv` | Parent material / permafrost | Categorical raster | Ground ice abundance classes summarized as area and proportion by ecodistrict. |
| `Surf_ecodistrict_metrics.csv` | Parent material | Categorical vector | Surficial geology classes summarized as area and proportion by ecodistrict. |
| `BedGeo_ecodistrict_metrics.csv` | Parent material | Categorical vector | Bedrock geology classes summarized as area and proportion by ecodistrict. |

### C. Categorical class-column legend files

Use these files to interpret the wide categorical columns. They map the class values and labels to the generated area and proportion fields.

| File | Description |
|---|---|
| `LandReg_class_columns.csv` | Column legend for `LandReg_ecodistrict_metrics.csv`. |
| `Landcov_class_columns.csv` | Column legend for `Landcov_ecodistrict_metrics.csv`. |
| `GeoMor90_class_columns.csv` | Column legend for `GeoMor90_ecodistrict_metrics.csv`. |
| `Gice_class_columns.csv` | Column legend for `Gice_ecodistrict_metrics.csv`. |
| `Surf_class_columns.csv` | Column legend for `Surf_ecodistrict_metrics.csv`. |
| `BedGeo_class_columns.csv` | Column legend for `BedGeo_ecodistrict_metrics.csv`. |

### D. QA files

If posting the full processing package, include the QA outputs in a separate `qa` folder.

Expected pattern:

- `MAT_qa.csv`
- `MWMT_qa.csv`
- `MCMT_qa.csv`
- etc.

The QA files are useful for checking raster cell coverage, missing raster cells, very small zones, and incomplete vector/raster coverage.

## 5. Field definitions

### Common fields

| Field | Meaning |
|---|---|
| `LINKID` | Ecodistrict reporting key. Use this to join to the ecodistrict attribute table or hierarchy crosswalk. |
| `zone_area_m2` | Area of the ecodistrict polygon in square metres. |
| `data_area_m2` | For categorical outputs, the total area with data across all classes. |
| `data_coverage_prop` | Data area divided by zone area. For raster outputs this is based on assigned raster cell area and may exceed 1 for very small polygons. |
| `method` | Processing method used for the record, for example `ZONAL_STATISTICS` or `BACKSTOP_REPRESENTATIVE_POINT`. |

### Continuous metric fields

| Field | Meaning |
|---|---|
| `mean` | Mean value of raster cells or area-weighted vector values in the ecodistrict. |
| `median` | Median value from the zonal output. |
| `p10_threshold` | 10th percentile threshold. This is not a lower-tail mean. |
| `p90_threshold` | 90th percentile threshold. This is not an upper-tail mean. |
| `lower10_tail_mean` | Intentionally blank for most raster outputs. Populated only for representative-point backstop records or continuous vector summaries where applicable. |
| `upper10_tail_mean` | Intentionally blank for most raster outputs. Populated only for representative-point backstop records or continuous vector summaries where applicable. |
| `min` | Minimum value. |
| `max` | Maximum value. |
| `cell_count` | Number of raster cells contributing to the zonal statistic. |
| `raster_cell_area_m2` | Area of one raster cell in square metres. |
| `area_from_cells_m2` | Raster cell area multiplied by cell count, or equivalent area reported by the zonal tool. |

### Categorical metric fields

| Field pattern | Meaning |
|---|---|
| `class_<name>_area_m2` | Area of that class within the ecodistrict. |
| `class_<name>_prop` | Area of that class divided by `zone_area_m2`. |

Use the companion `*_class_columns.csv` files for class labels and exact class-value interpretation.

## 6. Recommended aggregation rules

The tables are designed so the team can summarize the ecodistrict metrics to broader CTEF ecolevels, jurisdictions, or custom regions. The safest approach is to join each metric table to a `LINKID` crosswalk table and then summarize by the desired grouping field.

### Continuous variables

For continuous mean values, use an area-weighted mean. For raster outputs, use `area_from_cells_m2` where available as the weight. If a broader zone has full data coverage, `zone_area_m2` and `area_from_cells_m2` should give very similar results, but `area_from_cells_m2` is usually the better automated weighting field for raster-derived means.

Recommended formula:

`sum(mean * area_from_cells_m2) / sum(area_from_cells_m2)`

For vector-derived continuous data, use the intersected data area if present.

Minimum and maximum can be summarized as:

- higher-level minimum = minimum of ecodistrict `min`
- higher-level maximum = maximum of ecodistrict `max`

Medians and percentile thresholds should not be averaged. If exact higher-level medians or p10/p90 thresholds are needed, rerun the source raster/vector data using the higher-level polygons.

### Categorical variables

For categorical variables, do not average the proportion columns.

Instead:

1. Sum each `*_area_m2` class field across the desired grouping.
2. Calculate proportions after summing.

Two denominator choices are possible:

- Proportion of total ecolevel area: `sum(class_area_m2) / sum(zone_area_m2)`
- Proportion of mapped/data-covered area: `sum(class_area_m2) / sum(data_area_m2)`

Use the first for total-landscape summaries and the second when the source layer has incomplete coverage and the question is about composition within mapped areas only.

## 7. Known cautions from the current outputs

These outputs appear to be complete and usable for team review, but a few cautions should be carried with the posted data.

1. **Small zones and slivers are present.** Some `LINKID` polygons are very small relative to raster cell size. These can produce odd cell counts and raster coverage values.

2. **Raster coverage proportions can exceed 1.** This occurs when raster cell area is compared to polygon area, especially for small polygons. Treat `data_coverage_prop` as a processing/QA indicator, not as a strict ecological proportion, for small raster zones.

3. **Representative-point backstop records are not full zonal summaries.** They are used only where a zone was missing from raster zonal output. These records should be retained but reviewed carefully where they influence summaries.

4. **Some climate rasters have three no-value zones.** In the uploaded outputs these were `ED1013`, `ED1179`, and `ED1653`.

5. **Some 90 m terrain/development rasters have one no-value zone.** In the uploaded outputs this was `ED0952` for Slope90, TRI90, VD300, and DevBroad.

6. **Ground ice has limited data coverage in many ecodistricts.** The `Gice` table should be interpreted as ground ice abundance where mapped/data-covered, not as complete national coverage.

7. **Surficial geology has some coverage gaps.** In the uploaded outputs, `Surf` had zero intersected data area for `ED1013`, `ED1179`, and `ED1184`.

8. **Categorical field names are sanitized.** Use the `*_class_columns.csv` files to interpret class names and values. Do not rely only on the abbreviated wide-column names.

## 8. Suggested folder structure for posting

```text
ClORP_ecodistrict_metrics_20260622/
  README_ClORP_ecodistrict_metrics_20260622.md
  01_ClORP_Dataset_clean_comma.csv
  ClORP_ecodistrict_metrics_v14_WIDE_CATEGORICAL.py
  LINKID_to_ecolevel_crosswalk.csv
  outputs/
    *_ecodistrict_metrics.csv
    *_class_columns.csv
  qa/
    *_qa.csv
  logs/
    clorp_ecodistrict_metrics_v14_<runstamp>.log
```

## 9. Recommended use

These data are appropriate for:

- Draft CTEF ecodistrict evidence summaries.
- Jurisdictional and ecolevel roll-ups.
- Comparing climate, land cover, terrain, and parent-material patterns across the draft hierarchy.
- Screening for unusual ecodistricts or candidate boundary issues.
- Generating tables, graphics, and modelling inputs for internal review.

These data should not be treated as final published ecological interpretations without additional review of the source layers, QA files, small sliver polygons, and hierarchy/crosswalk fields.
