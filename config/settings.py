from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "PAGEAUDIT_", "env_file": ".env", "extra": "ignore"}

    # Target URL (the single URL to audit)
    url: str = ""

    # Output and caching
    output_dir: Path = Path("./output")
    cache_enabled: bool = True

    # Anthropic auth
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    anthropic_oauth_token: str = Field(default="", alias="ANTHROPIC_OAUTH_TOKEN")
    llm_model: str = "claude-sonnet-4-20250514"

    # Browser settings
    page_timeout: int = 30000
    action_timeout: int = 5000
    viewports: dict[str, tuple[int, int]] = {
        "mobile": (375, 812),
        "tablet": (768, 1024),
        "desktop": (1440, 900),
    }

    # LLM settings
    llm_max_tokens: int = 8192

    # Google PageSpeed Insights
    google_psi_api_key: str = Field(default="", alias="GOOGLE_PSI_API_KEY")

    # Interactive checker (Claude Computer Use)
    interactive_max_steps: int = 30
    interactive_max_tokens: int = 4096
    interactive_viewport: tuple[int, int] = (1280, 800)
    interactive_model: str = ""  # Falls back to llm_model if empty
