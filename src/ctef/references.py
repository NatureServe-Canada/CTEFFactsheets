"""APA 7th references for the datasets a sheet actually used.

**Hard rule: nothing here is invented.** Every entry below was read out of the documentation
shipped with its dataset (``CTEF info/Template and Database/Draft database/
01_CTEF_ClORP_Documents/`` and ``Reference examples/``), and each entry records *where* in
``stated_in``. Where a dataset ships no recommended citation, the entry drops to a
name-only fallback, is marked ``verified=False``, and emits a ``qa_note`` — an author, a
producer, a year or a DOI is never supplied to fill the gap.

Selection is usage-driven: an entry appears on a sheet only if that sheet drew on it, so an
NL-only ecoregion never cites CERQ and an ecoregion without an IndVal value never cites SCANFI.
Deliberately **not** listed: ESWG 1995. It reaches us only through the Atlas (cite what you
consulted), and listing it would wrongly imply the change section compares against the 1995
national framework rather than the former NL provincial delineation.
"""

from __future__ import annotations

from dataclasses import dataclass

# --------------------------------------------------------------------------- #
# The registry. `sort_key` is the APA alphabetising key (author/organisation).
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Reference:
    key: str
    apa: str
    sort_key: str
    stated_in: str  # the shipped document the citation text was read from
    verified: bool = True  # False => name-only fallback form, flagged in qa_notes
    qa_note: str = ""


_CLIMATENA_QA = (
    "References: the ClimateNA entry is UNVERIFIED. The shipped ClimateNA_Help.docx cites only "
    '"Wang et al. 2016" and gives version 7.41; the author names were supplied from general '
    "knowledge rather than from the package, and no journal is asserted. Candidate reference, "
    "requires verification before publication: Wang, T., Hamann, A., Spittlehouse, D., & "
    "Carroll, C. (2016). Locally downscaled and spatially customizable climate data for "
    "historical and future periods for North America. PLoS ONE, 11(6), e0156720."
)
_TERRAIN_QA = (
    "References: the WhiteboxTools and SAGA GIS entries cite the documentation named under "
    '"Core References" in TerrainModelling_Readme.docx; that readme states no author or year, '
    "so neither is asserted."
)

