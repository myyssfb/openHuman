"""OpenAI-compatible LLM & Embedding adapters using httpx (OpenAI, DeepSeek, Ollama, vLLM, etc.)."""

from __future__ import annotations

import httpx

from openhuman.core.llm import LLMMessage


class OpenAICompatibleLLM:
    """Lightweight provider-agnostic chat completion client."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 45.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._client = client

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [m.model_dump() for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if self._client is not None:
            resp = self._client.post(url, headers=headers, json=payload, timeout=self.timeout_seconds)
        else:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, headers=headers, json=payload)

        resp.raise_for_status()
        data = resp.json()
        message = data["choices"][0]["message"]
        content = message.get("content")
        if content is None:
            return ""
        if isinstance(content, list):
            parts = [str(part.get("text", "")) for part in content if isinstance(part, dict)]
            return "".join(parts).strip()
        return str(content).strip()


class OpenAICompatibleEmbedder:
    """Lightweight provider-agnostic embedding client implementing Embedder protocol."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        dimensions: int | None = None,
        timeout_seconds: float = 20.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.dimensions = dimensions
        self.timeout_seconds = timeout_seconds
        self._client = client

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        url = f"{self.base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict = {
            "model": self.model,
            "input": texts if len(texts) > 1 else texts[0],
        }
        if self.dimensions is not None:
            payload["dimensions"] = self.dimensions

        if self._client is not None:
            resp = self._client.post(url, headers=headers, json=payload, timeout=self.timeout_seconds)
        else:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, headers=headers, json=payload)

        resp.raise_for_status()
        rows = resp.json()["data"]
        rows.sort(key=lambda item: item.get("index", 0))
        return [[float(x) for x in item["embedding"]] for item in rows]
