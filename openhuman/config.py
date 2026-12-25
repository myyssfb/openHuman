"""Zero-dependency .env loader and runtime configuration for openHuman."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel


def load_dotenv(path: str | Path = ".env") -> dict[str, str]:
    """Load KEY=VALUE pairs from a .env file into os.environ without overriding existing env vars."""
    env_path = Path(path)
    loaded: dict[str, str] = {}
    if not env_path.is_file():
        return loaded

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            loaded[key] = val
            os.environ.setdefault(key, val)
    return loaded


class RuntimeSettings(BaseModel):
    """Resolved live gateway settings (env vars override .env)."""

    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    classifier_model: str = ""
    embed_api_key: str = ""
    embed_base_url: str = ""
    embed_model: str = ""
    max_tokens: int = 1024
    temperature: float = 0.7

    @classmethod
    def from_env(cls, dotenv_path: str | Path = ".env") -> RuntimeSettings:
        load_dotenv(dotenv_path)
        api_key = os.getenv("OPENHUMAN_API_KEY", "").strip()
        base_url = os.getenv("OPENHUMAN_BASE_URL", "https://api.openai.com/v1").strip()
        model = os.getenv("OPENHUMAN_MODEL", "gpt-4o-mini").strip()
        classifier_model = os.getenv("OPENHUMAN_CLASSIFIER_MODEL", "").strip() or model
        embed_api_key = os.getenv("OPENHUMAN_EMBED_API_KEY", "").strip() or api_key
        embed_base_url = os.getenv("OPENHUMAN_EMBED_BASE_URL", "").strip() or base_url
        embed_model = os.getenv("OPENHUMAN_EMBED_MODEL", "").strip()
        max_tokens = int(os.getenv("OPENHUMAN_MAX_TOKENS", "1024"))
        temperature = float(os.getenv("OPENHUMAN_TEMPERATURE", "0.7"))
        return cls(
            api_key=api_key,
            base_url=base_url,
            model=model,
            classifier_model=classifier_model,
            embed_api_key=embed_api_key,
            embed_base_url=embed_base_url,
            embed_model=embed_model,
            max_tokens=max_tokens,
            temperature=temperature,
        )