REFERENCES: dict[str, Reference] = {
    r.key: r
    for r in (
        Reference(
            key="atlas",
            apa=(
                "Riley, J. L., Notzl, L., & Greene, R. (2013). Labrador Nature Atlas: Volume "
                "two. Ecozones, ecoregions and ecodistricts. Nature Conservancy of Canada."
            ),
            sort_key="riley",
            stated_in="Labrador-Nature-Atlas-Vol2.pdf, title page",
        ),
        Reference(
            key="bedgeo",
            apa="Bedrock geology [Data set]. (Bedrock_Xwalk class crosswalk).",
            sort_key="bedrock geology",
            stated_in="no readme ships with the bedrock geology input",
            verified=False,
            qa_note=(
                "References: the bedrock geology entry uses a name-only fallback form. No readme "
                "or recommended citation ships with that input, so no author, producer, version "
                "or year is asserted."
            ),
        ),
        Reference(
            key="cerq_data",
            apa=(
                "Gouvernement du Québec, Ministère du Développement durable, de l'Environnement "
                "et de la Lutte contre les changements climatiques, Direction de l'expertise en "
                "biodiversité. (2018). Cadre écologique de référence du Québec (CERQ) [Données "
                "numériques vectorielles] (Version de diffusion CERQ-VD201804). MDDELCC-DEB."
            ),
            sort_key="gouvernement du quebec",
            stated_in='GUIDE_UTILISATEUR_CERQ.pdf, "citer la référence de cet outil"',
        ),
        Reference(
            key="cerq_guide",
            apa=(
                "Direction de l'expertise en biodiversité. (2018). Guide d'utilisation du Cadre "
                "écologique de référence du Québec (CERQ) (Version de diffusion 2018). Ministère "
                "du Développement durable, de l'Environnement et de la Lutte contre les "
                "changements climatiques."
            ),
            sort_key="direction de l'expertise en biodiversite",
            stated_in='GUIDE_UTILISATEUR_CERQ.pdf, "Référence à citer"',
        ),
        Reference(
            key="climatena",
            apa=(
                "Wang, T., Hamann, A., Spittlehouse, D., & Carroll, C. (2016). ClimateNA "
                "(Version 7.41) [Computer software]. https://climatena.ca/"
            ),
            sort_key="wang",
            stated_in="ClimateNA_Help.docx (in-text 'Wang et al. 2016' only; no full reference)",
            verified=False,
            qa_note=_CLIMATENA_QA,
        ),
        Reference(
            key="clorp",
            apa=(
                "Flynn, N. (2026). CTEF ClORP ecodistrict metrics package (Version 14) "
                "[Data set]. CTEF Update Project."
            ),
            sort_key="flynn",
            stated_in="README_ClORP_ecodistrict_metrics_20260622.md, header",
        ),
        Reference(
            key="groundice",
            apa=(
                "O'Neill, H. B., Wolfe, S. A., & Duchesne, C. (2022). Ground ice map of Canada "
                "(Geological Survey of Canada Open File 8713, Version 1.1) [Data set]. "
                "Geological Survey of Canada. https://doi.org/10.4095/330294"
            ),
            sort_key="o'neill",
            stated_in='of_8713_v1_1_readme.rtf, "Recommended citation"',
        ),
        Reference(
            key="indval",
            apa=(
                "Dufrêne, M., & Legendre, P. (1997). Species assemblages and indicator species: "
                "The need for a flexible asymmetrical approach. Journal of Vegetation Science, "
                "8(6), 965-974."
            ),
            sort_key="dufrene",
            stated_in="Some indices of vegetation importance.docx, reference list",
        ),
        Reference(
            key="landcov",
            apa="2020 Canada Land Cover [Data set]. (Class index version 2).",
            sort_key="2020 canada land cover",
            stated_in="ClassIndex_v2.pdf (states no citation, producer or year)",
            verified=False,
            qa_note=(
                "References: the 2020 Canada Land Cover entry uses a name-only fallback form. "
                "The shipped ClassIndex_v2.pdf states no recommended citation, producer or year, "
                "so none is asserted."
            ),
        ),
        Reference(
            key="landreg",
            apa=(
                "Statistics Canada. (2025). Land cover register: Documentation (Catalogue No. "
                "16-510-X). Census of Environment: Spatial information products."
            ),
            sort_key="statistics canada",
            stated_in="16-510-x2025001-eng.pdf, title page",
        ),
        Reference(
            key="mrdem",
            apa=(
                "Natural Resources Canada. (2025). Medium resolution digital elevation model "
                "(MRDEM) (Edition 1.1) [Data set]. CanElevation Series. "
                "https://open.canada.ca/data/en/dataset/a4b190fe-e090-4e6d-881e-b87956c07977"
            ),
            sort_key="natural resources canada",
            stated_in="MRDEM_readme.docx, section 6 (Citation)",
        ),
        Reference(
            key="saga",
            apa=(
                "SAGA GIS tool documentation (Version 9.8.1). "
                "https://saga-gis.sourceforge.io/saga_tool_doc/9.8.1/"
            ),
            sort_key="saga gis",
            stated_in='TerrainModelling_Readme.docx, "Core References"',
            verified=False,
            qa_note=_TERRAIN_QA,
        ),
        Reference(
            key="scanfi",
            apa=(
                "Guindon, L., Villemaire, P., Correia, D. L. P., Manka, F., Lacarte, S., & "
                "Smiley, B. (2023). SCANFI: Spatialized Canadian National Forest Inventory data "
                "product [Data set]. Natural Resources Canada, Canadian Forest Service, "
                "Laurentian Forestry Centre. "
                "https://doi.org/10.23687/18e6a919-53fd-41ce-b4e2-44a9707c52dc"
            ),
            sort_key="guindon",
            stated_in="SCANFI _readme.txt, dataset citation",
        ),
        Reference(
            key="surficial",
            apa=(
                "Geological Survey of Canada. (2014). Surficial geology of Canada (Canadian "
                "Geoscience Map 195, preliminary; Surficial Data Model v. 2.0 conversion of Map "
                "1880A; scale 1:5 000 000) [Map]. https://doi.org/10.4095/295462"
            ),
            sort_key="geological survey of canada",
            stated_in='cgm_0195_p1_info.pdf, "Recommended Citation"',
        ),
        Reference(
            key="whitebox",
            apa=(
                "WhiteboxTools user manual. Whitebox Geospatial. "
                "https://www.whiteboxgeo.com/manual/wbt_book/print.html"
            ),
            sort_key="whiteboxtools",
            stated_in='TerrainModelling_Readme.docx, "Core References"',
            verified=False,
            qa_note=_TERRAIN_QA,
        ),
    )
}

