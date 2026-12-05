"""All settings, read from environment variables (or backend/.env, which is only a way to set them), and every file path
the app uses. Secrets live nowhere else: not in source, not in the database, not in logs (see app/security.py)."""

import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# ---- paths (one place; modules import these instead of building their own) ----
BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
PROMPTS_DIR = BACKEND_DIR / "app" / "agents" / "prompts"  # one Markdown prompt per agent step
REPLAY_DIR = BACKEND_DIR / "replay"  # recorded model responses (Replay mode)
KNOWLEDGE_DIR = ROOT_DIR / "knowledge"
STRATEGIES_FILE = KNOWLEDGE_DIR / "strategies.md"  # attack strategies the Strategist reads
VILLAGE_RULES_FILE = KNOWLEDGE_DIR / "village_rules.json"  # the village planner's rules file
DEMO_PACK = ROOT_DIR / "demo_pack"  # saved API data, screenshots, ground truth, benchmark
BENCHMARK_FILE = DEMO_PACK / "benchmark.json"
# The environment variable names keep the project's original name so existing setups keep working.
DB_FILE = Path(os.environ.get("WAR_COUNCIL_DB") or BACKEND_DIR / "war_council.db")
PLAYER_RULES_FILE = Path(os.environ.get("WAR_COUNCIL_RULES") or KNOWLEDGE_DIR / "rules.json")

MIN_SECRET_LENGTH = (
    6  # shorter values are not treated as secrets when redacting (they would match ordinary words)
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Secrets: repr=False keeps them out of any accidental print or log of the settings object.
    coc_email: str = Field("", repr=False)
    coc_password: str = Field("", repr=False)
    gemini_api_key: str = Field("", repr=False)
    # Empty = local SQLite file (default for development and CI). A postgres:// URL = hosted Postgres (Vercel).
    database_url: str = Field("", repr=False)

    vision_model: str = ""
    text_model: str = ""
    replay: bool = False
    # Optional price table. Without both prices the UI shows calls and tokens only, never a cost.
    price_input_per_mtok: float | None = None
    price_output_per_mtok: float | None = None
    price_currency: str = "USD"

    # Security and networking (all optional; the defaults suit local development).
    frontend_origin: str = "http://localhost:5173,http://127.0.0.1:5173"  # comma-separated origins allowed by CORS and the WebSocket
    rate_limit_per_minute: int = (
        30  # per client IP on the expensive endpoints; 0 turns the limit off
    )
    # Set TRUSTED_PROXY=1 only when the API sits behind a reverse proxy that writes X-Forwarded-For itself (a hosting
    # platform, nginx). Then the rate limit counts the address the proxy saw. Off by default: the header is ignored.
    trusted_proxy: bool = False
    # Browsers always send an Origin header on a WebSocket. A connection without one is refused unless this is on
    # (command-line tools and tests may turn it on).
    ws_allow_missing_origin: bool = False
    coc_timeout_seconds: float = 20.0  # every call to the Clash of Clans API
    # Live model calls one server process may make before it refuses more (restart to reset). The daily and per-run
    # caps from the Rules page apply on top of this.
    llm_max_calls: int = Field(50, ge=1, le=100_000)
    llm_timeout_seconds: float = 90.0  # every call to Gemini

    def secret_values(self) -> list[str]:
        """The configured secrets that are long enough to redact."""
        values = (self.coc_email, self.coc_password, self.gemini_api_key, self.database_url)
        return [v for v in values if len(v) >= MIN_SECRET_LENGTH]

    def allowed_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_origin.split(",") if o.strip()]


settings = Settings()
