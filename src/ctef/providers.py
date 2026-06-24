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


def generate(messages: list[dict], *, provider: str, model: str) -> str:
    if provider == "mock":
        return _generate_mock(messages)
    if provider == "anthropic":
        return _generate_anthropic(messages, model)
    if provider == "openai":
        return _generate_openai(messages, model)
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


def _generate_openai(messages: list[dict], model: str) -> str:
    import openai  # lazy

    from config.settings import get_settings

    s = get_settings()
    kwargs = {"api_key": s.key}
    if s.base_url:
        kwargs["base_url"] = s.base_url
    client = openai.OpenAI(**kwargs)

    resp = client.chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=_MAX_TOKENS,
        response_format={"type": "json_object"},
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


def _mean_of(by_name: dict, name: str):
    c = by_name.get(name)
    return c["mean"] if c and c.get("mean") is not None else None


def _generate_mock(messages: list[dict]) -> str:
    user = "\n".join(m["content"] for m in messages if m["role"] == "user")

    try:
        auth = json.loads(_extract_fence(user, "authoritative_data") or "{}")
    except json.JSONDecodeError:
        auth = {}
    try:
        change = json.loads(_extract_fence(user, "change_context") or "{}")
    except json.JSONDecodeError:
        change = {}

    continuous = auth.get("continuous", [])
    categorical = auth.get("categorical", [])
    by_name = {c["name"]: c for c in continuous}

    ident = re.search(r"Ecoregion identity:\s*(.*?)\s*\(ecozone:\s*(.*?)\)", user)
    name = ident.group(1) if ident else "This ecoregion"
    zone = ident.group(2) if ident else ""

    mat = _mean_of(by_name, "Mean annual temperature")
    slope = _mean_of(by_name, "Slope gradient")
    elev = by_name.get("Elevation")
    top_class = categorical[0]["classes"][0]["label"].lower() if (categorical and categorical[0].get("classes")) else ""

    # at_a_glance: SHORT qualitative descriptors only — no numbers (numbers live in the
    # deterministic panels). Each descriptor is derived from the provided data.
    glance: list[str] = []
    if top_class:
        glance.append(f"{top_class}-dominated land cover")
    if mat is not None:
        glance.append("cold arctic climate" if mat < -4 else "cold continental climate" if mat < 0 else "cool climate")
    if elev and elev.get("max") is not None:
        mx = elev["max"]
        glance.append("high-relief terrain" if mx >= 1000 else "moderate-relief terrain" if mx >= 400 else "low-relief terrain")
    if slope is not None:
        glance.append("rugged, steep slopes" if slope >= 8 else "moderately rugged terrain" if slope >= 3 else "gentle terrain")
    glance.append(f"part of the {zone} ecozone" if zone else "broad ecoregion")
    glance = glance[:5]

    climate_phrase = "a cold, short-season climate" if (mat is not None and mat < 0) else "a cool climate"
    cover_phrase = f", dominated by {top_class}" if top_class else ""
    summary = f"The {name} ecoregion, in the {zone} ecozone, is {climate_phrase}{cover_phrase}.".replace(" in the  ecozone,", "")

    old = change.get("old_ecoregion_1995")
    if old:
        change_since_1995 = (
            f'This area was previously delineated within "{old}" in the 1995 framework; '
            "the numeric old-versus-new comparison is pending the authoritative crosswalk."
        )
    else:
        change_since_1995 = (
            "A numeric comparison with the 1995 framework is pending delivery of the "
            "authoritative crosswalk."
        )

    return json.dumps(
        {
            "summary": summary,
            "at_a_glance": glance,
            "change_since_1995": change_since_1995,
        },
        ensure_ascii=False,
    )
