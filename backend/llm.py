"""Thin wrapper over the Gemini SDK. The key never leaves the server."""
import logging

from google import genai
from google.genai import types

from . import config

log = logging.getLogger("llm")
_client = None


class LLMError(Exception):
    pass


def client() -> genai.Client:
    global _client
    if not config.GEMINI_API_KEY:
        raise LLMError("GEMINI_API_KEY is not set on the server.")
    if _client is None:
        _client = genai.Client(
            api_key=config.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=25_000),
        )
    return _client


async def _call(model: str, contents, cfg: types.GenerateContentConfig):
    try:
        return await client().aio.models.generate_content(
            model=model, contents=contents, config=cfg
        )
    except LLMError:
        raise
    except Exception as exc:  # SDK and network errors
        code = getattr(exc, "code", type(exc).__name__)
        log.warning("Gemini call failed (%s): %s", model, code)
        raise LLMError(f"Gemini request failed ({code}). Check the key and model name.") from exc


async def generate(system: str, history: list, message: str) -> str:
    contents = [
        types.Content(role=t["role"], parts=[types.Part(text=t["text"])]) for t in history
    ]
    contents.append(types.Content(role="user", parts=[types.Part(text=message)]))
    response = await _call(
        config.GEMINI_MODEL,
        contents,
        types.GenerateContentConfig(system_instruction=system, max_output_tokens=2048),
    )
    return (response.text or "").strip() or "(Gemini returned no text.)"


async def classify(system: str, prompt: str, schema):
    response = await _call(
        config.GEMINI_GUARD_MODEL,
        prompt,
        types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
            max_output_tokens=1024,
        ),
    )
    try:
        return schema.model_validate_json(response.text)
    except Exception as exc:
        raise LLMError("Classifier returned an unreadable verdict.") from exc
