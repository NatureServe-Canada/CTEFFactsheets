# =============================================================================
# ClORP Ecodistrict Metric Builder – CTEF Update Project
# v14 WIDE CATEGORICAL: v13 fixed base plus wide categorical outputs,
#           class-column legends, and retained continuous-raster QA behaviour.
# =============================================================================

import csv
import datetime as _dt
import importlib.metadata
import logging
import math
import os
import re
import sys
import traceback
import uuid

import arcpy

# =============================================================================
# USER CONFIGURATION
# =============================================================================

POLYGON_FC = r"Z:\CTEF\00 proj\CTEF Hierarchy mapped\EditingCTEFupdate.gdb\Ecodistrict_ply83_pnt23"
WORK_DIR = r"E:\EcodistrictData"
INVENTORY_CSV = r"E:\EcodistrictData\01_ClORP_Dataset_clean_comma.csv"

ZONE_FIELD = "LINKID"

# Main outputs
OUT_DIR = os.path.join(WORK_DIR, "outputs")
QA_DIR = os.path.join(WORK_DIR, "qa")
SCRATCH_GDB = os.path.join(WORK_DIR, "scratch.gdb")

# IMPORTANT: this should remain 0 unless you have confirmed the ArcGIS Python
# environment is healthy. The default Spatial Analyst behaviour can use many
# worker processes; each worker was triggering numpy.core._exceptions errors.
PARALLEL_PROCESSING_FACTOR = "0"

# Backstop for zones that disappear from raster zonal tools because they do not
# overlap a raster cell centre. This is a representative-point sample, not a true
# polygonal zonal statistic.
ENABLE_MISSING_ZONE_POINT_BACKSTOP = True

# Very small zones can be flagged for review even if they get a zonal result.
# No automatic replacement is made unless the zone is missing from the main table.
SMALL_ZONE_CELL_COUNT_WARNING = 4

# Exact lower/upper 10% tail means require full per-zone cell extraction or a much
# heavier threshold-raster workflow. This script does NOT fake those values. It
# reports P10 and P90 thresholds and leaves exact tail means blank unless a zone
# is filled by the one-point missing-zone backstop.
WRITE_TAIL_MEAN_FIELDS_AS_BLANK = True

# =============================================================================
# SETUP
# =============================================================================

os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(QA_DIR, exist_ok=True)

RUN_STAMP = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
LOG_FILE = os.path.join(WORK_DIR, f"clorp_ecodistrict_metrics_v14_{RUN_STAMP}.log")

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)


def log(msg, level="info"):
    print(msg)
    getattr(logging, level.lower(), logging.info)(msg)


def fail(msg):
    log(msg, "error")
    raise RuntimeError(msg)


# =============================================================================
# SMALL GENERAL HELPERS
# =============================================================================


def safe_name(text, max_len=55):
    """Return a safe geodatabase object name."""
    txt = str(text or "x")
    txt = re.sub(r"[^A-Za-z0-9_]+", "_", txt)
    txt = re.sub(r"_+", "_", txt).strip("_")
    if not txt:
        txt = "x"
    if txt[0].isdigit():
        txt = "x_" + txt
    return txt[:max_len]


def scratch_path(prefix):
    return os.path.join(SCRATCH_GDB, f"{safe_name(prefix, 40)}_{uuid.uuid4().hex[:8]}")


def delete_if_exists(path):
    try:
        if path and arcpy.Exists(path):
            arcpy.management.Delete(path)
    except Exception:
        pass


def result_path(result):
    """ArcPy tools return Result objects; this gives the actual output path."""
    try:
        return result.getOutput(0)
    except Exception:
        try:
            return result[0]
        except Exception:
            return str(result)


def get_field_name(dataset, requested, required=True):
    """Case-insensitive field resolver."""
    requested_norm = (requested or "").strip().lower()
    for f in arcpy.ListFields(dataset):
        if f.name.lower() == requested_norm:
            return f.name
    if required:
        fields = ", ".join([f.name for f in arcpy.ListFields(dataset)])
        fail(f"Required field '{requested}' was not found in {dataset}. Available fields: {fields}")
    return None


def first_existing_key(row, keys, default=""):
    for k in keys:
        if k in row and str(row.get(k, "")).strip() != "":
            return row.get(k, default)
    return default


def norm_text(x):
    return str(x or "").strip().lower()


def is_raster_path(path):
    if not path:
        return False
    ext = os.path.splitext(path)[1].lower()
    raster_exts = {".tif", ".tiff", ".img", ".jp2", ".bil", ".flt", ".asc", ".crf", ".vrt"}
    if ext in raster_exts:
        return True
    try:
        d = arcpy.Describe(path)
        return hasattr(d, "dataType") and "raster" in norm_text(d.dataType)
    except Exception:
        return False


def is_vector_path(path):
    if not path:
        return False
    ext = os.path.splitext(path)[1].lower()
    if ext in {".shp"}:
        return True
    try:
        d = arcpy.Describe(path)
        return norm_text(getattr(d, "dataType", "")) in {
            "featureclass", "shapefile", "feature layer", "featureclass"
        } or hasattr(d, "shapeType")
    except Exception:
        return False


