"""Provider-swappable text generation (brief §6).

One public function — ``generate(messages, *, provider, model) -> str`` — fronts
the official ``anthropic``, ``openai``, and Google ``google-genai`` (Gemini) SDKs,
plus a keyless ``mock`` provider for offline / CI runs. Swapping providers is a
config change (PROVIDER in .env), never a code change. A future ``azure`` /
``foundry`` target slots in as one more branch behind the same signature.

SDK imports are lazy (inside each branch) so the mock path needs neither SDK nor
a key, and importing this module has no side effects.

``messages`` is a list of ``{"role": "system"|"user"|"assistant", "content": str}``.
"""

from __future__ import annotations

import json
import re

_MAX_TOKENS = 4000


def generate(
    messages: list[dict], *, provider: str, model: str, response_schema: dict | None = None
) -> str:
    """One text generation. ``response_schema`` (an OpenAI json_schema spec) is honoured only
    by the OpenAI branch (strict Structured Outputs); other providers ignore it and keep the
    tolerant JSON path — a schema mode can be added for them later."""
    if provider == "mock":
        return _generate_mock(messages)
    if provider == "anthropic":
        return _generate_anthropic(messages, model)
    if provider == "openai":
        return _generate_openai(messages, model, response_schema)
    if provider == "gemini":
        return _generate_gemini(messages, model)
    raise ValueError(f"Unknown provider: {provider!r}")


def _split_system(messages: list[dict]) -> tuple[str, list[dict]]:
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    convo = [m for m in messages if m["role"] != "system"]
    return system, convo


def _generate_anthropic(messages: list[dict], model: str) -> str:
    import anthropic  # lazy

    from config.settings import get_settings

    s = get_settings()
    kwargs = {"api_key": s.key}
    if s.base_url:
        kwargs["base_url"] = s.base_url
    client = anthropic.Anthropic(**kwargs)

    system, convo = _split_system(messages)
    resp = client.messages.create(
        model=model,
        max_tokens=_MAX_TOKENS,
        system=system,
        messages=convo,
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")


def _generate_openai(messages: list[dict], model: str, response_schema: dict | None = None) -> str:
    import openai  # lazy

    from config.settings import get_settings

    s = get_settings()
    kwargs = {"api_key": s.key}
    if s.base_url:
        kwargs["base_url"] = s.base_url
    client = openai.OpenAI(**kwargs)

    # Strict Structured Outputs when a schema is supplied (guarantees all nine slots +
    # provenance); otherwise fall back to plain JSON mode.
    if response_schema:
        response_format = {"type": "json_schema", "json_schema": response_schema}
    else:
        response_format = {"type": "json_object"}

    resp = client.chat.completions.create(
        model=model,
        messages=messages,
        # max_completion_tokens (not the deprecated max_tokens) — required by GPT-5 models,
        # accepted by gpt-4o-mini too. Sized generously because GPT-5 reasoning models spend
        # part of this budget on reasoning tokens before any output; gpt-4o-mini just caps
        # actual output well below this.
        max_completion_tokens=16000,
        response_format=response_format,
    )
    return resp.choices[0].message.content or ""


def _generate_gemini(messages: list[dict], model: str) -> str:
    from google import genai  # lazy
    from google.genai import types

    from config.settings import get_settings

    s = get_settings()
    client = genai.Client(api_key=s.key)

    system, convo = _split_system(messages)
    contents = "\n\n".join(m["content"] for m in convo)
    resp = client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system or None,
            response_mime_type="application/json",
            max_output_tokens=_MAX_TOKENS,
        ),
    )
    return resp.text or ""


# ---------------------------------------------------------------------------
# Mock provider — deterministic, keyless, offline.
#
# It builds slot text using ONLY values copied from the authoritative_data,
# crosswalk, and comparisons fences (never source_text), so its output passes
# number-fidelity validation by construction. This exercises the full pipeline
# without a network call or an API key.
# ---------------------------------------------------------------------------

def _extract_fence(text: str, tag: str) -> str:
    # Anchor the opening/closing tags to line start so a literal reference to a
    # tag inside prose (e.g. "...and the comparisons block") cannot be mistaken
    # for a real fence.
    m = re.search(rf"^<{tag}[^>]*>\s*(.*?)\s*^</{tag}>", text, re.S | re.M)
    return m.group(1) if m else ""


def _num(v):
    """Coerce an injected numeric value to float, tolerating thousands separators (Build 09
    A2 injects magnitudes >= 1,000 as strings like "1,581")."""
    if isinstance(v, str):
        try:
            return float(v.replace(",", ""))
        except ValueError:
            return None
    return v


def _mean_of(by_name: dict, name: str):
    c = by_name.get(name)
    return _num(c["mean"]) if c and c.get("mean") is not None else None


