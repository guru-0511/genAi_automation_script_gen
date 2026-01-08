import os
import random
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, AliasChoices

class Settings(BaseSettings):
    VERSION: str = "2.0.0"

    # LLM controls
    OPENAI_MODEL: str = "gpt-4o-mini"
    DEFAULT_SYSTEM_PROMPT: str = (
        "You are a senior QA engineer. Produce precise, reproducible manual test cases."
    )
    FORCE_FALLBACK: bool = False  # never call LLM if True
    REFINEMENT_ENABLED: bool = True

    # how many test cases to request per requirement (min 1, max 5)
    TESTS_PER_REQUIREMENT: int = 2

    # API key (allow OPENAI_API_KEY or MCP_OPENAI_API_KEY)
    OPENAI_API_KEY: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("OPENAI_API_KEY"),
    )

    # Figma API access token
    FIGMA_ACCESS_TOKEN: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("FIGMA_ACCESS_TOKEN"),
    )

    model_config = SettingsConfigDict(
        env_prefix="MCP_",
        case_sensitive=False,
        env_file=".env",
        extra="ignore",
    )

settings = Settings()

# determinism for fallback
random.seed(42)
try:
    import numpy as _np  # optional
    _np.random.seed(42)
except Exception:
    pass