def dataset_path_from_inventory(row):
    folder = str(first_existing_key(row, ["Folder", "folder"], "")).strip()
    filename = str(first_existing_key(row, ["Filename", "FileName", "filename"], "")).strip()
    if not filename:
        return folder
    if os.path.isabs(filename):
        return filename
    return os.path.join(folder, filename)


def classify_inventory_row(row):
    """Return (feature_kind, metric_type). feature_kind: raster/vector. metric_type: continuous/categorical."""
    feature_kind = norm_text(first_existing_key(row, ["FeatureClass", "Feature_Class", "DataClass"], ""))
    metric_type = norm_text(first_existing_key(row, ["Type", "MetricType", "DataType"], ""))

    # Some earlier CSV versions used Type for Raster/Shape file instead of Continuous/Categorical.
    if metric_type in {"raster", "shape file", "shapefile", "geodatabase", "gdb", "feature class", "vector"}:
        if not feature_kind:
            feature_kind = metric_type
        metric_type = norm_text(first_existing_key(row, ["MetricType", "Data_Type", "ValueType"], ""))

    path = dataset_path_from_inventory(row)
    if not feature_kind:
        if is_raster_path(path):
            feature_kind = "raster"
        elif is_vector_path(path):
            feature_kind = "vector"

    if feature_kind in {"shape file", "shapefile", "geodatabase", "gdb", "feature class"}:
        feature_kind = "vector"

    if feature_kind not in {"raster", "vector"}:
        fail(f"Could not determine FeatureClass as raster/vector for inventory row: {row}")

    if metric_type not in {"continuous", "categorical"}:
        # Raster continuous/categorical can sometimes be inferred poorly. Stop rather than guess.
        fail(f"Could not determine Type as continuous/categorical for inventory row: {row}")

    return feature_kind, metric_type


def get_input_value_field(row):
    return str(first_existing_key(row, ["InField", "Field", "InputField", "ValueField"], "Value")).strip() or "Value"


def get_title(row):
    return safe_name(first_existing_key(row, ["Title_Short", "TitleShort", "Title", "Filename"], "variable"), 45)


# =============================================================================
# ENVIRONMENT AND PREFLIGHT
# =============================================================================


def preflight():
    log("Starting ClORP ecodistrict metric builder v14 WIDE CATEGORICAL")
    log(f"Python executable: {sys.executable}")
    log(f"Log file: {LOG_FILE}")

    # Useful diagnosis without importing numpy directly.
    try:
        numpy_version = importlib.metadata.version("numpy")
        log(f"Detected NumPy package version: {numpy_version}")
        try:
            major = int(str(numpy_version).split(".")[0])
            if major >= 2:
                log(
                    "WARNING: NumPy 2.x is installed. ArcGIS Pro geoprocessing tools may fail "
                    "if this environment expects NumPy 1.x. Use an ArcGIS Pro cloned/managed "
                    "environment if Spatial Analyst reports numpy.core._exceptions.",
                    "warning",
                )
        except Exception:
            pass
    except Exception:
        log("Could not determine NumPy package version. Continuing.", "warning")

    if not arcpy.Exists(POLYGON_FC):
        fail(f"POLYGON_FC does not exist: {POLYGON_FC}")
    if not os.path.exists(INVENTORY_CSV):
        fail(f"INVENTORY_CSV does not exist: {INVENTORY_CSV}")

    if not arcpy.Exists(SCRATCH_GDB):
        log(f"Creating scratch geodatabase: {SCRATCH_GDB}")
        arcpy.management.CreateFileGDB(WORK_DIR, os.path.basename(SCRATCH_GDB))

    arcpy.env.overwriteOutput = True
    arcpy.env.workspace = SCRATCH_GDB
    arcpy.env.scratchWorkspace = SCRATCH_GDB
    arcpy.env.parallelProcessingFactor = PARALLEL_PROCESSING_FACTOR

    try:
        arcpy.CheckOutExtension("Spatial")
    except Exception as exc:
        fail(f"Could not check out Spatial Analyst extension: {exc}")

    get_field_name(POLYGON_FC, ZONE_FIELD, required=True)


# =============================================================================
# PROJECTION / AREA HELPERS
# =============================================================================


def same_spatial_reference(a_sr, b_sr):
    if not a_sr or not b_sr:
        return False
    try:
        return a_sr.factoryCode == b_sr.factoryCode and a_sr.factoryCode not in (None, 0)
    except Exception:
        return a_sr.name == b_sr.name


def ensure_projected_raster(in_raster, target_sr, metric_type, title):
    desc = arcpy.Describe(in_raster)
    sr = getattr(desc, "spatialReference", None)
    if not sr or sr.name in (None, "Unknown"):
        fail(f"Raster has unknown spatial reference and cannot be safely projected: {in_raster}")
    if same_spatial_reference(sr, target_sr):
        return in_raster

    out_raster = scratch_path(f"ras_prj_{title}")
    resampling = "BILINEAR" if metric_type == "continuous" else "NEAREST"
    log(f"Projecting raster to polygon projection using {resampling}: {in_raster}")
    res = arcpy.management.ProjectRaster(
        in_raster,
        out_raster,
        target_sr,
        resampling_type=resampling,
    )
    return result_path(res)


