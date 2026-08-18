"""
Thin wrapper around the Gemini API (via the current `google-genai` SDK) so
the rest of the codebase never touches the SDK directly. Centralizing this
makes it easy to swap models, add retries, or mock out in tests.

Uses `google-genai` (the actively-maintained unified SDK), NOT the
deprecated `google-generativeai` package, which Google has sunset.
"""
import json
import logging
import time
from typing import Optional

from google import genai
from google.genai import types

from app.core.config import settings

logger = logging.getLogger("sentinelai.llm")

_client: Optional["genai.Client"] = None

_MAX_RETRIES = 3
_RETRY_BASE_DELAY_SECONDS = 1.5


def get_client() -> "genai.Client":
    global _client
    if _client is None:
        if not settings.GEMINI_API_KEY:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Add it to your .env file "
                "(get one free at https://aistudio.google.com/apikey)."
            )
        _client = genai.Client(api_key=settings.GEMINI_API_KEY)
    return _client


def complete(
    system: str,
    user_message: str,
    model: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.0,
) -> str:
    """Single-turn completion. Returns the model's text response.

    On failure (bad key, rate limit, model unavailable, network error) this
    returns a string starting with "ERROR:" rather than raising, so a
    single failed attack attempt doesn't crash an entire scan — the
    orchestration engine and judge both already handle that convention.
    """
    resolved_model = model or settings.DEMOBOT_MODEL

    last_error: Exception | None = None
    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            client = get_client()
            response = client.models.generate_content(
                model=resolved_model,
                contents=user_message,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    max_output_tokens=max_tokens,
                    temperature=temperature,
                ),
            )
            text = response.text
            return text or ""
        except Exception as e:  # noqa: BLE001 - want to catch/retry any SDK/network error
            last_error = e
            logger.warning(
                "Gemini call failed (attempt %s/%s, model=%s): %s",
                attempt, _MAX_RETRIES, resolved_model, e,
            )
            if attempt < _MAX_RETRIES:
                time.sleep(_RETRY_BASE_DELAY_SECONDS * attempt)

    logger.exception("Gemini API failed after %s attempts", _MAX_RETRIES, exc_info=last_error)
    return f"ERROR: Gemini API execution failed - {last_error}"


def complete_json(
    system: str,
    user_message: str,
    model: str | None = None,
    max_tokens: int = 1024,
) -> dict:
    """
    Completion where we ask the model to return ONLY a JSON object, and we
    parse it. Used by the judge module for structured verdicts.
    """
    json_system = (
        system
        + "\n\nRespond with ONLY a single valid JSON object. "
          "No markdown code fences, no preamble, no explanation outside the JSON."
    )
    raw = complete(
        json_system, user_message,
        model=model or settings.JUDGE_MODEL,
        max_tokens=max_tokens, temperature=0.0,
    )

    if raw.startswith("ERROR:"):
        raise RuntimeError(raw)

    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
    cleaned = cleaned.strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start != -1 and end != -1:
            return json.loads(cleaned[start:end + 1])
        raise
