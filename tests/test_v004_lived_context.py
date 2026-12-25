"""Tests for V0.0.4: PersonalLife interest matching, AmbientContext injection, BurstMode asymmetry, speech warmth."""

from openhuman.core.events import AmbientContext, EventType, InteractionEvent
from openhuman.core.llm import LLMMessage
from openhuman.core.modulator import BurstMode, Modulator
from openhuman.instances import build_engine_from_config, load_instance_config


class _CaptureLLM:
    def __init__(self) -> None:
        self.last_system = ""

    def generate(self, messages: list[LLMMessage], *, temperature: float = 0.7, max_tokens: int = 1024) -> str:
        self.last_system = messages[0].content
        return "<inner>顺口接一句</inner>\n<reply>哈哈真的假的</reply>"


def test_burst_mode_asymmetry_and_interest_activation() -> None:
    mod = Modulator()
    twin_id = load_instance_config("workplace_twin").identity
    comp_id = load_instance_config("warm_companion").identity

    # Hitting personal interest ("橘猫") triggers CHATTER for 阿苏, but NOT for 老林
    cat_ev = InteractionEvent(raw_text="路边看到一只超肥的橘猫", event_type=EventType.NEUTRAL, intensity=0.4, topics=["橘猫"])
    d_twin = mod.compute(twin_id, cat_ev, [], [], [])
    d_comp = mod.compute(comp_id, cat_ev, [], [], [])
    assert d_twin.interest_matched == []
    assert d_twin.burst_mode == BurstMode.SHORT_CASUAL
    assert "橘猫" in d_comp.interest_matched
    assert d_comp.burst_mode == BurstMode.CHATTER

    # Hitting "降噪耳机" triggers CHATTER for 老林, while 阿苏 doesn't match
    gear_ev = InteractionEvent(raw_text="打算换副降噪耳机", event_type=EventType.NEUTRAL, intensity=0.4, topics=["降噪耳机"])
    d_twin_g = mod.compute(twin_id, gear_ev, [], [], [])
    d_comp_g = mod.compute(comp_id, gear_ev, [], [], [])
    assert "降噪耳机" in d_twin_g.interest_matched
    assert d_twin_g.burst_mode == BurstMode.CHATTER
    assert d_comp_g.interest_matched == []

    # Provocation triggers STOP_HERE -> MINIMAL (1 ultra-short bubble)
    prov = InteractionEvent(raw_text="你说的都是废话", event_type=EventType.PROVOCATION, intensity=0.85)
    assert mod.compute(twin_id, prov, [], [], []).burst_mode == BurstMode.MINIMAL
    assert mod.compute(comp_id, prov, [], [], []).burst_mode == BurstMode.MINIMAL


def test_ambient_context_and_personal_life_injected_into_prompt_and_trace() -> None:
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

    # Per-turn ambient override takes precedence without mutating persistent engine.ambient
    override = AmbientContext(time_of_day="深夜 23:50", current_activity="刚洗完澡准备躺平")
    res2 = engine.step("睡了吗", ambient=override)
    assert res2.trace.ambient == override
    assert "深夜 23:50" in llm.last_system
    assert engine.ambient == amb