def ensure_projected_vector(in_fc, target_sr, title):
    desc = arcpy.Describe(in_fc)
    sr = getattr(desc, "spatialReference", None)
    if not sr or sr.name in (None, "Unknown"):
        fail(f"Vector has unknown spatial reference and cannot be safely projected: {in_fc}")
    if same_spatial_reference(sr, target_sr):
        return in_fc

    out_fc = scratch_path(f"vec_prj_{title}")
    log(f"Projecting vector to polygon projection: {in_fc}")
    res = arcpy.management.Project(in_fc, out_fc, target_sr)
    return result_path(res)


def raster_resolution(in_raster):
    d = arcpy.Describe(in_raster)
    cx = float(d.meanCellWidth)
    cy = float(d.meanCellHeight)
    return cx, cy, abs(cx * cy)


def zone_area_dict(zone_fc, zone_field):
    zfield = get_field_name(zone_fc, zone_field)
    out = {}
    with arcpy.da.SearchCursor(zone_fc, [zfield, "SHAPE@AREA"]) as cur:
        for zid, area in cur:
            out[str(zid)] = float(area or 0.0)
    return out


def all_zone_ids(zone_fc, zone_field):
    zfield = get_field_name(zone_fc, zone_field)
    ids = []
    with arcpy.da.SearchCursor(zone_fc, [zfield]) as cur:
        for (zid,) in cur:
            ids.append(str(zid))
    return ids


# =============================================================================
# LOOKUP TABLE HELPERS
# =============================================================================


