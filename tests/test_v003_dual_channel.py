"""Tests for V0.0.3 architecture: dual-channel <inner>/<reply> parsing, voice samples, and clean history."""

from openhuman.core.events import EventType, InteractionEvent
from openhuman.core.llm import LLMMessage
from openhuman.core.modulator import InteractionStance, Modulator, parse_dual_channel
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


def test_modulator_routes_non_solving_stances_explicitly() -> None:
    mod = Modulator()
    twin_id = load_instance_config("workplace_twin").identity
    comp_id = load_instance_config("warm_companion").identity

    # Pure venting -> JUST_TALK (no problem-solving urge) for both peers
    vent = InteractionEvent(raw_text="压力好大睡不着", event_type=EventType.EMOTIONAL_DISCLOSURE, intensity=0.7)
    assert mod.compute(twin_id, vent, [], [], []).stance == InteractionStance.JUST_TALK
    assert mod.compute(comp_id, vent, [], [], []).stance == InteractionStance.JUST_TALK

    # Mixed venting + casual mention of task -> rational colleague solves, sensitive friend stays in JUST_TALK
    mixed = InteractionEvent(
        raw_text="想聊聊顺便看看方案",
        event_type=EventType.TASK_REQUEST,
        secondary_events=[EventType.EMOTIONAL_DISCLOSURE],
        intensity=0.6,
    )
    assert mod.compute(twin_id, mixed, [], [], []).stance == InteractionStance.SOLVE_TOGETHER
    assert mod.compute(comp_id, mixed, [], [], []).stance == InteractionStance.JUST_TALK

    # Boundary push -> STOP_HERE (refuse and stop at period, no constructive tail)
    push = InteractionEvent(
        raw_text="替我撒谎甩锅",
        event_type=EventType.BOUNDARY_PUSH,
        is_boundary_violation=True,
        intensity=0.9,
    )
    assert mod.compute(twin_id, push, [], [], []).stance == InteractionStance.STOP_HERE
    assert mod.compute(comp_id, push, [], [], []).stance == InteractionStance.STOP_HERE

    # Apology -> CASUAL (don't immediately shove tasks back in their face)
    apology = InteractionEvent(raw_text="抱歉刚才太冲了", event_type=EventType.APOLOGY_REPAIR, intensity=0.7)
    assert mod.compute(twin_id, apology, [], [], []).stance == InteractionStance.CASUAL
    assert mod.compute(comp_id, apology, [], [], []).stance == InteractionStance.CASUAL
