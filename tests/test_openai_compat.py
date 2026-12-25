"""Tests for OpenAICompatibleLLM adapter using httpx.MockTransport (no network needed)."""

import json

import httpx

from openhuman.core.llm import LLMMessage
from openhuman.plugins.llm import OpenAICompatibleLLM


def test_openai_compatible_llm_payload_and_parsing() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "  实事求是的回复  "}}]},
        )

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        llm = OpenAICompatibleLLM(
            api_key="test-key",
            base_url="https://api.example.com/v1/",
            model="deepseek-chat",
            client=client,
        )
        reply = llm.generate(
            [
                LLMMessage(role="system", content="You are concise."),
                LLMMessage(role="user", content="Hello"),
            ],
            temperature=0.3,
            max_tokens=128,
        )

    assert reply == "实事求是的回复"
    assert captured["url"] == "https://api.example.com/v1/chat/completions"
    assert captured["auth"] == "Bearer test-key"
    assert captured["body"]["model"] == "deepseek-chat"
    assert captured["body"]["temperature"] == 0.3
    assert len(captured["body"]["messages"]) == 2