def load_lookup(lookup_path):
    """Return dictionaries for value->label if a lookup CSV is provided."""
    if not lookup_path:
        return {}, []
    lookup_path = str(lookup_path).strip()
    if not lookup_path or lookup_path.lower() in {"value", "tbd", "none", "na", "n/a"}:
        return {}, []
    if not os.path.exists(lookup_path):
        log(f"Lookup table not found; class values will be reported as raw values: {lookup_path}", "warning")
        return {}, []

    mapping = {}
    header = []
    try:
        with open(lookup_path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = reader.fieldnames or []
            if not header:
                return {}, []

            value_candidates = ["Value", "VALUE", "RasterValue", "Code", "CODE", "Class", "CLASS", "ID", "gridcode"]
            label_candidates = [
                "OutField", "Label", "LABEL", "ClassName", "Class_Name", "NAME_EN", "Name", "Description", "DESC"
            ]

            vfield = next((c for c in value_candidates if c in header), header[0])
            lfield = next((c for c in label_candidates if c in header), header[min(1, len(header)-1)])

            for row in reader:
                val = str(row.get(vfield, "")).strip()
                lab = str(row.get(lfield, "")).strip()
                if val:
                    label = lab or val
                    mapping[val] = label
                    # Also keep a normalized numeric key so lookup values such as 1.0
                    # still match raster class columns parsed as 1.
                    try:
                        fval = float(val)
                        norm_val = str(int(fval)) if fval.is_integer() else str(val)
                        mapping.setdefault(norm_val, label)
                    except Exception:
                        pass
    except Exception as exc:
        log(f"Could not read lookup table {lookup_path}: {exc}", "warning")
        return {}, []

    return mapping, header


def lookup_label(mapping, value):
    key = str(value).strip()
    if key in mapping:
        return mapping[key]
    # try integer-normalized lookup, useful for raster VALUE fields like 1.0 vs 1
    try:
        ikey = str(int(float(key)))
        if ikey in mapping:
            return mapping[ikey]
    except Exception:
        pass
    return key


# =============================================================================
# TABLE READING HELPERS
# =============================================================================


def table_field_lookup(table):
    return {f.name.upper(): f.name for f in arcpy.ListFields(table)}


def optional_table_field(table, name):
    lu = table_field_lookup(table)
    return lu.get(name.upper())


def numeric_value_field(table, exclude_names):
    exclude = {x.upper() for x in exclude_names}
    numeric_types = {"SmallInteger", "Integer", "Single", "Double"}
    candidates = [f.name for f in arcpy.ListFields(table) if f.type in numeric_types and f.name.upper() not in exclude]
    if not candidates:
        fields = ", ".join([f.name for f in arcpy.ListFields(table)])
        fail(f"Could not find numeric value field in {table}. Fields: {fields}")
    return candidates[-1]


def read_simple_zonal_table(table, zone_field, value_fields):
    zfield = get_field_name(table, zone_field)
    actual_fields = [zfield]
    actual_names = []
    for vf in value_fields:
        actual = optional_table_field(table, vf)
        if actual:
            actual_fields.append(actual)
            actual_names.append(vf.lower())
    out = {}
    with arcpy.da.SearchCursor(table, actual_fields) as cur:
        for row in cur:
            zid = str(row[0])
            out[zid] = {}
            for i, name in enumerate(actual_names, start=1):
                out[zid][name] = row[i]
    return out


def read_one_stat_table(table, zone_field, out_name):
    zfield = get_field_name(table, zone_field)
    val_field = numeric_value_field(table, exclude_names=[zfield, "OBJECTID", "OID", "FID", "COUNT", "AREA"])
    out = {}
    with arcpy.da.SearchCursor(table, [zfield, val_field]) as cur:
        for zid, val in cur:
            out[str(zid)] = {out_name: val}
    return out


# =============================================================================
# SPATIAL ANALYST TOOL CALLS
# =============================================================================


def explain_sa_failure(tool_name):
    gp_msg = arcpy.GetMessages(2)
    return (
        f"{tool_name} failed. ArcPy messages:\n{gp_msg}\n\n"
        "This run is already forcing arcpy.env.parallelProcessingFactor = '0'. "
        "If you still see 'ModuleNotFoundError: No module named numpy.core._exceptions', "
        "the active ArcGIS Python environment is not compatible with the ArcGIS Pro Spatial Analyst tools. "
        "Run this script from a clean ArcGIS Pro cloned environment or repair/recreate the ctef-arcpy environment."
    )


def run_zonal_statistics_table(zone_fc, zone_field, value_raster, out_table, stat_type, percentile_values=None):
    delete_if_exists(out_table)
    try:
        # Use the geoprocessor tool directly. This avoids importing arcpy.sa into Python.
        if percentile_values is None:
            arcpy.gp.ZonalStatisticsAsTable_sa(
                zone_fc, zone_field, value_raster, out_table, "DATA", stat_type
            )
        else:
            arcpy.gp.ZonalStatisticsAsTable_sa(
                zone_fc, zone_field, value_raster, out_table, "DATA", "PERCENTILE",
                "CURRENT_SLICE", str(percentile_values), "AUTO_DETECT", "ARITHMETIC", "360"
            )
    except arcpy.ExecuteError:
        fail(explain_sa_failure(f"ZonalStatisticsAsTable ({stat_type})"))
    return out_table


def run_tabulate_area(zone_fc, zone_field, class_data, class_field, out_table, processing_cell_size=None):
    delete_if_exists(out_table)
    try:
        if processing_cell_size is None:
            arcpy.gp.TabulateArea_sa(zone_fc, zone_field, class_data, class_field, out_table)
        else:
            arcpy.gp.TabulateArea_sa(zone_fc, zone_field, class_data, class_field, out_table, processing_cell_size)
    except arcpy.ExecuteError:
        fail(explain_sa_failure("TabulateArea"))
    return out_table


# =============================================================================
# RASTER CONTINUOUS
# =============================================================================


def point_backstop_for_missing_zones(zone_fc, zone_field, raster, missing_ids):
    """Representative point sample for missing zones. No Spatial Analyst or NumPy."""
    if not missing_ids:
        return {}

    zfield = get_field_name(zone_fc, zone_field)
    missing_set = {str(x) for x in missing_ids}
    out = {}

    log(f"Applying representative-point backstop to {len(missing_set)} missing zones.", "warning")

    with arcpy.da.SearchCursor(zone_fc, [zfield, "SHAPE@XY"]) as cur:
        for zid, xy in cur:
            sid = str(zid)
            if sid not in missing_set:
                continue
            if not xy:
                continue
            x, y = xy
            try:
                res = arcpy.management.GetCellValue(raster, f"{x} {y}")
                raw = str(res.getOutput(0)).strip()
                if raw.upper() in {"", "NODATA", "NO DATA", "NONE"}:
                    val = None
                else:
                    val = float(raw.split()[0])
            except Exception:
                val = None

            if val is not None:
                out[sid] = {
                    "mean": val,
                    "median": val,
                    "min": val,
                    "max": val,
                    "count": 1,
                    "p10": val,
                    "p90": val,
                    "lower10_tail_mean": val,
                    "upper10_tail_mean": val,
                    "method": "BACKSTOP_REPRESENTATIVE_POINT",
                }
            else:
                out[sid] = {
                    "mean": None,
                    "median": None,
                    "min": None,
                    "max": None,
                    "count": 0,
                    "p10": None,
                    "p90": None,
                    "lower10_tail_mean": None,
                    "upper10_tail_mean": None,
                    "method": "MISSING_NO_RASTER_VALUE_AT_REPRESENTATIVE_POINT",
                }
    return out


def process_continuous_raster(zone_fc, zone_field, raster, title, out_csv, qa_csv):
    cell_x, cell_y, cell_area = raster_resolution(raster)
    zareas = zone_area_dict(zone_fc, zone_field)
    zones_all = set(zareas.keys())

    arcpy.env.snapRaster = raster
    arcpy.env.cellSize = raster
    arcpy.env.extent = raster
    arcpy.env.outputCoordinateSystem = arcpy.Describe(zone_fc).spatialReference

    log(f"Raster resolution for {title}: {cell_x} x {cell_y}; cell_area={cell_area}")

    # Main table: mean/min/max/count/area
    t_main = scratch_path(f"zs_{title}_main")
    run_zonal_statistics_table(zone_fc, zone_field, raster, t_main, "MIN_MAX_MEAN")
    main = read_simple_zonal_table(t_main, zone_field, ["MEAN", "MIN", "MAX", "COUNT", "AREA"])

    # Median
    t_median = scratch_path(f"zs_{title}_median")
    run_zonal_statistics_table(zone_fc, zone_field, raster, t_median, "MEDIAN")
    median = read_one_stat_table(t_median, zone_field, "median")

    # P10 / P90 thresholds. These are not tail means.
    t_p10 = scratch_path(f"zs_{title}_p10")
    run_zonal_statistics_table(zone_fc, zone_field, raster, t_p10, "PERCENTILE", percentile_values=10)
    p10 = read_one_stat_table(t_p10, zone_field, "p10")

    t_p90 = scratch_path(f"zs_{title}_p90")
    run_zonal_statistics_table(zone_fc, zone_field, raster, t_p90, "PERCENTILE", percentile_values=90)
    p90 = read_one_stat_table(t_p90, zone_field, "p90")

    results = {}
    for zid, vals in main.items():
        results[zid] = {
            "mean": vals.get("mean"),
            "min": vals.get("min"),
            "max": vals.get("max"),
            "count": vals.get("count"),
            "area_from_cells_m2": vals.get("area"),
            "median": None,
            "p10": None,
            "p90": None,
            "lower10_tail_mean": None,
            "upper10_tail_mean": None,
            "method": "ZONAL_STATISTICS",
        }

    for d in (median, p10, p90):
        for zid, vals in d.items():
            results.setdefault(zid, {"method": "ZONAL_STATISTICS"}).update(vals)

    missing = sorted(zones_all - set(results.keys()))
    if missing and ENABLE_MISSING_ZONE_POINT_BACKSTOP:
        back = point_backstop_for_missing_zones(zone_fc, zone_field, raster, missing)
        results.update(back)

    # Write metric CSV
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            zone_field,
            "mean",
            "median",
            "lower10_tail_mean",
            "upper10_tail_mean",
            "p10_threshold",
            "p90_threshold",
            "min",
            "max",
            "cell_count",
            "zone_area_m2",
            "raster_cell_area_m2",
            "area_from_cells_m2",
            "data_coverage_prop",
            "method",
        ])
        for zid in sorted(zones_all):
            r = results.get(zid, {})
            zone_area = zareas.get(zid, 0.0)
            area_cells = r.get("area_from_cells_m2")
            if area_cells is None and r.get("count") not in (None, ""):
                try:
                    area_cells = float(r.get("count")) * cell_area
                except Exception:
                    area_cells = None
            coverage = (float(area_cells) / zone_area) if area_cells not in (None, "") and zone_area else None
            w.writerow([
                zid,
                r.get("mean"),
                r.get("median"),
                r.get("lower10_tail_mean"),
                r.get("upper10_tail_mean"),
                r.get("p10"),
                r.get("p90"),
                r.get("min"),
                r.get("max"),
                r.get("count"),
                zone_area,
                cell_area,
                area_cells,
                coverage,
                r.get("method", "MISSING_FROM_ZONAL_OUTPUT"),
            ])

    # QA CSV
    with open(qa_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            zone_field,
            "zone_area_m2",
            "cell_count",
            "estimated_cells_by_area",
            "area_from_cells_m2",
            "data_coverage_prop",
            "qa_flag",
            "method",
        ])
        for zid in sorted(zones_all):
            r = results.get(zid, {})
            zone_area = zareas.get(zid, 0.0)
            count = r.get("count")
            area_cells = r.get("area_from_cells_m2")
            if area_cells is None and count not in (None, ""):
                try:
                    area_cells = float(count) * cell_area
                except Exception:
                    area_cells = None
            est_cells = zone_area / cell_area if cell_area else None
            coverage = (float(area_cells) / zone_area) if area_cells not in (None, "") and zone_area else None
            flag = "OK"
            if zid not in results:
                flag = "MISSING_FROM_ZONAL_OUTPUT"
            elif count in (None, "") or float(count or 0) == 0:
                flag = "NO_RASTER_CELLS"
            elif float(count or 0) < SMALL_ZONE_CELL_COUNT_WARNING:
                flag = "VERY_FEW_RASTER_CELLS_REVIEW"
            elif coverage is not None and coverage < 0.5:
                flag = "LOW_RASTER_CELL_COVERAGE_REVIEW"
            w.writerow([zid, zone_area, count, est_cells, area_cells, coverage, flag, r.get("method")])

    log(f"Wrote continuous raster output: {out_csv}")
    log(f"Wrote QA output: {qa_csv}")


