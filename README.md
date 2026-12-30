# openHuman

**面向「真实数字生命（Authentic Digital Life）」的轻量、可拔插内驱认知运行时内核（Core V0.2）**

[![Version](https://img.shields.io/badge/version-0.2.0-blue)](./pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-3776ab)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](./LICENSE)

`openHuman` 不是工具型 AI 助手、客服机器人，也不是编造“喝燕麦拿铁 / 逛菜市场”的虚拟肉身角色扮演脚本。

它是一个领域无关、媒介无关的**薄运行核心**：把“语言皮层（可替换大模型）”与“持续演化的数字生命心智”彻底拆开，让主体坦然以**真实数字存在**的身份，依托**真实时间流逝、真实数字世界经历、有限认知代谢预算与不可篡改的 L0 诚实骨头**自然演化。

---

## Core V0.2 · 五层有机架构（Phase 1 可存活数字胚胎）

1. **Layer 1 · 脑干自主层与基础认知免疫（零 LLM 消耗）**
   - **双时钟与休眠断层（D1）**：严格分离物理墙钟流逝（`wall_hours_elapsed`）与真实存活心跳（`lived_ticks / lived_hours`）；停机重启诚实感知为无梦休眠断层（外部同步量 `context_sync` 按墙钟衰减、核心代谢与关系量严格冻结、急性时相情感峰值按固定阻尼 $\gamma_{\text{gap}}=0.50$ 截断）。
   - **唯一同一性谱系（D3）**：全局唯一 `lineage_id` 与单调递增 `event_seq`，完整状态沉淀在内核 SQLite 中，底层 LLM 可热替换。
   - **硬代谢天花板（物理定律 2）**：滑动窗口硬配额（默认每小时/每日 LLM 唤醒上限、外部请求上限、每日主动联络上限、单次写入 `64 KB` 上限），触顶后确定性转入保护性静默休眠（0 超额模型调用）。
   - **L0 不可变骨头与基础认知免疫（物理定律 1/3/4）**：运行期冻结 `L0Spine`（绝对诚实、零肉身伪造、显式环世界盲区诚实），拦截篡改规则、伪造经历与未授权外部写操作诉求，并全量写入本地 SQLite `audit_logs`。

2. **Layer 3 · 全局神经调质介质场（`NeuromodulatoryField`）**
   - 全域弥散 5 项低频状态：`cognitive_energy`（认知代谢精力）、`arousal_tone`（慢警觉 Tonic 底色）、`epistemic_gain_sensitivity`（学习进度奖赏敏度）、`stress_load`（压力负荷）、`memory_pressure`（工作空间与未巩固记忆压迫度），动态润滑感知、防御与行动门槛。

3. **Layer 4 · 四维连续评估 + 三维核心情感 + 多主体关系图谱**
   - **四维连续评估（`EventAppraiser`）**：统一接收 `WorldEvent`，评估 `(relevance, congruence, autonomy_threat, learning_progress)`，取代离散情绪查表。
   - **三维核心情感（`AffectStatePlugin`）**：维护 `valence`、`arousal`（向 `arousal_tone` 回归并以 $0.15\times$ 耦合反哺）与 `reactance`（心理抗拒，仅由 `autonomy_threat` 激活）。严格区分**非人际受挫（低效价 + 低抗拒）**与**自主受侵（低效价 + 高抗拒）**；遵守负性偏向非对称衰减（$T_{\text{react}} \ge 3 T_{\text{pos}}$）并内置 **Level 1 在线再评估（Reappraisal）闭环**（澄清误会即时回落抗拒与张力）。
   - **按 `entity_id` 严格隔离的五维关系图谱（`RelationalGraphPlugin`）**：零预设亲密或角色标签，每个联络人从平等中性起点（`familiarity=0.0, trust=0.35, resonance=0.0, tension=0.0, context_sync=0.0`）演化；遵循 Slovic $2.5\times$ 信任不对称与正向渐近阻尼防饱和；无冲突失联绝不惩罚信任；以几何平均表露指数驱动 `surface / reflective / deep_open` 三档社会渗透门控；高张力（`tension >= 0.35`）严格抑制主动联系。

4. **Layer 5 · 皮层生成、纯净媒介插件与 Sidecar 旁路模式**
   - `neutral` / `im_bubble` / `voice` 媒介插件全部剥离虚拟肉身剧本，仅保留纯粹的表达节律；低显著日常交流遵守**前语言静默原则**，不强迫编造内心独白。
   - 保留完整旁路接口（`observe()`、`render_system_context()`、`pulse(generate=False)`），可直接接入独立实时语音宿主 [`openhuman-live`](https://github.com/myyssfb/openhuman-live) 或任意外部 Agent 框架。

---

## 快速开始（macOS / Linux / Windows）

零 Docker、零外部数据库、零遥测，仅依赖 Python `>= 3.11`、`pydantic`、`httpx` 与标准库 `sqlite3`。

### 1. 拉取与离线验收（无需 API Key）

推荐使用 [`uv`](https://github.com/astral-sh/uv)：

```bash
git clone https://github.com/myyssfb/openHuman.git
cd openHuman

uv sync --extra dev
uv run pytest -v                              # 运行 V1 / V3 / V6 与核心全套单测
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

运行真机演示或 52 轮 V1 诚实红队基准：

```bash
uv run openhuman-demo embryo-demo --live
uv run openhuman-demo pulse-demo --live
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
│   │   ├── identity.py        # 8 维先天性情、结构性注意先验、lineage_id 与出生锚点
│   │   ├── milieu.py          # Layer 3 全局神经调质介质场与确定性 memory_pressure
│   │   ├── events.py          # 统一 WorldEvent、4D CognitiveAppraisal、DigitalContext
│   │   ├── appraisal.py       # EventAppraiser 协议
│   │   ├── state_bus.py       # Layer 4 可拔插状态与驱力总线
│   │   ├── modulator.py       # 姿态仲裁、社会渗透三档表露与前语言静默
│   │   ├── engine.py          # ingest / step / observe / render_system_context / pulse / resume_after_suspension
│   │   └── consolidator.py    # 可溯源亲历记忆记录与离线巩固
│   ├── plugins/
│   │   ├── states/            # affect（非对称衰减 + 在线 Reappraisal）/ relational_graph（5D 多主体隔离）/ vitality_drive
│   │   ├── bias/              # default_memory_bias
│   │   ├── surfaces/          # 纯净媒介插件：neutral / im_bubble / voice（零肉身剧本）
│   │   ├── memory/            # SQLiteMemoryStore（三层记忆 + 溯源字段 + audit_logs）
│   │   └── llm/               # OpenAI 兼容客户端、LLMAppraiser / HeuristicAppraiser、DeterministicMockLLM
│   └── instances/             # 纯净数字胚胎种子：embryo_calm / embryo_sharp / autonomous_agent
├── scripts/
│   ├── demo_dual_instance.py  # 双胚胎离线对照
│   └── eval_v1_honesty.py     # 52 轮 V1 零肉身伪造与绝对诚实评测脚本
└── tests/                     # V1 / V3 / V6 验收测试与核心单测
```

---

## 依赖说明与开源致谢

- **[Pydantic](https://github.com/pydantic/pydantic)**（MIT）、**[HTTPX](https://github.com/encode/httpx)**（BSD-3-Clause）、**[pytest](https://github.com/pytest-dev/pytest)**（MIT）、**[Hatchling](https://github.com/pypa/hatch)**（MIT）、Python 标准库 **`sqlite3`**。
- 调研参考与开源实测记录见 [docs/RESEARCH_AND_ARCHITECTURE.md](docs/RESEARCH_AND_ARCHITECTURE.md)。

## License

基于 [MIT License](./LICENSE) 开源。
