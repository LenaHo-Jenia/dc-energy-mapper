from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # dotenv is optional at runtime
    pass


@dataclass(frozen=True)
class Settings:
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    llm_min_interval: float = float(os.getenv("LLM_MIN_INTERVAL", "0"))
    use_gdelt: bool = os.getenv("USE_GDELT", "1") != "0"
    max_articles_per_site: int = int(os.getenv("MAX_ARTICLES_PER_SITE", "8"))
    gdelt_timespan: str = os.getenv("GDELT_TIMESPAN", "24months")
    user_agent: str = "dcmap-research/0.1 (+https://github.com/LenaHo-Jenia/dc-energy-mapper)"


settings = Settings()