# =============================================================================
# RASTER CATEGORICAL / CATEGORICAL WIDE OUTPUT HELPERS
# =============================================================================


def normalize_class_value(value):
    """Normalize class values so 1 and 1.0 do not become separate columns."""
    s = str(value).strip()
    if s == "":
        return "EMPTY"
    try:
        f = float(s)
        if f.is_integer():
            return str(int(f))
    except Exception:
        pass
    return s


def class_sort_key(value):
    """Sort class values numerically where possible, otherwise alphabetically."""
    s = normalize_class_value(value)
    try:
        return (0, float(s), s)
    except Exception:
        return (1, s.lower(), s)


def parse_tabulate_area_class_value(field_name):
    """Convert TabulateArea fields like VALUE_1 into class value 1."""
    cf = str(field_name)
    m = re.search(r"(-?\d+(?:_\d+)?)$", cf)
    if m:
        return normalize_class_value(m.group(1).replace("_", "."))
    return normalize_class_value(cf)


def make_unique_class_specs(class_values, lookup_map):
    """
    Build stable wide-output column names for categorical classes.

    The output CSV keeps the readable column names, while the companion
    *_class_columns.csv file preserves the exact class value and label for each pair
    of area/proportion columns.
    """
    seen_values = set()
    values = []
    for value in class_values:
        norm_value = normalize_class_value(value)
        if norm_value not in seen_values:
            seen_values.add(norm_value)
            values.append(norm_value)

    used_tokens = set()
    specs = []
    for value in sorted(values, key=class_sort_key):
        label = lookup_label(lookup_map, value)
        value_token = safe_name(value, 24)
        label_token = safe_name(label, 48)
        if label_token and label_token.lower() != value_token.lower():
            token_base = safe_name(f"class_{value_token}_{label_token}", 80)
        else:
            token_base = safe_name(f"class_{value_token}", 80)

        token = token_base
        i = 2
        while token.lower() in used_tokens:
            suffix = f"_{i}"
            token = safe_name(token_base[: max(1, 80 - len(suffix))] + suffix, 80)
            i += 1
        used_tokens.add(token.lower())

        specs.append({
            "class_value": value,
            "class_label": label,
            "token": token,
            "area_field": f"{token}_area_m2",
            "prop_field": f"{token}_prop",
        })
    return specs