def _generate_mock(messages: list[dict]) -> str:
    user = "\n".join(m["content"] for m in messages if m["role"] == "user")

    try:
        auth = json.loads(_extract_fence(user, "authoritative_data") or "{}")
    except json.JSONDecodeError:
        auth = {}
    try:
        cw = json.loads(_extract_fence(user, "crosswalk_overlap") or "{}")
    except json.JSONDecodeError:
        cw = {}

    has_source = '<source_text source="none"' not in user
    nl_matches = cw.get("nl_matches", [])
    dominant = nl_matches[0] if nl_matches else None

    continuous = auth.get("continuous", [])
    categorical = auth.get("categorical", [])
    by_name = {c["name"]: c for c in continuous}

    ident = re.search(r"Ecoregion(?:\s+identity)?:\s*(.*?)\s*\(ecozone:\s*(.*?)\)", user)
    name = ident.group(1) if ident else "This ecoregion"
    zone = ident.group(2) if ident else ""

    mat = _mean_of(by_name, "Mean annual temperature")
    slope = _mean_of(by_name, "Slope gradient")
    elev = by_name.get("Elevation")
    classes = [c["label"].lower() for c in categorical[0]["classes"]] if (categorical and categorical[0].get("classes")) else []
    top1 = classes[0] if classes else "mixed cover"
    top2 = classes[1] if len(classes) > 1 else ""

    climate = "a cold arctic climate" if (mat is not None and mat < -4) else "a cold continental climate" if (mat is not None and mat < 0) else "a cool climate"
    relief = "low-relief terrain"
    elev_max = _num(elev.get("max")) if elev else None
    if elev_max is not None:
        relief = "high-relief terrain" if elev_max >= 1000 else "moderate-relief terrain" if elev_max >= 400 else "low-relief terrain"
    rugged = ""
    if slope is not None:
        rugged = "steep, rugged slopes" if slope >= 8 else "moderately rugged ground" if slope >= 3 else "gentle slopes"

    # All mock prose is qualitative and number-free (numbers live in the deterministic
    # panels), so it passes number-fidelity by construction. Real prose comes from a provider.
    identity = f"The {name} ecoregion lies within the {zone} ecozone. It combines several ecodistricts into a single unit characterised by {climate} and {top1}-dominated cover.".replace("the  ecozone", "its ecozone")
    distinguishing = f"It stands apart for its {relief}{(' and ' + rugged) if rugged else ''}, together with its {top1} character that distinguishes it from neighbouring ecoregions."
    if dominant:
        distinguishing += f" It corresponds to about {dominant['ctef_overlap_pct']}% of the NL {dominant['nl_unit']} ecoregion ({dominant['relationship']})."
    chips = [c for c in [top1, climate.replace("a ", ""), relief, rugged] if c][:6]
    physical_setting = f"The landscape is {relief}{(', with ' + rugged) if rugged else ''}, and this terrain regime largely defines the ecoregion's extent."
    soils = "Parent materials and surficial deposits vary across the constituent ecodistricts; permafrost and ground ice occur where mapped." if any(c["name"].startswith(("Ground ice", "Surficial", "Bedrock")) for c in categorical) else ""
    climate_hydrology = f"The ecoregion has {climate}; drainage from precipitation feeds its lakes, streams, and wetland complexes."
    vegetation_landcover = f"Land cover is dominated by {top1}{(' and ' + top2) if top2 else ''}, reflecting the region's climate and terrain." if classes else ""
    highlights = [f"{top1} is the defining land-cover character", f"{relief} shapes habitat across the region"]
    if top2:
        highlights.append(f"significant {top2} adds internal variation")

    # change_since_1995 populated deterministically from the authoritative NL crosswalk.
    if dominant:
        pct = dominant.get("ctef_overlap_pct")
        nl = dominant.get("nl_unit")
        rel = dominant.get("relationship")
        if rel == "near one-to-one match":
            change_since_1995 = f"Essentially unchanged from the former NL {nl} ecoregion (~{pct}% overlap)."
        elif rel == "CTEF unit mostly within larger NL unit":
            change_since_1995 = (
                f"A refinement of the larger former NL {nl} ecoregion, covering ~{pct}% of the new unit."
            )
        elif len(nl_matches) >= 2:
            names = " and ".join(f"NL {m['nl_unit']}" for m in nl_matches[:3])
            change_since_1995 = f"Combines parts of the former {names} ecoregions."
        else:
            change_since_1995 = f"Corresponds to about {pct}% of the former NL {nl} ecoregion."
    else:
        change_since_1995 = "A comparison with the former ecological delineation is not yet available."

    # Per-section provenance: data (roll-up/crosswalk), document (fed source text), or
    # inference (model reasoning). soils/highlights are tagged inference to surface the
    # "soils are poorly developed" class of unsupported claim Nadele flagged.
    doc_or_inf = "document" if has_source else "inference"
    provenance = {
        "identity": "data",
        "distinguishing": "data",
        "chips": "data",
        "physical_setting": doc_or_inf,
        "soils_parent_materials_permafrost": "inference",
        "climate_hydrology": "data",
        "vegetation_landcover": "data",
        "highlights": "inference",
        "change_since_1995": "data",
    }

    return json.dumps(
        {
            "identity": identity,
            "distinguishing": distinguishing,
            "chips": chips,
            "physical_setting": physical_setting,
            "soils_parent_materials_permafrost": soils,
            "climate_hydrology": climate_hydrology,
            "vegetation_landcover": vegetation_landcover,
            "highlights": highlights,
            "change_since_1995": change_since_1995,
            "provenance": provenance,
        },
        ensure_ascii=False,
    )
