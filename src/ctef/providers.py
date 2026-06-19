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


def _generate_mock(messages: list[dict]) -> str:
    user = "\n".join(m["content"] for m in messages if m["role"] == "user")

    try:
        metrics = json.loads(_extract_fence(user, "authoritative_data") or "[]")
    except json.JSONDecodeError:
        metrics = []
    try:
        comparisons = json.loads(_extract_fence(user, "comparisons") or "[]")
    except json.JSONDecodeError:
        comparisons = []
    try:
        crosswalk = json.loads(_extract_fence(user, "crosswalk") or "{}")
    except json.JSONDecodeError:
        crosswalk = {}

    at_a_glance = [
        f"{m['name']}: {m['value']} {m['unit']}".strip() for m in metrics[:5]
    ]

    if metrics:
        summary = (
            "This ecoregion is characterised by a mean annual temperature of "
            f"{metrics[0]['value']} {metrics[0]['unit']}".rstrip()
        )
        if len(metrics) > 1:
            summary += (
                f" and {metrics[1]['name'].lower()} of "
                f"{metrics[1]['value']} {metrics[1]['unit']}".rstrip()
            )
        summary += "."
    else:
        summary = "No authoritative metrics were provided."

    parts: list[str] = []
    change_type = crosswalk.get("change_type", "unchanged")
    if change_type == "unchanged":
        parts.append("The ecoregion boundary is unchanged since 1995.")
    else:
        props = crosswalk.get("proportions", {})
        if props:
            share = ", ".join(
                f"{int(round(float(v) * 100))}% {k}" for k, v in props.items()
            )
        else:
            share = ", ".join(crosswalk.get("old_names", []))
        parts.append(f"Since 1995 the boundary was {change_type} ({share}).")
    for c in comparisons:
        parts.append(
            f"{c['metric_name']} moved from {c['value_1995']} to "
            f"{c['value_now']} ({c['pct_change']})."
        )
    change_since_1995 = " ".join(parts)

    return json.dumps(
        {
            "summary": summary,
            "at_a_glance": at_a_glance,
            "change_since_1995": change_since_1995,
        },
        ensure_ascii=False,
    )
