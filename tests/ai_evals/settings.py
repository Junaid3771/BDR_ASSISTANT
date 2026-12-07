"""Configuration for the standalone evaluation suite."""

from os import environ
from pathlib import Path
import re
from types import SimpleNamespace

from dotenv import dotenv_values


DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODEL = "gemini-3.1-flash-lite"
GENERATION_MODEL_IDS = ("gemini-4-hydrogen", "gemini-3.8-flash", DEFAULT_MODEL, DEFAULT_FALLBACK_MODEL)
ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
LIMITS = {
    "max_calls": 180,
    "max_tokens": 1_200_000,
    "max_seconds": 1_800,
}


def load_settings(path=ENV_PATH):
    values = dotenv_values(path, interpolate=False)

    def get(name, default=""):
        return (environ.get(name, values.get(name, default)) or "").strip()

    mode = get("BDR_AI_EVAL_MODE", "live").lower()
    if mode not in {"live", "generation", "offline"}:
        raise ValueError("BDR_AI_EVAL_MODE must be live, generation or offline.")
    model = get("BDR_AI_MODEL", DEFAULT_MODEL)
    if model not in GENERATION_MODEL_IDS:
        raise ValueError("BDR_AI_MODEL must be a supported Gemini text model ID.")

    def fallback_chain(name, primary, allowed):
        lower_tiers = allowed[allowed.index(primary) + 1:]
        default = DEFAULT_FALLBACK_MODEL if DEFAULT_FALLBACK_MODEL in lower_tiers else ""
        raw = get(name, default)
        chain = tuple(dict.fromkeys(value.strip() for value in raw.split(","))) if raw else ()
        ranked = tuple(model_id for model_id in lower_tiers if model_id in chain)
        if chain != ranked:
            raise ValueError(f"{name} must list supported lower-tier Gemini model IDs in descending order.")
        return chain

    limits = {}
    for name, default in LIMITS.items():
        variable = "BDR_AI_" + name.upper()
        raw = get(variable, str(default))
        if not re.fullmatch(r"[1-9][0-9]{0,9}", raw):
            raise ValueError(f"{variable} must be a positive integer of at most 10 digits.")
        limits[name] = int(raw)

    shared_key = get("GEMINI_API_KEY") or get("API_KEY")
    spacing = get("BDR_AI_MIN_REQUEST_SECONDS", "5")
    if not re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]{1,3})?", spacing) or float(spacing) > 60:
        raise ValueError("BDR_AI_MIN_REQUEST_SECONDS must be between 0 and 60 seconds.")
    return SimpleNamespace(
        mode=mode,
        model=model,
        fallback_models=fallback_chain("BDR_AI_FALLBACK_MODELS", model, GENERATION_MODEL_IDS),
        generation_key=get("BDR_AI_GENERATION_KEY") or shared_key,
        minimum_request_seconds=float(spacing),
        **limits,
    )