def write_categorical_class_legend(legend_csv, specs):
    with open(legend_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["class_value", "class_label", "area_field", "proportion_field"])
        for spec in specs:
            w.writerow([spec["class_value"], spec["class_label"], spec["area_field"], spec["prop_field"]])


def write_categorical_wide_csv(out_csv, legend_csv, zone_field, zone_areas, area_by_zone_class, class_values, lookup_map):
    specs = make_unique_class_specs(class_values, lookup_map)

    header = [zone_field, "zone_area_m2", "data_area_m2", "data_coverage_prop"]
    for spec in specs:
        header.extend([spec["area_field"], spec["prop_field"]])

    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        for zid, zone_area in sorted(zone_areas.items()):
            class_areas = area_by_zone_class.get(zid, {})
            data_area = sum(float(v or 0.0) for v in class_areas.values())
            row = [
                zid,
                zone_area,
                data_area,
                (data_area / zone_area if zone_area else None),
            ]
            for spec in specs:
                area = float(class_areas.get(spec["class_value"], 0.0) or 0.0)
                row.extend([area, (area / zone_area if zone_area else None)])
            w.writerow(row)

    write_categorical_class_legend(legend_csv, specs)


def parse_tabulate_area_table(tab_table, zone_field, zone_areas, lookup_map):
    zfield = get_field_name(tab_table, zone_field)
    fields = arcpy.ListFields(tab_table)
    exclude = {zfield.upper(), "OBJECTID", "OID", "FID"}

    # TabulateArea default schema has one numeric field per class, often VALUE_1, VALUE_2, etc.
    class_fields = [
        f.name for f in fields
        if f.type in {"SmallInteger", "Integer", "Single", "Double"} and f.name.upper() not in exclude
    ]
    class_value_by_field = {cf: parse_tabulate_area_class_value(cf) for cf in class_fields}

    # Retain all classes represented in the lookup, even if a class has zero area in this run.
    class_values = set(class_value_by_field.values())
    class_values.update(normalize_class_value(k) for k in lookup_map.keys())

    area_by_zone_class = {str(zid): {} for zid in zone_areas.keys()}
    with arcpy.da.SearchCursor(tab_table, [zfield] + class_fields) as cur:
        for row in cur:
            zid = str(row[0])
            zdict = area_by_zone_class.setdefault(zid, {})
            for i, cf in enumerate(class_fields, start=1):
                area = float(row[i] or 0.0)
                if area <= 0:
                    continue
                class_value = class_value_by_field[cf]
                zdict[class_value] = zdict.get(class_value, 0.0) + area

    qa = []
    for zid, zone_area in sorted(zone_areas.items()):
        total_data_area = sum(float(v or 0.0) for v in area_by_zone_class.get(zid, {}).values())
        qa.append([zid, zone_area, total_data_area, (total_data_area / zone_area if zone_area else None)])

    return area_by_zone_class, class_values, qa


