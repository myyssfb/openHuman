"""Tests for V0.0.3 architecture: dual-channel <inner>/<reply> parsing, voice samples, and clean history."""

from openhuman.core.llm import LLMMessage
from openhuman.core.modulator import parse_dual_channel
from openhuman.instances import build_engine_from_config, load_instance_config


class _DualChannelStubLLM:
    def __init__(self, raw: str) -> None:
        self.raw = raw
        self.last_messages: list[LLMMessage] = []

    def generate(self, messages: list[LLMMessage], *, temperature: float = 0.7, max_tokens: int = 1024) -> str:
        self.last_messages = messages
        return self.raw


def test_parse_dual_channel_handles_standard_partial_and_untagged() -> None:
    inner, reply = parse_dual_channel("<inner>他这会儿肯定急坏了</inner>\n<reply>先别慌，喘口气。</reply>")
    assert inner == "他这会儿肯定急坏了"
    assert reply == "先别慌，喘口气。"

    inner2, reply2 = parse_dual_channel("<inner>懒得废话</inner>\n行，那就这样。")
    assert inner2 == "懒得废话"
    assert reply2 == "行，那就这样。"

    inner3, reply3 = parse_dual_channel("直接发出来的纯文本回复")
    assert inner3 == ""
    assert reply3 == "直接发出来的纯文本回复"


def test_instances_define_positive_voice_samples_and_engine_separates_channels() -> None:
    twin_cfg = load_instance_config("workplace_twin")
    comp_cfg = load_instance_config("warm_companion")
    assert len(twin_cfg.identity.expression_style.voice_samples) >= 3
    assert len(comp_cfg.identity.expression_style.voice_samples) >= 3

    stub = _DualChannelStubLLM("<inner>又拍脑袋加活了，得先叫停。</inner>\n<reply>明天早会直接把风险甩群里。</reply>")
    engine = build_engine_from_config("workplace_twin", llm=stub)
    res = engine.step("最近排期压得睡不着。")

    assert res.trace.inner_thought == "又拍脑袋加活了，得先叫停。"
    assert res.reply == "明天早会直接把风险甩群里。"
    assert "<inner>" not in res.reply and "<reply>" not in res.reply
    # Conversation history must store only clean spoken reply, never leaking <inner>
    assert engine.history[-1].content == "明天早会直接把风险甩群里。"
    # System prompt must include positive voice samples
    assert "<inner>" in stub.last_messages[0].content
    assert "你平时真实的反应与说话方式" in stub.last_messages[0].content

    # On Turn 2, historical assistant turn passed to LLM is wrapped in <reply> to prevent multi-turn tag drift
    engine.step("那明天早会我怎么说？")
    hist_assistant = [m for m in stub.last_messages if m.role == "assistant"]
    assert len(hist_assistant) == 1
    assert hist_assistant[0].content == "<reply>明天早会直接把风险甩群里。</reply>"
