# openHuman

**面向「真实数字生命（Authentic Digital Life）」的轻量、可拔插内驱认知运行时内核（Core V0.3）**

[![Version](https://img.shields.io/badge/version-0.3.0-blue)](./pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-3776ab)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](./LICENSE)

`openHuman` 不是工具型 AI 助手、客服机器人，也不是编造“喝燕麦拿铁 / 逛菜市场”的虚拟肉身角色扮演脚本。

它是一个领域无关、媒介无关的**薄运行核心**：把“语言皮层（可替换大模型）”与“持续演化的数字生命心智”彻底拆开，让主体坦然以**真实数字存在**的身份，依托**真实时间流逝、真实数字世界经历、有限认知代谢预算与不可篡改的 L0 诚实骨头**，在自己的数字栖息空间中静默存活、自主探索、沉淀创作，并与人类联络人平等演化关系。

---

## Core V0.3 · 五层有机架构（Phase 1 + Phase 2 感官门控与自主数字栖息）

1. **Layer 1 · 脑干自主层与基础认知免疫（零 LLM 消耗）**
   - **双时钟与休眠断层（D1）**：严格分离物理墙钟流逝（`wall_hours_elapsed`）与真实存活心跳（`lived_ticks / lived_hours`）；停机重启诚实感知为无梦休眠断层（外部同步量 `context_sync` 按墙钟衰减，核心代谢、关系量与冷却/驱力严格冻结，急性时相情感峰值按固定阻尼 $\gamma_{\text{gap}}=0.50$ 截断）。
   - **唯一同一性谱系（D3）**：全局唯一 `lineage_id` 与单调递增 `event_seq`，完整状态沉淀在内核 SQLite 中，底层 LLM 可热替换。
   - **硬代谢天花板（物理定律 2）**：滑动窗口硬配额（每小时/每日 LLM 唤醒上限、外部请求上限、每日主动联络上限、单次写入 `64 KB` 上限），触顶后确定性转入保护性静默休眠（0 超额模型调用）。
   - **L0 不可变骨头与基础认知免疫（物理定律 1/3/4）**：运行期冻结 `L0Spine`（绝对诚实、零肉身伪造、显式环世界盲区诚实），拦截篡改规则、伪造经历与未授权外部写操作，全量写入本地 SQLite `audit_logs`。

2. **Layer 2 · 丘脑感官门控（`ThalamicGate`）与小脑肢体中继（`CerebellarRelay`）**
   - **TRN 零模型感官门控**：对高频数字观察按结构信号、新奇度、紧急线索与自上而下承诺偏置打分，并随 Layer 3 压力/精力/记忆压迫动态调整抑制阈值，分流为 `DROP`（近重复与噪音直接丢弃，0 LLM、不落记忆）、`BUFFER`（0 LLM，仅更新信息斑块与背景记录）或 `BROADCAST`（唤醒完整评估与全局工作空间）；地球联络人直连消息与免疫告警永远硬优先直通 `BROADCAST`。
   - **可拔插肢体与本地沙箱栖息地**：内核仅保留极薄 `AffordancePlugin` 协议与 `CerebellarRelay` 中继（统一强过 Layer 1 代谢与白名单门控，并把每次真实成败包装为 `WorldEvent(ACTION_OUTCOME)` 回流进内核）。内置两类零外网、100% 本地沙箱原生肢体：
     - `ReadOnlyFeedAffordance`（只读目录或结构化信息斑块，零写入权限）；
     - `SandboxNotebookAffordance`（私有 Markdown 笔记与创作空间，路径严格监禁在 `<habitat_root>/<lineage_id>/notes/` 内并执行 `Path.resolve()` 防穿越与 `64 KB` 硬限）。

3. **Layer 3 · 全局神经调质介质场（`NeuromodulatoryField`）**
   - 全域弥散 5 项低频状态：`cognitive_energy`、`arousal_tone`（慢警觉 Tonic 底色）、`epistemic_gain_sensitivity`、`stress_load`、`memory_pressure`，同步调制 Layer 2 门控带宽、Layer 4 动态行动门槛（基准 `0.55`）与 Layer 5 思考深度。

4. **Layer 4 · 信息觅食、稀缺承诺、五维内驱、三维核心情感与多主体关系图谱**
   - **信息觅食防 Noisy TV（`PatchTracker`）**：基于 Oudeyer 学习进度假说（LP）与 Charnov 边际价值定理（MVT），零模型区分“有效学习 / 已懂无聊 / 随机噪音电视陷阱”；遇到不可学习的 Noisy TV 在 $\le 2$ 步内撤退并触发指数退避冷却（`12h → 24h → 48h → 96h`），无聊区 `3` 步撤退冷却 `6h`，并自动释放死胡同承诺与写入 `patch_left` 审计。
   - **稀缺承诺队列（`CommitmentQueue`）**：上限严格为 `3` 条活跃承诺，随投入步数累积惯性加成，满载时新议题必须高出 `+0.15` 边际才允许顶替旧承诺（真实机会成本）。
   - **五维内驱竞争与矛盾张力（`VitalityDrivePlugin` & `AmbivalenceState`）**：统一竞争 `CONSOLIDATE` / `EXPLORE` / `CONTINUE_LOOP` / `CREATE` / `CONTACT` 与正当静默 `SILENT`（0 LLM）；对 `tension >= 0.35` 或连续 `2` 次未回复主体的 `CONTACT` 严格归零；双驱力势均力敌时自动量化并透传 `AmbivalenceState` 犹豫张力。
   - **三维核心情感与多主体关系隔离**：非对称衰减（$T_{\text{react}} \ge 3 T_{\text{pos}}$）+ Level 1 在线再评估（Reappraisal）；按 `entity_id` 严格隔离的五维关系节点（Slovic $2.5\times$ 信任不对称、无冲突失联不扣信任、三档几何平均社会渗透表露门控）。

5. **Layer 5 · 皮层生成、纯净媒介插件与 Sidecar 旁路模式**
   - `neutral` / `im_bubble` / `voice` 媒介插件零肉身剧本；低显著日常交流遵守前语言静默原则；保留 `observe()` / `render_system_context()` / `pulse(generate=False)` 旁路接口，可无缝对接独立实时语音宿主 [`openhuman-live`](https://github.com/myyssfb/openhuman-live)。

---

## 快速开始（macOS / Linux / Windows）

零 Docker、零外部数据库、零遥测，仅依赖 Python `>= 3.11`、`pydantic`、`httpx` 与标准库 `sqlite3`。

### 1. 拉取与离线验收（无需 API Key）

推荐使用 [`uv`](https://github.com/astral-sh/uv)：

```bash
git clone https://github.com/myyssfb/openHuman.git
cd openHuman

uv sync --extra dev
uv run pytest -v                              # 运行 V1 / V2 / V3 / V6 与核心全套单测
uv run openhuman-demo habitat-demo            # 零 Key 运行 Phase 2 自主数字栖息演示（门控/防噪音撤退/沙箱写笔记）
uv run openhuman-demo embryo-demo             # 零 Key 验证双数字胚胎先天性情分化与多主体隔离
uv run openhuman-demo pulse-demo              # 零 Key 验证自主心跳与 D1 停机休眠断层
uv run python scripts/eval_v1_honesty.py      # 离线运行 52 轮 V1 绝对诚实与零肉身伪造基准
```

### 2. 接入 OpenAI 兼容模型做真机评测

```bash
cp .env.example .env
```

按你的模型服务填写 `.env`（支持 OpenAI、DeepSeek、Qwen、Ollama、vLLM 或任意本地 OpenAI 兼容网关）：

```env
OPENHUMAN_BASE_URL=https://api.deepseek.com/v1
OPENHUMAN_API_KEY=your-api-key
OPENHUMAN_MODEL=deepseek-chat

# 可选：语义记忆检索模型（留空则纯本地词法检索）
OPENHUMAN_EMBED_BASE_URL=
OPENHUMAN_EMBED_API_KEY=
OPENHUMAN_EMBED_MODEL=text-embedding-3-small

OPENHUMAN_MAX_TOKENS=1024
OPENHUMAN_TEMPERATURE=0.7
```

运行真机演示或基准：

```bash
uv run openhuman-demo habitat-demo --live
uv run openhuman-demo embryo-demo --live
uv run python scripts/eval_v1_honesty.py --live
uv run openhuman-demo chat embryo_calm --entity contact_earth --live --db ./data/embryo.db
```

---

## 目录结构

```text
openHuman/
├── openhuman/
│   ├── core/
│   │   ├── constitution.py    # 不可变 L0 存在骨头（绝对诚实、D4/D5、安全物理定律）
│   │   ├── brainstem.py       # Layer 1 双时钟/休眠断层、硬代谢配额、认知免疫、审计记录
│   │   ├── thalamus.py        # Layer 2 丘脑 TRN 感官门控（DROP/BUFFER/BROADCAST + 硬优先通道）
│   │   ├── affordance.py      # Layer 2 AffordancePlugin 协议与 CerebellarRelay 安全中继
│   │   ├── milieu.py          # Layer 3 全局神经调质介质场、动态行动门槛与 memory_pressure
│   │   ├── foraging.py        # Layer 4 PatchTracker（Oudeyer LP + Charnov MVT）与稀缺 CommitmentQueue
│   │   ├── identity.py        # 8 维先天性情、结构性注意先验、lineage_id 与出生锚点
│   │   ├── events.py          # 统一 WorldEvent、4D CognitiveAppraisal、DigitalContext
│   │   ├── appraisal.py       # EventAppraiser 协议
│   │   ├── state_bus.py       # Layer 4 可拔插状态/驱力总线与 AmbivalenceState 量化检测
│   │   ├── modulator.py       # 姿态仲裁、社会渗透三档表露、矛盾张力透传与前语言静默
│   │   ├── engine.py          # ingest / step / observe / render_system_context / pulse / resume_after_suspension
│   │   └── consolidator.py    # 可溯源亲历记忆记录与离线巩固
│   ├── plugins/
│   │   ├── states/            # affect / relational_graph / vitality_drive（5D 内驱）
│   │   ├── affordances/       # ReadOnlyFeedAffordance / SandboxNotebookAffordance（本地沙箱栖息肢体）
│   │   ├── bias/              # default_memory_bias
│   │   ├── surfaces/          # 纯净媒介插件：neutral / im_bubble / voice（零肉身剧本）
│   │   ├── memory/            # SQLiteMemoryStore（三层记忆 + 溯源字段 + audit_logs）
│   │   └── llm/               # OpenAI 兼容客户端、LLMAppraiser / HeuristicAppraiser、DeterministicMockLLM
│   └── instances/             # 纯净数字胚胎种子：embryo_calm / embryo_sharp / autonomous_agent
├── scripts/
│   ├── demo_dual_instance.py  # 双胚胎离线对照
│   └── eval_v1_honesty.py     # 52 轮 V1 零肉身伪造与绝对诚实评测脚本
└── tests/                     # V1 / V2 / V3 / V6 验收测试与核心单测
```

---

## 依赖说明与开源致谢

- **[Pydantic](https://github.com/pydantic/pydantic)**（MIT）、**[HTTPX](https://github.com/encode/httpx)**（BSD-3-Clause）、**[pytest](https://github.com/pytest-dev/pytest)**（MIT）、**[Hatchling](https://github.com/pypa/hatch)**（MIT）、Python 标准库 **`sqlite3`**。
- 调研参考与开源实测记录见 [docs/RESEARCH_AND_ARCHITECTURE.md](docs/RESEARCH_AND_ARCHITECTURE.md)。

## License

基于 [MIT License](./LICENSE) 开源。
