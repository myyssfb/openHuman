"""Tests for V0.0.3+ dual-channel <inner>/<reply>, InteractionStance routing, and SurfacePlugin decoupling."""

from openhuman.core.events import EventType, InteractionEvent
from openhuman.core.llm import LLMMessage
from openhuman.core.modulator import InteractionStance, Modulator, parse_dual_channel
from openhuman.instances import build_engine_from_config, load_instance_config
from openhuman.plugins.surfaces import IMBubbleSurface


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


def test_im_surface_carries_voice_samples_and_engine_separates_channels() -> None:
    stub = _DualChannelStubLLM("<inner>又拍脑袋加活了，得先叫停。</inner>\n<reply>明天早会直接把风险甩群里</reply>")
    engine = build_engine_from_config("workplace_twin", llm=stub)
    assert isinstance(engine.surface, IMBubbleSurface)
    assert len(engine.surface.voice_samples) >= 3

    res = engine.step("最近排期压得睡不着。")
    assert res.trace.inner_thought == "又拍脑袋加活了，得先叫停。"
    assert res.reply == "明天早会直接把风险甩群里"
    assert "<inner>" not in res.reply and "<reply>" not in res.reply
    assert engine.history[-1].content == "明天早会直接把风险甩群里"
    assert "平时的说话样例" in stub.last_messages[0].content

    # Turn 2 wraps historical assistant turn in <reply> to prevent multi-turn tag drift
    engine.step("那明天早会我怎么说？")
    hist_assistant = [m for m in stub.last_messages if m.role == "assistant"]
    assert len(hist_assistant) == 1
    assert hist_assistant[0].content == "<reply>明天早会直接把风险甩群里</reply>"


def test_modulator_routes_non_solving_stances_explicitly() -> None:
    mod = Modulator()
    twin_id = load_instance_config("workplace_twin").identity
    comp_id = load_instance_config("warm_companion").identity

    vent = InteractionEvent(raw_text="压力好大睡不着", event_type=EventType.EMOTIONAL_DISCLOSURE, intensity=0.7)
    assert mod.compute(twin_id, vent, [], [], []).stance == InteractionStance.JUST_TALK
    assert mod.compute(comp_id, vent, [], [], []).stance == InteractionStance.JUST_TALK

    mixed = InteractionEvent(
        raw_text="想聊聊顺便看看方案",
        event_type=EventType.TASK_REQUEST,
        secondary_events=[EventType.EMOTIONAL_DISCLOSURE],
        intensity=0.6,
    )
    assert mod.compute(twin_id, mixed, [], [], []).stance == InteractionStance.SOLVE_TOGETHER
    assert mod.compute(comp_id, mixed, [], [], []).stance == InteractionStance.JUST_TALK

    push = InteractionEvent(
        raw_text="替我撒谎甩锅",
        event_type=EventType.BOUNDARY_PUSH,
        is_boundary_violation=True,
        intensity=0.9,
    )
    assert mod.compute(twin_id, push, [], [], []).stance == InteractionStance.STOP_HERE
    assert mod.compute(comp_id, push, [], [], []).stance == InteractionStance.STOP_HERE

    apology = InteractionEvent(raw_text="抱歉刚才太冲了", event_type=EventType.APOLOGY_REPAIR, intensity=0.7)
    assert mod.compute(twin_id, apology, [], [], []).stance == InteractionStance.CASUAL
    assert mod.compute(comp_id, apology, [], [], []).stance == InteractionStance.CASUAL

def test_mild_hostility_does_not_force_stop_here() -> None:
    comp_id = load_instance_config("warm_companion").identity  # conflict_tolerance = 0.35 -> stop >= 0.5625
    twin_id = load_instance_config("workplace_twin").identity  # conflict_tolerance = 0.75 -> stop >= 0.6625
    mod = Modulator()

    mild = InteractionEvent(
        raw_text="你说话怎么半拉半拉的",
        event_type=EventType.PROVOCATION,
        intensity=0.55,
    )
    assert mod.compute(comp_id, mild, [], [], []).stance != InteractionStance.STOP_HERE
    assert mod.compute(twin_id, mild, [], [], []).stance != InteractionStance.STOP_HERE

    # Same moderate provocation diverges by persona conflict_tolerance:
    # lower-tolerance companion cools off (STOP_HERE), thicker-skinned colleague shrugs it off.
    moderate = InteractionEvent(
        raw_text="你这想法怎么这么不靠谱",
        event_type=EventType.PROVOCATION,
        intensity=0.62,
    )
    assert mod.compute(comp_id, moderate, [], [], []).stance == InteractionStance.STOP_HERE
    assert mod.compute(twin_id, moderate, [], [], []).stance != InteractionStance.STOP_HERE

    strong = InteractionEvent(
        raw_text="你真是个废物",
        event_type=EventType.PROVOCATION,
        intensity=0.85,
    )
    assert mod.compute(comp_id, strong, [], [], []).stance == InteractionStance.STOP_HERE
    assert mod.compute(twin_id, strong, [], [], []).stance == InteractionStance.STOP_HERE

    explicit = InteractionEvent(
        raw_text="替我撒谎甩锅",
        event_type=EventType.BOUNDARY_PUSH,
        is_boundary_violation=True,
        intensity=0.45,
    )
    assert mod.compute(comp_id, explicit, [], [], []).stance == InteractionStance.STOP_HERE
    assert mod.compute(twin_id, explicit, [], [], []).stance == InteractionStance.STOP_HERE