def process_categorical_raster(zone_fc, zone_field, raster, class_field, title, lookup_map, out_csv, qa_csv):
    cell_x, cell_y, cell_area = raster_resolution(raster)
    zareas = zone_area_dict(zone_fc, zone_field)

    arcpy.env.snapRaster = raster
    arcpy.env.cellSize = raster
    arcpy.env.extent = raster
    arcpy.env.outputCoordinateSystem = arcpy.Describe(zone_fc).spatialReference

    t_area = scratch_path(f"ta_{title}")
    run_tabulate_area(zone_fc, zone_field, raster, class_field, t_area, processing_cell_size=cell_x)

    area_by_zone_class, class_values, qa_rows = parse_tabulate_area_table(t_area, zone_field, zareas, lookup_map)
    legend_csv = os.path.join(OUT_DIR, f"{title}_class_columns.csv")

    write_categorical_wide_csv(out_csv, legend_csv, zone_field, zareas, area_by_zone_class, class_values, lookup_map)

    with open(qa_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([zone_field, "zone_area_m2", "data_area_m2", "data_coverage_prop"])
        w.writerows(qa_rows)

    log(f"Wrote categorical raster WIDE output: {out_csv}")
    log(f"Wrote categorical raster class-column legend: {legend_csv}")
    log(f"Wrote QA output: {qa_csv}")


# =============================================================================
# VECTOR PROCESSING
# =============================================================================


def process_categorical_vector(zone_fc, zone_field, in_fc, in_field, title, lookup_map, out_csv, qa_csv):
    zfield = get_field_name(zone_fc, zone_field)
    ifield = get_field_name(in_fc, in_field)
    zareas = zone_area_dict(zone_fc, zone_field)

    inter_fc = scratch_path(f"ix_{title}")
    log(f"Intersecting categorical vector with ecodistricts: {title}")
    arcpy.analysis.PairwiseIntersect([zone_fc, in_fc], inter_fc, "ALL", None, "INPUT")

    area_field = "_AREA_M2"
    if not get_field_name(inter_fc, area_field, required=False):
        arcpy.management.AddField(inter_fc, area_field, "DOUBLE")
    arcpy.management.CalculateField(inter_fc, area_field, "!shape.area@SQUAREMETERS!", "PYTHON3")

    area_by_zone_class = {str(zid): {} for zid in zareas.keys()}
    class_values = set(normalize_class_value(k) for k in lookup_map.keys())

    with arcpy.da.SearchCursor(inter_fc, [zfield, ifield, area_field]) as cur:
        for zid, cls, area in cur:
            sid = str(zid)
            cval = normalize_class_value(cls)
            class_values.add(cval)
            area = float(area or 0.0)
            zdict = area_by_zone_class.setdefault(sid, {})
            zdict[cval] = zdict.get(cval, 0.0) + area

    legend_csv = os.path.join(OUT_DIR, f"{title}_class_columns.csv")
    write_categorical_wide_csv(out_csv, legend_csv, zone_field, zareas, area_by_zone_class, class_values, lookup_map)

    with open(qa_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([zone_field, "zone_area_m2", "intersected_data_area_m2", "data_coverage_prop"])
        for zid, zone_area in sorted(zareas.items()):
            da = sum(float(v or 0.0) for v in area_by_zone_class.get(zid, {}).values())
            w.writerow([zid, zone_area, da, (da / zone_area if zone_area else None)])

    log(f"Wrote categorical vector WIDE output: {out_csv}")
    log(f"Wrote categorical vector class-column legend: {legend_csv}")
    log(f"Wrote QA output: {qa_csv}")

def weighted_quantiles_from_pairs(pairs):
    """pairs = [(value, weight_area), ...]. Returns median, p10, p90, lower_tail_mean, upper_tail_mean."""
    clean = [(float(v), float(w)) for v, w in pairs if v is not None and w and float(w) > 0]
    if not clean:
        return None, None, None, None, None
    clean.sort(key=lambda x: x[0])
    total_w = sum(w for _, w in clean)

    def q(prob):
        target = total_w * prob
        acc = 0.0
        for v, w in clean:
            acc += w
            if acc >= target:
                return v
        return clean[-1][0]

    p10 = q(0.10)
    med = q(0.50)
    p90 = q(0.90)

    lower = [(v, w) for v, w in clean if v <= p10]
    upper = [(v, w) for v, w in clean if v >= p90]

    def wmean(sub):
        sw = sum(w for _, w in sub)
        return sum(v * w for v, w in sub) / sw if sw else None

    return med, p10, p90, wmean(lower), wmean(upper)


def process_continuous_vector(zone_fc, zone_field, in_fc, in_field, title, out_csv, qa_csv):
    zfield = get_field_name(zone_fc, zone_field)
    ifield = get_field_name(in_fc, in_field)
    zareas = zone_area_dict(zone_fc, zone_field)

    inter_fc = scratch_path(f"ixc_{title}")
    log(f"Intersecting continuous vector with ecodistricts: {title}")
    arcpy.analysis.PairwiseIntersect([zone_fc, in_fc], inter_fc, "ALL", None, "INPUT")

    area_field = "_AREA_M2"
    if not get_field_name(inter_fc, area_field, required=False):
        arcpy.management.AddField(inter_fc, area_field, "DOUBLE")
    arcpy.management.CalculateField(inter_fc, area_field, "!shape.area@SQUAREMETERS!", "PYTHON3")

    values_by_zone = {}
    with arcpy.da.SearchCursor(inter_fc, [zfield, ifield, area_field]) as cur:
        for zid, val, area in cur:
            if val is None:
                continue
            try:
                fval = float(val)
            except Exception:
                continue
            sid = str(zid)
            values_by_zone.setdefault(sid, []).append((fval, float(area or 0.0)))

    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            zone_field, "mean", "median", "lower10_tail_mean", "upper10_tail_mean",
            "p10_threshold", "p90_threshold", "min", "max", "n_intersections",
            "zone_area_m2", "intersected_data_area_m2", "data_coverage_prop", "method"
        ])
        for zid, zone_area in sorted(zareas.items()):
            pairs = values_by_zone.get(zid, [])
            if not pairs:
                w.writerow([zid, None, None, None, None, None, None, None, None, 0, zone_area, 0, 0, "NO_INTERSECTION"])
                continue
            total_area = sum(wt for _, wt in pairs)
            mean = sum(v * wt for v, wt in pairs) / total_area if total_area else None
            vals = [v for v, _ in pairs]
            med, p10, p90, lower, upper = weighted_quantiles_from_pairs(pairs)
            w.writerow([
                zid, mean, med, lower, upper, p10, p90, min(vals), max(vals), len(pairs),
                zone_area, total_area, (total_area / zone_area if zone_area else None), "AREA_WEIGHTED_VECTOR_INTERSECTION"
            ])

    with open(qa_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([zone_field, "zone_area_m2", "intersected_data_area_m2", "data_coverage_prop"])
        for zid, zone_area in sorted(zareas.items()):
            total_area = sum(wt for _, wt in values_by_zone.get(zid, []))
            w.writerow([zid, zone_area, total_area, (total_area / zone_area if zone_area else None)])

    log(f"Wrote continuous vector output: {out_csv}")
    log(f"Wrote QA output: {qa_csv}")


# =============================================================================
# INVENTORY / MAIN
# =============================================================================


def read_inventory(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = []
        for r in reader:
            if norm_text(r.get("Use")) == "yes":
                rows.append(r)
    return rows


def process_inventory_row(row, poly_fc, poly_sr):
    title = get_title(row)
    path = dataset_path_from_inventory(row)
    in_field = get_input_value_field(row)
    lookup_path = str(first_existing_key(row, ["LookUpTable", "LookupTable", "Lookup"], "")).strip()
    feature_kind, metric_type = classify_inventory_row(row)

    out_csv = os.path.join(OUT_DIR, f"{title}_ecodistrict_metrics.csv")
    qa_csv = os.path.join(QA_DIR, f"{title}_qa.csv")

    log("-" * 80)
    log(f"Processing {title}")
    log(f"  path: {path}")
    log(f"  feature_kind: {feature_kind}; metric_type: {metric_type}; field: {in_field}")

    if not arcpy.Exists(path) and not os.path.exists(path):
        log(f"Missing input; skipping: {path}", "warning")
        return

    lookup_map, lookup_header = load_lookup(lookup_path)

    if feature_kind == "raster":
        raster = ensure_projected_raster(path, poly_sr, metric_type, title)
        if metric_type == "continuous":
            process_continuous_raster(poly_fc, ZONE_FIELD, raster, title, out_csv, qa_csv)
        else:
            # Most rasters use VALUE; use inventory field if it exists as a raster attribute field.
            class_field = in_field or "Value"
            process_categorical_raster(poly_fc, ZONE_FIELD, raster, class_field, title, lookup_map, out_csv, qa_csv)
    else:
        vec = ensure_projected_vector(path, poly_sr, title)
        if metric_type == "continuous":
            process_continuous_vector(poly_fc, ZONE_FIELD, vec, in_field, title, out_csv, qa_csv)
        else:
            process_categorical_vector(poly_fc, ZONE_FIELD, vec, in_field, title, lookup_map, out_csv, qa_csv)


def main():
    try:
        preflight()
        poly_sr = arcpy.Describe(POLYGON_FC).spatialReference
        poly_fc = POLYGON_FC

        rows = read_inventory(INVENTORY_CSV)
        log(f"Inventory rows with Use == Yes: {len(rows)}")

        for row in rows:
            try:
                process_inventory_row(row, poly_fc, poly_sr)
            except Exception as exc:
                title = get_title(row)
                err_file = os.path.join(QA_DIR, f"{title}_ERROR_{RUN_STAMP}.txt")
                with open(err_file, "w", encoding="utf-8") as f:
                    f.write(f"Error processing {title}\n\n")
                    f.write(str(exc))
                    f.write("\n\nTraceback:\n")
                    f.write(traceback.format_exc())
                    f.write("\n\nArcPy messages:\n")
                    try:
                        f.write(arcpy.GetMessages())
                    except Exception:
                        pass
                log(f"ERROR processing {title}. Details written to: {err_file}", "error")
                log(str(exc), "error")
                # Continue to next inventory row instead of killing the whole batch.
                continue

        log("COMPLETE")
        log(f"Outputs: {OUT_DIR}")
        log(f"QA files: {QA_DIR}")

    finally:
        try:
            arcpy.CheckInExtension("Spatial")
        except Exception:
            pass


if __name__ == "__main__":
    main()
