"""Tests for V0.0.4+ lived context: IMBubbleSurface interest matching, AmbientContext, and Engagement asymmetry."""

from openhuman.core.events import AmbientContext, EventType, InteractionEvent
from openhuman.core.llm import LLMMessage
from openhuman.core.modulator import EngagementLevel, Modulator
from openhuman.instances import build_engine_from_config


class _CaptureLLM:
    def __init__(self) -> None:
        self.last_system = ""

    def generate(self, messages: list[LLMMessage], *, temperature: float = 0.7, max_tokens: int = 1024) -> str:
        self.last_system = messages[0].content
        return "<inner>顺口接一句</inner>\n<reply>哈哈真的假的</reply>"


def test_engagement_asymmetry_and_surface_interest_activation() -> None:
    mod = Modulator()
    twin = build_engine_from_config("workplace_twin")
    comp = build_engine_from_config("warm_companion")

    cat_ev = InteractionEvent(raw_text="路边看到一只超肥的橘猫", event_type=EventType.NEUTRAL, intensity=0.4, topics=["橘猫"])
    twin_hits = twin.surface.evaluate_interest(cat_ev)
    comp_hits = comp.surface.evaluate_interest(cat_ev)
    assert twin_hits == []
    assert "橘猫" in comp_hits

    d_twin = mod.compute(twin.identity, cat_ev, [], [], [], interest_matched=twin_hits)
    d_comp = mod.compute(comp.identity, cat_ev, [], [], [], interest_matched=comp_hits)
    assert d_twin.engagement == EngagementLevel.MEDIUM
    assert d_comp.engagement == EngagementLevel.HIGH

    gear_ev = InteractionEvent(raw_text="打算换副降噪耳机", event_type=EventType.NEUTRAL, intensity=0.4, topics=["降噪耳机"])
    assert "降噪耳机" in twin.surface.evaluate_interest(gear_ev)
    assert comp.surface.evaluate_interest(gear_ev) == []

    prov = InteractionEvent(raw_text="你说的都是废话", event_type=EventType.PROVOCATION, intensity=0.85)
    assert mod.compute(twin.identity, prov, [], [], []).engagement == EngagementLevel.LOW
    assert mod.compute(comp.identity, prov, [], [], []).engagement == EngagementLevel.LOW


def test_ambient_context_and_im_surface_injected_into_prompt_and_trace() -> None:
    llm = _CaptureLLM()
    engine = build_engine_from_config("warm_companion", llm=llm)
    amb = AmbientContext(
        time_of_day="周六下午 15:20",
        current_activity="刚吃完面窝在沙发追剧",
        environment="外面在下小雨",
        recent_self_events=["刚刷到一只碰瓷的胖橘猫视频"],
    )
    engine.set_ambient(amb)
    res = engine.step("在干嘛呢")

    assert res.trace.ambient == amb
    assert "周六下午 15:20" in llm.last_system
    assert "刚吃完面窝在沙发追剧" in llm.last_system
    assert "刚刷到一只碰瓷的胖橘猫视频" in llm.last_system
    assert "菜市场买菜" in llm.last_system
    assert "常用松弛语气词" in llm.last_system

    override = AmbientContext(time_of_day="深夜 23:50", current_activity="刚洗完澡准备躺平")
    res2 = engine.step("睡了吗", ambient=override)
    assert res2.trace.ambient == override
    assert "深夜 23:50" in llm.last_system
    assert engine.ambient == amb
