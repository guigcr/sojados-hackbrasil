import re
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
KEYWORDS = re.compile(
    r"soja|soy|farelo|meal|cbot|chicago|wasde|conab|usda|safra|colheita|"
    r"plantio|crush|esmagamento|biodiesel|paranagu|mato grosso|cosecha|rosario",
    re.I,
)
THEMES = {
    "clima_brasil": "seca chuva soja Brasil Mato Grosso Paraná",
    "clima_argentina": "drought rain soybean Argentina Rosario",
    "oferta_eua": "USDA WASDE Crop Progress soybean supply stocks",
    "demanda_china": "China soybean imports demand",
    "politica_comercial": "soybean tariffs trade policy China United States",
    "cambio_brl": "soja dólar real câmbio Paranaguá",
    "biodiesel_oleo": "biodiesel soybean oil meal crush",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SOJA_", extra="forbid")
    data_dir: Path = ROOT / "data"
    database_url: SecretStr = SecretStr("sqlite:///" + str(ROOT / "data/soja-v2.db"))
    feeds_file: Path = ROOT / "feeds.yaml"
    embed_model: str = "intfloat/multilingual-e5-small"
    embed_revision: str | None = None
    embed_backend: Literal["dense", "lexical"] = "lexical"
    chunk_size: int = Field(default=220, ge=10)
    chunk_overlap: int = Field(default=40, ge=0)
    timeout: float = Field(default=20, gt=0)
    attempts: int = Field(default=3, ge=1, le=8)
    backoff: float = Field(default=1, ge=0)
    domain_interval: float = Field(default=2, ge=0)
    max_bytes: int = Field(default=5_000_000, ge=1024)
    user_agent: str = "SojaRAG/0.2 (research collector)"
    robots_ttl: float = Field(default=3600, gt=0)
    llm_model: str = "claude-sonnet-5-5"
    llm_cutoff: str = "unspecified"
    llm_max_tokens: int = Field(default=1000, ge=100, le=10000)
    max_llm_calls: int = Field(default=100, ge=0)
    max_documents_per_feed: int = Field(default=50, ge=1, le=10000)
    seed: int = 42

    @model_validator(mode="after")
    def validate_settings(self) -> "Settings":
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        if not self.database_url.get_secret_value().startswith(
            ("sqlite:///", "postgresql+psycopg://")
        ):
            raise ValueError("Use sqlite:/// or postgresql+psycopg://")
        return self