# The metrics package is the quantitative backbone of every sheet.
_ALWAYS = ("clorp",)

# ClORP variable -> the reference(s) behind it. Terrain derivatives credit the DEM they were
# computed from as well as the tool that computed them (TerrainModelling_Readme.docx table).
_VAR_REFS: dict[str, tuple[str, ...]] = {
    **{
        var: ("climatena",)
        for var in (
            "MAT", "MWMT", "MCMT", "MAP", "MSP", "DD_0", "DD5", "CMI", "CMD", "RH", "TD",
            "Tave_wt", "Tave_sp", "Tave_sm", "Tave_at", "PPT_wt", "PPT_sp", "PPT_sm", "PPT_at",
        )
    },
    "Elev": ("mrdem",),
    "Slope90": ("mrdem", "whitebox"),
    "TRI90": ("mrdem", "whitebox"),
    "DevBroad": ("mrdem", "whitebox"),
    "GeoMor90": ("mrdem", "whitebox"),
    "VD300": ("mrdem", "saga"),
    "Landcov": ("landcov",),
    "LandReg": ("landreg",),
    "Surf": ("surficial",),
    "BedGeo": ("bedgeo",),
    "Gice": ("groundice",),
    # Tree-species indicator: the SCANFI inventory it is computed from + the IndVal method.
    "IndVal_groups_ecodistrict": ("scanfi", "indval"),
}

_METRIC_SUFFIX = "_ecodistrict_metrics.csv"


def _var_of(source: str) -> str:
    """The ClORP variable behind a metric's ``source`` filename."""
    name = (source or "").strip()
    if name.endswith(_METRIC_SUFFIX):
        return name[: -len(_METRIC_SUFFIX)]
    return name[:-4] if name.endswith(".csv") else name


def _keys_for_document(document: str) -> tuple[str, ...]:
    doc = document or ""
    if doc.startswith("CERQ"):
        return ("cerq_data", "cerq_guide")
    if "Atlas" in doc or "atlas" in doc:  # Nature Atlas Vol 2, or the parks-atlas fallback
        return ("atlas",)
    return ()


def references_for(fdata) -> tuple[list[dict], list[str]]:
    """The APA reference list for one sheet, plus qa notes for any fallback form used.

    Returns (references, qa_notes) where each reference is a plain dict so it serialises
    straight onto the auditable record.
    """
    keys: list[str] = list(_ALWAYS)

    for metric in list(getattr(fdata, "continuous", [])) + list(getattr(fdata, "categorical", [])):
        # A variable withheld from both the prose and the panel is not used by the sheet, so
        # citing it would overstate what the sheet drew on. If its labels are fixed upstream the
        # variable becomes visible again and its citation returns with it.
        if getattr(metric, "label_quality", ""):
            continue
        keys.extend(_VAR_REFS.get(_var_of(getattr(metric, "source", "")), ()))
    for excerpt in getattr(fdata, "excerpts", []) or []:
        keys.extend(_keys_for_document(getattr(excerpt, "document", "")))

    seen: set[str] = set()
    chosen: list[Reference] = []
    for key in keys:
        ref = REFERENCES.get(key)
        if ref is not None and key not in seen:
            seen.add(key)
            chosen.append(ref)
    chosen.sort(key=lambda r: r.sort_key)

    qa_notes = list(dict.fromkeys(r.qa_note for r in chosen if r.qa_note))
    refs = [
        {"key": r.key, "apa": r.apa, "verified": r.verified, "stated_in": r.stated_in}
        for r in chosen
    ]
    return refs, qa_notes
