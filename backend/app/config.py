from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    coc_email: str = ""
    coc_password: str = ""
    gemini_api_key: str = ""
    vision_model: str = ""
    text_model: str = ""
    replay: bool = False
    # Optional price table. Without both prices the UI shows calls and tokens only, never a cost.
    price_input_per_mtok: float | None = None
    price_output_per_mtok: float | None = None
    price_currency: str = "USD"


settings = Settings()
