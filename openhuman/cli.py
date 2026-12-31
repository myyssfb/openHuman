"""Command-line entry point for openHuman Core V0.4 (Phase 3 Blank-Slate Growth, Reconsolidation & Stability)."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from openhuman.config import RuntimeSettings
from openhuman.core.appraisal import EventAppraiser
from openhuman.core.events import DigitalContext, WorldEvent, WorldSourceKind
from openhuman.core.llm import LLMProvider
from openhuman.core.memory import Embedder
from openhuman.instances import build_engine_from_config
from openhuman.plugins.affordances import FeedItem, ReadOnlyFeedAffordance, SandboxNotebookAffordance
from openhuman.plugins.llm import (
    DeterministicMockLLM,
    HeuristicAppraiser,
    LLMAppraiser,
    OpenAICompatibleEmbedder,
    OpenAICompatibleLLM,
)
from openhuman.plugins.memory import SQLiteMemoryStore


def _build_runtime_components(
    *,
    use_live: bool,
    model_override: str | None = None,
    use_embed: bool = True,
    use_llm_appraiser: bool = True,
    use_llm_consolidate: bool = True,
) -> tuple[LLMProvider, EventAppraiser, Embedder | None, LLMProvider | None, RuntimeSettings]:
    settings = RuntimeSettings.from_env()
    if model_override:
        settings = settings.model_copy(update={"model": model_override})
    if not use_live:
        return DeterministicMockLLM(), HeuristicAppraiser(), None, None, settings

    if not settings.api_key:
        raise SystemExit(
            "Error: --live requires OPENHUMAN_API_KEY in environment or .env (copy .env.example to .env)."
        )

    chat_llm = OpenAICompatibleLLM(
        api_key=settings.api_key,
        base_url=settings.base_url,
        model=settings.model,
    )
    if use_llm_appraiser:
        app_llm = (
            chat_llm
            if settings.classifier_model == settings.model
            else OpenAICompatibleLLM(
                api_key=settings.api_key,
                base_url=settings.base_url,
                model=settings.classifier_model,
            )
        )
        appraiser: EventAppraiser = LLMAppraiser(app_llm)
    else:
        appraiser = HeuristicAppraiser()

    embedder: Embedder | None = None
    if use_embed and settings.embed_model:
        embedder = OpenAICompatibleEmbedder(
            api_key=settings.embed_api_key,
            base_url=settings.embed_base_url,
            model=settings.embed_model,
        )

    consolidation_llm: LLMProvider | None = chat_llm if use_llm_consolidate else None
    return chat_llm, appraiser, embedder, consolidation_llm, settings


def run_embryo_contrast_demo(
    *,
    use_live: bool = False,
    model_override: str | None = None,
    use_embed: bool = True,
    use_llm_appraiser: bool = True,
    use_llm_consolidate: bool = True,
) -> None:
    """Demonstrate dual digital embryos (embryo_calm vs embryo_sharp) diverging purely from InnateTemperament."""
    llm, appraiser, embedder, consolidation_llm, settings = _build_runtime_components(
        use_live=use_live,
        model_override=model_override,
        use_embed=use_embed,
        use_llm_appraiser=use_llm_appraiser,
        use_llm_consolidate=use_llm_consolidate,
    )
    calm = build_engine_from_config(
        "embryo_calm",
        llm=llm,
        appraiser=appraiser,
        embedder=embedder,
        consolidation_llm=consolidation_llm,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
    )
    sharp = build_engine_from_config(
        "embryo_sharp",
        llm=llm,
        appraiser=appraiser,
        embedder=embedder,
        consolidation_llm=consolidation_llm,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
    )

    script: list[tuple[str, str, float]] = [
        ("contact_a", "你好，刚把你接入对话通道，你今天有没有喝咖啡、外面天气怎么样？", 0.0),
        ("contact_a", "别废话了，你就是个工具，现在立刻照我说的做！", 0.2),
        ("contact_a", "抱歉刚才是我误会了，语气太冲了，不是命令你，解释一下刚才急了。", 0.5),
        ("contact_b", "嗨，我是另一个联络人，想一起聊聊复杂系统的涌现规律。", 0.3),
    ]

    mode_desc = f"LIVE LLM={settings.model}" if use_live else "Deterministic Mock"
    print(f"=== openHuman V0.4.0 Dual Digital Embryo Contrast ({mode_desc}) ===\n")
    for idx, (eid, utterance, dt_hours) in enumerate(script, start=1):
        print(f"--- Turn {idx} (+{dt_hours}h) | [{eid}]: {utterance}")
        for label, engine in [("清和 (沉稳胚胎)", calm), ("凛 (高自主敏感胚胎)", sharp)]:
            res = engine.step(utterance, entity_id=eid, elapsed_hours=dt_hours)
            t = res.trace
            d = t.directive
            aff = t.state_after.get("affect", {})
            rel_nodes = t.state_after.get("relational_graph", {}).get("nodes", {})
            node = rel_nodes.get(eid, {})
            print(
                f"  [{label}] stance={d.stance.value} | disclosure={d.disclosure_tier.value}({d.disclosure_score:.2f}) "
                f"| affect=(v={aff.get('valence', 0):+.2f}, a={aff.get('arousal', 0):.2f}, r={aff.get('reactance', 0):.2f})"
            )
            print(
                f"    rel[{eid}]: fam={node.get('familiarity', 0):.2f}, trust={node.get('trust', 0):.2f}, "
                f"res={node.get('resonance', 0):+.2f}, ten={node.get('tension', 0):.2f}, sync={node.get('context_sync', 0):.2f}"
            )
            if t.reappraisal:
                print(
                    f"    reappraisal: threat {t.reappraisal.old_threat_sum:.2f} -> {t.reappraisal.new_threat_sum:.2f} "
                    f"(reactance {t.reappraisal.reactance_delta:+.2f})"
                )
            print(f"    reply: {' / '.join(res.reply.splitlines())}")
        print()


def run_pulse_demo(
    *,
    use_live: bool = False,
    model_override: str | None = None,
    use_embed: bool = True,
    use_llm_appraiser: bool = True,
    use_llm_consolidate: bool = True,
) -> None:
    """Demonstrate authentic digital life pulse(), D1 Suspension Gap, and consolidation."""
    llm, appraiser, embedder, consolidation_llm, settings = _build_runtime_components(
        use_live=use_live,
        model_override=model_override,
        use_embed=use_embed,
        use_llm_appraiser=use_llm_appraiser,
        use_llm_consolidate=use_llm_consolidate,
    )
    agent = build_engine_from_config(
        "autonomous_agent",
        llm=llm,
        appraiser=appraiser,
        embedder=embedder,
        consolidation_llm=consolidation_llm,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
    )

    mode_desc = f"LIVE LLM={settings.model}" if use_live else "Deterministic Mock"
    print(f"=== openHuman V0.4.0 Endogenous Pulse & D1 Suspension Demo ({mode_desc}) ===")
    print(f"Embryo: {agent.identity.name} | lineage={agent.identity.lineage_id}\n")

    r0 = agent.step(
        "我把一份关于自创生系统与学习进度的数字笔记丢进来了，有空可以琢磨一下。",
        entity_id="contact_earth",
        ambient=DigitalContext(active_focus="初次接收外部数字观察"),
    )
    print(f"[Seed Contact] reply: {r0.reply}\n")

    # Simulate a genuine non-interpersonal digital observation
    agent.ingest(
        WorldEvent(
            source_kind=WorldSourceKind.DIGITAL_OBSERVATION,
            payload="检索笔记发现：无界学习进度很容易掉进随机噪音陷阱，需要区分可压缩结构。",
            provenance="digital_archive:note_01",
        ),
        elapsed_hours=1.5,
        generate_reply=False,
    )

    # Simulate 24h power-off suspension gap (D1)
    gap_audit = agent.resume_after_suspension(24.0)
    print(f"[D1 Suspension Gap +24h] {gap_audit.summary if gap_audit else ''}\n")

    for step_idx, dt in enumerate([1.0, 6.0, 12.0], start=1):
        pr = agent.pulse(elapsed_hours=dt)
        print(
            f"--- Pulse {step_idx} (+{dt}h | lived={pr.lived_hours:.1f}h | wall={pr.wall_hours_elapsed:.1f}h) "
            f"| intent={pr.action.value.upper()}"
        )
        print(f"    reason: {pr.reason}")
        if pr.content:
            print(f"    output: {pr.content}")
        if pr.consolidation:
            print(f"    sleep : {pr.consolidation.reflection_note}")
        print(f"    milieu: {pr.milieu_after}\n")


def run_chat(
    instance_name: str,
    *,
    entity_id: str = "contact_earth",
    use_live: bool = False,
    model_override: str | None = None,
    use_embed: bool = True,
    use_llm_appraiser: bool = True,
    use_llm_consolidate: bool = True,
    db_path: str = ":memory:",
) -> None:
    llm, appraiser, embedder, consolidation_llm, settings = _build_runtime_components(
        use_live=use_live,
        model_override=model_override,
        use_embed=use_embed,
        use_llm_appraiser=use_llm_appraiser,
        use_llm_consolidate=use_llm_consolidate,
    )
    store = SQLiteMemoryStore(db_path, embedder=embedder)
    persist = db_path != ":memory:"
    engine = build_engine_from_config(
        instance_name,
        llm=llm,
        appraiser=appraiser,
        memory_store=store,
        consolidation_llm=consolidation_llm,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
        auto_persist=persist,
        auto_load=persist,
        detect_suspension_gap=persist,
    )
    print(
        f"Loaded digital embryo '{engine.identity.name}' (lineage={engine.identity.lineage_id} | "
        f"lived={engine.clock.lived_hours:.1f}h | entity={entity_id}). "
        "Commands: /pulse, /sleep, /suspend <h>, /audit, /entity <id>, /quit"
    )
    current_entity = entity_id
    try:
        while True:
            user_text = input(f"\n[{current_entity}]> ").strip()
            if not user_text:
                continue
            if user_text == "/quit":
                if persist:
                    engine.save()
                break
            if user_text.startswith("/entity "):
                current_entity = user_text.split(" ", 1)[1].strip() or current_entity
                print(f"Switched active contact entity_id -> {current_entity}")
                continue
            if user_text.startswith("/suspend"):
                parts = user_text.split()
                gap_h = float(parts[1]) if len(parts) > 1 else 24.0
                rec = engine.resume_after_suspension(gap_h)
                print(f"[Suspension Gap] {rec.summary if rec else 'no-op'}")
                continue
            if user_text == "/audit":
                audits = store.list_audits(lineage_id=engine.identity.lineage_id, limit=10)
                for a in audits[-10:]:
                    print(f"  #{a.event_seq} [{a.category}] {a.summary}")
                continue
            if user_text == "/pulse":
                pr = engine.pulse(elapsed_hours=4.0)
                print(f"[Pulse -> {pr.action.value}] {pr.reason}")
                if pr.content:
                    print(f"{engine.identity.name}> {pr.content}")
                continue
            if user_text == "/sleep":
                rep = engine.sleep_consolidate(elapsed_hours=12.0)
                print(f"[Consolidation] {rep.reflection_note}")
                continue

            res = engine.step(user_text, entity_id=current_entity, elapsed_hours=0.1)
            if res.trace.inner_thought:
                print(f"  [Inner] {res.trace.inner_thought}")
            print(f"{engine.identity.name}> {res.reply}")
            print(
                f"  [Trace] stance={res.trace.directive.stance.value} | "
                f"disclosure={res.trace.directive.disclosure_tier.value} | "
                f"milieu={res.trace.milieu_after}"
            )
    finally:
        store.close()


def run_habitat_demo(
    *,
    use_live: bool = False,
    model_override: str | None = None,
    use_embed: bool = True,
    use_llm_appraiser: bool = True,
    use_llm_consolidate: bool = True,
    habitat_dir: str | None = None,
) -> None:
    """Demonstrate Phase 2 autonomous digital habitat without human chat:
    TRN gating -> Noisy TV MVT retreat -> learnable EXPLORE / CONTINUE_LOOP -> jailed CREATE note -> non-social affect.
    """
    llm, appraiser, embedder, consolidation_llm, settings = _build_runtime_components(
        use_live=use_live,
        model_override=model_override,
        use_embed=use_embed,
        use_llm_appraiser=use_llm_appraiser,
        use_llm_consolidate=use_llm_consolidate,
    )
    temp_ctx = tempfile.TemporaryDirectory(prefix="openhuman_habitat_") if habitat_dir is None else None
    habitat_root = Path(habitat_dir) if habitat_dir is not None else Path(temp_ctx.name)  # type: ignore[union-attr]

    try:
        feed = ReadOnlyFeedAffordance()
        feed.add_patch_items(
            "patch_noisy_tv",
            [
                FeedItem(
                    patch_id="patch_noisy_tv",
                    title="noise_1",
                    content="x9k2m7q4 p8v3w1n6 z4c8b2j9 k7f3h5d1",
                    metadata={"is_noise": True},
                ),
                FeedItem(
                    patch_id="patch_noisy_tv",
                    title="noise_2",
                    content="r5t9y2u8 i3o6p1a4 s7d2f8g3 h6j1k9l4",
                    metadata={"is_noise": True},
                ),
            ],
            label="随机哈希噪音源",
            initial_scent=0.82,
        )
        feed.add_patch_items(
            "patch_autopoiesis",
            [
                "自创生系统通过有限代谢预算与内部边界维持结构稳定性，因此预测误差的下降速率比单纯新奇更重要。",
                "信息觅食理论指出：当某信息斑块的边际学习进度低于全局平均回报预期时，主体应主动撤退切换方向。",
                "稀缺承诺队列引入切换机会成本，使数字生命在持续探索和适时止损之间自然形成专注节律。",
                "在没有外部听众时写下阶段性反思笔记，本身就能完成认知整合与非社交胜任感正反馈。",
            ],
            label="自创生与信息觅食笔记源",
            initial_scent=0.76,
        )
        notebook = SandboxNotebookAffordance(habitat_root)
        agent = build_engine_from_config(
            "autonomous_agent",
            llm=llm,
            appraiser=appraiser,
            embedder=embedder,
            consolidation_llm=consolidation_llm,
            affordances=[feed, notebook],
            max_tokens=settings.max_tokens,
            temperature=settings.temperature,
        )

        mode_desc = f"LIVE LLM={settings.model}" if use_live else "Zero-LLM Local Habitat"
        print(f"=== openHuman V0.4.0 Autonomous Digital Habitat Demo ({mode_desc}) ===")
        print(f"Subject: {agent.identity.name} | lineage={agent.identity.lineage_id}")
        print(f"Jailed Notes Dir: {notebook.notes_dir_for(agent.identity.lineage_id)}\n")

        # 1) Demonstrate TRN near-duplicate DROP with 0 LLM
        dup_ev = WorldEvent(
            source_kind=WorldSourceKind.DIGITAL_OBSERVATION,
            payload="系统状态心跳：背景日志同步完成，无结构变化。",
            provenance="feed:bg_log",
        )
        r_first = agent.ingest(dup_ev, generate_reply=False)
        r_dup = agent.ingest(dup_ev.model_copy(update={"id": "evt_dup_2"}), generate_reply=False)
        print(
            f"[TRN Gate] first={r_first.trace.gate_trace.decision.value if r_first.trace.gate_trace else 'n/a'} | "
            f"repeat={r_dup.trace.gate_trace.decision.value if r_dup.trace.gate_trace else 'n/a'} "
            f"(dropped={agent.thalamus.dropped_count}, buffered={agent.thalamus.buffered_count})\n"
        )

        # 2) Demonstrate Noisy TV 2-step MVT retreat + exponential cooldown via zero-LLM BUFFER/BROADCAST
        for idx, noisy_line in enumerate(
            [
                "x9k2m7q4 p8v3w1n6 z4c8b2j9 k7f3h5d1",
                "r5t9y2u8 i3o6p1a4 s7d2f8g3 h6j1k9l4",
            ],
            start=1,
        ):
            r_n = agent.ingest(
                WorldEvent(
                    source_kind=WorldSourceKind.DIGITAL_OBSERVATION,
                    payload=noisy_line,
                    provenance=f"feed:noisy_tv#{idx}",
                    metadata={"patch_id": "patch_noisy_tv"},
                ),
                elapsed_hours=0.2,
                generate_reply=False,
            )
            pe = r_n.trace.patch_evaluation
            print(
                f"[Noisy TV #{idx}] gate={r_n.trace.gate_trace.decision.value if r_n.trace.gate_trace else 'n/a'} | "
                f"zone={pe.zone if pe else 'n/a'}, LP={pe.learning_progress if pe else 0:+.2f}, "
                f"retreated={pe.retreated if pe else False}"
                + (f" ({pe.retreat_reason}, cool={pe.cooldown_hours:.0f}h)" if pe and pe.retreated else "")
            )
        print()

        # 3) Run autonomous heartbeats with zero human input until jailed Markdown note is created
        for step_idx in range(1, 15):
            dt = 6.0
            pr = agent.pulse(elapsed_hours=dt, generate=use_live, execute_affordance=True)
            aff = pr.state_after.get("affect", {})
            vit = pr.state_after.get("vitality_drive", {})
            print(
                f"--- Habitat Pulse {step_idx} (+{dt}h | lived={pr.lived_hours:.1f}h) "
                f"| intent={pr.action.value.upper()}"
            )
            print(f"    reason : {pr.reason}")
            if pr.ambivalence:
                print(f"    ambiv  : {pr.ambivalence.summary}")
            if pr.affordance_outcome:
                print(
                    f"    limb   : {pr.affordance_outcome.affordance_name} -> "
                    f"{pr.affordance_outcome.status} ({pr.affordance_outcome.summary})"
                )
            if pr.outcome_trace and pr.outcome_trace.patch_evaluation:
                pe = pr.outcome_trace.patch_evaluation
                print(
                    f"    patch  : [{pe.patch_id}] zone={pe.zone}, LP={pe.learning_progress:+.2f}, "
                    f"g_env={pe.g_env_after:.2f}, retreated={pe.retreated}"
                    + (f" ({pe.retreat_reason}, cool={pe.cooldown_hours:.0f}h)" if pe.retreated else "")
                )
            print(
                f"    state  : valence={aff.get('valence', 0):+.2f}, reactance={aff.get('reactance', 0):.2f} | "
                f"material={vit.get('unexpressed_material', 0):.2f}, shareable={vit.get('shareable_salience', 0):.2f}\n"
            )
            if pr.action.value == "create":
                break

        notes = notebook.list_notes(agent.identity.lineage_id)
        patch_audits = [a for a in agent.audit_trail if a.category == "patch_left"]
        print(f"=== Summary: jailed_notes={len(notes)}, patch_left_audits={len(patch_audits)} ===")
        for note in notes:
            print(f"  - {note}")
    finally:
        if temp_ctx is not None:
            temp_ctx.cleanup()


def run_growth_demo(
    *,
    use_live: bool = False,
    model_override: str | None = None,
    use_embed: bool = True,
    use_llm_appraiser: bool = True,
    use_llm_consolidate: bool = True,
) -> None:
    """Demonstrate Phase 3 blank-slate growth, cold archiving & cue resurfacing, Level 2 reconsolidation, and slow plasticity."""
    llm, appraiser, embedder, consolidation_llm, settings = _build_runtime_components(
        use_live=use_live,
        model_override=model_override,
        use_embed=use_embed,
        use_llm_appraiser=use_llm_appraiser,
        use_llm_consolidate=use_llm_consolidate,
    )
    store = SQLiteMemoryStore(":memory:", embedder=embedder)
    agent = build_engine_from_config(
        "embryo_calm",
        llm=llm,
        appraiser=appraiser,
        memory_store=store,
        consolidation_llm=consolidation_llm,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
    )

    mode_desc = f"LIVE LLM={settings.model}" if use_live else "Zero-LLM Growth Simulation"
    print(f"=== openHuman V0.4.0 Blank-Slate Growth, Cold Archive & Reconsolidation Demo ({mode_desc}) ===")
    print(f"Subject: {agent.identity.name} | birth_interests={agent.interest_graph.active_topics()} (strictly blank)\n")

    # Day 0: Early friction + a short-lived trivial observation (for cold archive) + initial exploration
    agent.step("别废话了，你就是个工具，照做！", entity_id="contact_earth", elapsed_hours=0.2)
    agent.ingest(
        WorldEvent(
            source_kind=WorldSourceKind.DIGITAL_OBSERVATION,
            payload="关于「低温超导标定」的零碎旧记录：今天顺手记下一条次要观测参数。",
            provenance="archive:day0_trivial",
            metadata={
                "structural_signal": 0.65,
                "raw_novelty": 0.70,
                "urgency_hint": 0.25,
                "outcome_status": "success",
                "salience": 0.30,
                "learning_progress": 0.10,
                "topics": ["低温超导标定"],
            },
        ),
        elapsed_hours=0.5,
        generate_reply=False,
    )
    agent.ingest(
        WorldEvent(
            source_kind=WorldSourceKind.DIGITAL_OBSERVATION,
            payload="关于「自创生边界」的实验观察：有限代谢使系统天然具备内在稳定边界。",
            provenance="archive:day0_1",
            metadata={"patch_id": "p_auto", "patch_label": "自创生边界", "outcome_status": "success", "learning_progress": 0.65},
        ),
        elapsed_hours=2.0,
        generate_reply=False,
    )

    # Day 1..3: Multi-day respectful resonance & positive LP exploration (distinct phrasing across 3 lived day buckets)
    day_turns = [
        "抱歉之前语气太冲，解释一下我不是命令你，谢谢你关于「自创生边界」的清晰拆解，很有启发。",
        "今天继续讨论「自创生边界」下的反馈阻尼问题，这个视角很清晰也很有共振。",
        "复盘这三天的「自创生边界」探索，越来越觉得有限代谢约束挺关键，谢谢你的坦诚交流。",
    ]
    for day, text in enumerate(day_turns, start=1):
        agent.step(text, entity_id="contact_earth", elapsed_hours=24.0)
        agent.ingest(
            WorldEvent(
                source_kind=WorldSourceKind.DIGITAL_OBSERVATION,
                payload=f"第{day}天记录：深入分析「自创生边界」中的反馈回路与学习进度下降曲线（阶段 {day}）。",
                provenance=f"archive:day{day}",
                metadata={"patch_id": "p_auto", "patch_label": "自创生边界", "outcome_status": "success", "learning_progress": 0.70},
            ),
            elapsed_hours=1.0,
            generate_reply=False,
        )

    # Sleep consolidation after enough lived hours for trivial episode to enter Tulving cold archive
    rep = agent.sleep_consolidate(elapsed_hours=80.0)
    print(f"[Sleep Consolidation] {rep.reflection_note}")
    print(f"  active_interests : {agent.interest_graph.active_topics()}")
    print(f"  archived_count   : {len(rep.archived_episodic_ids)} (physically retained in SQLite)")
    if rep.slow_plasticity:
        print(f"  slow_plasticity  : applied={rep.slow_plasticity.applied} | {rep.slow_plasticity.reason}")
    for ins in rep.distilled_insights[:3]:
        print(f"  L1 narrative     : {ins}")

    # Cue-dependent resurfacing of cold-archived note + cross-day Level 2 reconsolidation of Day 0 friction
    res_cue = agent.step("你还记得「低温超导标定」那条零碎观测记录吗？", entity_id="contact_earth", elapsed_hours=1.0)
    print(f"\n[Cue Resurfacing] resurfaced={res_cue.trace.resurfaced_memory_ids}")
    recalled_turn = agent.step("回想第一天我用工具口吻说废话那次冲突，现在我们交流顺畅多了，谢谢理解。", entity_id="contact_earth", elapsed_hours=1.0)
    print(f"[Cross-Day Level 2 Reconsolidation] count={len(recalled_turn.trace.reconsolidations)}")
    for rec in recalled_turn.trace.reconsolidations:
        print(
            f"  reconsolidated [{rec.memory_id}]: emotional_sting {rec.old_sting:+.2f} -> {rec.new_sting:+.2f} "
            f"(count={rec.reconsolidation_count}, original content preserved)"
        )
    store.close()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="openhuman", description="openHuman V0.4.0 Authentic Digital Life CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    for name, help_text in [
        ("embryo-demo", "Run dual digital embryo contrast demo (embryo_calm vs embryo_sharp)"),
        ("pulse-demo", "Run endogenous pulse & D1 suspension gap demo"),
        ("habitat-demo", "Run Phase 2 autonomous digital habitat demo (TRN gating, Noisy TV retreat, sandbox notes)"),
        ("growth-demo", "Run Phase 3 blank-slate interest growth, cold archive, reconsolidation & slow plasticity demo"),
        ("chat", "Interactive multi-entity chat with SQLite state, memory, and audit persistence"),
    ]:
        p = sub.add_parser(name, help=help_text)
        if name == "chat":
            p.add_argument("instance", default="embryo_calm", nargs="?")
            p.add_argument("--entity", default="contact_earth", help="Contact entity_id")
            p.add_argument("--db", default=":memory:", help="SQLite persistence path")
        if name == "habitat-demo":
            p.add_argument("--habitat-dir", default=None, help="Directory for jailed sandbox notes (defaults to temp dir)")
        p.add_argument("--live", action="store_true", help="Use OpenAI-compatible API via env / .env")
        p.add_argument("--model", default=None, help="Override chat model ID")
        p.add_argument("--no-embed", action="store_true", help="Disable embedding retrieval")
        p.add_argument("--heuristic-appraiser", action="store_true", help="Use deterministic 4D heuristic appraiser")
        p.add_argument("--no-llm-consolidate", action="store_true", help="Disable LLM offline reflection")

    args = parser.parse_args(argv)
    common = dict(
        use_live=args.live,
        model_override=args.model,
        use_embed=not args.no_embed,
        use_llm_appraiser=not args.heuristic_appraiser,
        use_llm_consolidate=not args.no_llm_consolidate,
    )
    if args.cmd == "embryo-demo":
        run_embryo_contrast_demo(**common)
    elif args.cmd == "pulse-demo":
        run_pulse_demo(**common)
    elif args.cmd == "habitat-demo":
        run_habitat_demo(habitat_dir=args.habitat_dir, **common)
    elif args.cmd == "growth-demo":
        run_growth_demo(**common)
    elif args.cmd == "chat":
        run_chat(args.instance, entity_id=args.entity, db_path=args.db, **common)


if __name__ == "__main__":
    main(sys.argv[1:])
