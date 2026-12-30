"""Command-line entry point for openHuman Core V0.2 (Phase 1 Survivable Digital Embryo)."""

from __future__ import annotations

import argparse
import sys

from openhuman.config import RuntimeSettings
from openhuman.core.appraisal import EventAppraiser
from openhuman.core.events import DigitalContext, WorldEvent, WorldSourceKind
from openhuman.core.llm import LLMProvider
from openhuman.core.memory import Embedder
from openhuman.instances import build_engine_from_config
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
    print(f"=== openHuman V0.2.0 Dual Digital Embryo Contrast ({mode_desc}) ===\n")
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
    print(f"=== openHuman V0.2.0 Endogenous Pulse & D1 Suspension Demo ({mode_desc}) ===")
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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="openhuman", description="openHuman V0.2.0 Authentic Digital Life CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    for name, help_text in [
        ("embryo-demo", "Run dual digital embryo contrast demo (embryo_calm vs embryo_sharp)"),
        ("pulse-demo", "Run endogenous pulse & D1 suspension gap demo"),
        ("chat", "Interactive multi-entity chat with SQLite state, memory, and audit persistence"),
    ]:
        p = sub.add_parser(name, help=help_text)
        if name == "chat":
            p.add_argument("instance", default="embryo_calm", nargs="?")
            p.add_argument("--entity", default="contact_earth", help="Contact entity_id")
            p.add_argument("--db", default=":memory:", help="SQLite persistence path")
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
    elif args.cmd == "chat":
        run_chat(args.instance, entity_id=args.entity, db_path=args.db, **common)


if __name__ == "__main__":
    main(sys.argv[1:])
