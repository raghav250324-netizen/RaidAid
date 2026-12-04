"""The only place that calls a model: budget cap, usage counts, record/replay."""
import hashlib
import json
from pathlib import Path

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import BACKEND_DIR, settings

REPLAY_DIR = BACKEND_DIR / "replay"
MAX_CALLS = 50  # live calls per server run

usage = {"live_calls": 0, "replayed_calls": 0, "input_tokens": 0, "output_tokens": 0}


class LLMError(Exception):
    """Message is safe to show to the user."""


def generate(*, model: str, prompt: str, schema: type[BaseModel], image: bytes | None = None):
    """Returns (parsed schema instance, replayed: bool)."""
    if not model:
        raise LLMError("Model id is not set. Fill VISION_MODEL and TEXT_MODEL in backend/.env.")
    key = hashlib.sha256(
        b"|".join([model.encode(), prompt.encode(), json.dumps(schema.model_json_schema(), sort_keys=True).encode(), image or b""])
    ).hexdigest()
    path: Path = REPLAY_DIR / f"{key}.json"

    if path.exists():
        usage["replayed_calls"] += 1
        return schema.model_validate_json(path.read_text(encoding="utf8")), True
    if settings.replay:
        raise LLMError("Replay mode is on and no recorded response exists for this request.")
    if not settings.gemini_api_key:
        raise LLMError("GEMINI_API_KEY is not set in backend/.env.")
    if usage["live_calls"] >= MAX_CALLS:
        raise LLMError("Model call budget reached. Restart the server to reset it.")

    contents: list = [prompt]
    if image:
        contents.insert(0, types.Part.from_bytes(data=image, mime_type="image/jpeg"))
    client = genai.Client(api_key=settings.gemini_api_key)
    usage["live_calls"] += 1
    try:
        resp = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=schema, temperature=0),
        )
        parsed = schema.model_validate_json(resp.text)
    except Exception as e:
        raise LLMError("The AI model call failed. Try again.") from e
    meta = resp.usage_metadata
    usage["input_tokens"] += (meta.prompt_token_count or 0) if meta else 0
    usage["output_tokens"] += (meta.candidates_token_count or 0) if meta else 0

    REPLAY_DIR.mkdir(exist_ok=True)
    path.write_text(parsed.model_dump_json(), encoding="utf8")
    return parsed, False
