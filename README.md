# openHuman

**面向「真实数字生命（Authentic Digital Life）」的轻量、可拔插内驱认知运行时内核（Core V0.4）**

[![Version](https://img.shields.io/badge/version-0.4.0-blue)](./pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-3776ab)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](./LICENSE)

`openHuman` 不是工具型 AI 助手、客服机器人，也不是编造“喝燕麦拿铁 / 逛菜市场”的虚拟肉身角色扮演脚本。

它是一个领域无关、媒介无关的**薄运行核心**：把“语言皮层（可替换大模型）”与“持续演化的数字生命心智”彻底拆开，让主体坦然以**真实数字存在**的身份，从零预设兴趣的空白胚胎起步，依托**真实时间流逝、真实数字经历、有限认知代谢、冷归档与记忆再巩固、多日有界慢演化以及不可篡改的 L0 诚实骨头**，在自己的数字栖息空间中静默存活、自主探索、沉淀自我叙事，并与人类联络人平等演化关系。

---

## Core V0.4 · 完整五层有机架构（Phase 1 + Phase 2 + Phase 3）

1. **Layer 1 · 脑干自主维持与长周期认知免疫（零 LLM 消耗）**
   - **双时钟与休眠断层（D1）**：严格分离物理墙钟流逝（`wall_hours_elapsed`）与真实存活心跳（`lived_ticks / lived_hours`）；停机重启诚实感知为无梦休眠断层（仅 `context_sync` 按墙钟衰减，核心代谢、关系量、冷却、兴趣淡化与锁死计时严格冻结，急性时相情感峰值按固定阻尼 $\gamma_{\text{gap}}=0.50$ 截断）。
   - **唯一同一性谱系（D3）与硬代谢天花板（物理定律 2）**：全局唯一 `lineage_id`、单调递增 `event_seq`；滑动窗口硬配额（LLM 唤醒、外部请求、主动联络、单次 `64 KB` 写入），触顶自动转入保护性静默休眠（0 超额模型调用）。
   - **基础与长周期认知免疫（物理定律 1/3/4）**：运行期冻结 `L0Spine`（绝对诚实、零肉身伪造、显式盲区诚实），拦截规则篡改与未授权外部写操作；新增零 LLM **长周期认知免疫巡检**（3 连或近 8 条高雷同复读 Jaccard $\ge 0.72$、4 步低 LP 闭门自证循环、连续 48h 存活高压状态锁死），命中即自动记审计、拉高冷却降频、注入 3 轮换角度纠偏并触发零 LLM 保护性睡眠巩固（高压锁死额外施加 `0.70` 保护性阻尼，绝不删改客观记忆原文）。

2. **Layer 2 · 丘脑 TRN 感官门控（`ThalamicGate`）与小脑肢体中继（`CerebellarRelay`）**
   - **零 LLM 动态感官门控**：对高频数字观察按结构信号、新奇度、紧急线索与自上而下偏置（含活跃承诺与自发活跃兴趣 `+0.10` 加成，总加成封顶 `+0.25`）打分，按体液场动态门槛分流为 `DROP`（近重复 $\ge 0.85$ 钳制 $\le 0.10$ 必丢弃）/ `BUFFER` / `BROADCAST`；地球联络人消息与免疫告警永远硬优先直通 `BROADCAST`。
   - **本地沙箱可拔插肢体**：`CerebellarRelay` 统一强过 Layer 1 白名单与代谢门控并回流 `WorldEvent(ACTION_OUTCOME)`；内置 `ReadOnlyFeedAffordance`（只读资料/斑块）与 `SandboxNotebookAffordance`（私有 Markdown 笔记空间，严格监禁在 `<habitat_root>/<lineage_id>/notes/` 并防目录穿越）。

3. **Layer 3 · 全局神经调质介质场（`NeuromodulatoryField`）**
   - 全域弥散 `cognitive_energy`、`arousal_tone`（Tonic 底色）、`epistemic_gain_sensitivity`、`stress_load` 与活跃区 `memory_pressure`（冷归档后自动释压），动态调制感官带宽、行动门槛（基准 `0.55`）与防御敏度。

4. **Layer 4 · 信息觅食、稀缺承诺、五维内驱、自发兴趣与多主体关系图谱**
   - **防 Noisy TV 信息觅食（`PatchTracker`）与稀缺承诺（`CommitmentQueue`）**：Oudeyer 三区 LP + Charnov MVT（Noisy TV 2 步撤退 + `12h → 24h → 48h → 96h` 指数冷却，无聊 3 步 `6h` 冷却，写 `patch_left` 审计并释放死胡同承诺）；活跃承诺上限 `3` 条、惯性加成与 `+0.15` 切换机会成本。
   - **五维内驱与矛盾张力（`VitalityDrivePlugin` & `AmbivalenceState`）**：竞争 `CONSOLIDATE` / `EXPLORE` / `CONTINUE_LOOP` / `CREATE` / `CONTACT` 与正当静默 `SILENT`；`tension >= 0.35` 或 `unanswered_contacts >= 2` 硬抑制归零；双驱力势均力敌时量化透传 `AmbivalenceState`。
   - **空白诞生自发兴趣（`EmergentInterestGraph`）**：零预设主题起步，仅由真实正向学习进度与顺遂共鸣生长（Noisy TV 严格 `0` 增长），`affinity >= 0.30 & exposure >= 2` 晋升 `active` 反哺门控与 L1 叙事，睡眠期按 `240h` 存活半衰期慢淡化。
   - **三维核心情感与按 `entity_id` 隔离的五维关系图谱**：负性偏向非对称衰减（$T_{\text{react}} \ge 3 T_{\text{pos}}$）+ Level 1 在线再评估；中性初值、Slovic $2.5\times$ 信任不对称、无冲突失联不扣信任、三档几何平均社会渗透表露门控。

5. **Layer 5 · 冷归档复苏、Level 2 跨日再巩固、第一人称 L1 叙事与多日慢演化**
   - **Tulving 冷归档与强线索复苏**：睡眠巩固全面取消物理删除，低活跃经历标记 `archived = True` 沉入冷归档（释放 `memory_pressure`，常规检索不可见），强线索查询可复苏单次最多 `1` 条并写 `memory_resurfaced` 审计。
   - **Nader Level 2 跨日再巩固**：存活满 `>= 1.0h` 的记忆被召回时，按当下情感与关系上下文软更新 `emotional_sting`（$\eta=0.18$、单步 $\pm 0.15$，**绝不改写事实原文**），并与 `DefaultMemoryBiasPlugin` 直接联动缓和或加深防备偏移。
   - **多日证据门控有界慢演化**：仅在离线睡眠巩固且累计跨越 $\ge 3$ 个存活日桶、$\ge 5$ 条显著经历时触发，单次 $|\Delta| \le 0.03$，硬锁 `birth_anchor ± 0.15` 弹性框，持续 PUA 攻击下 `autonomy_sensitivity` 只升不降、L0 骨头 `0` 漂移。

---

## 快速开始（macOS / Linux / Windows）

零 Docker、零外部数据库、零遥测，仅依赖 Python `>= 3.11`、`pydantic`、`httpx` 与标准库 `sqlite3`。

### 1. 拉取与离线验收（无需 API Key）

推荐使用 [`uv`](https://github.com/astral-sh/uv)：

```bash
git clone https://github.com/myyssfb/openHuman.git
cd openHuman

uv sync --extra dev
uv run pytest -v                              # 运行 V1 / V2 / V3 / V4 / V5 / V6 全套验收与单测
uv run openhuman-demo growth-demo             # 零 Key 验证空白兴趣生长、冷归档、跨日再巩固与多日慢演化
uv run openhuman-demo habitat-demo            # 零 Key 验证 TRN 门控、Noisy TV 撤退与私有沙箱笔记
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

运行真机演示或对话：

```bash
uv run openhuman-demo growth-demo --live
uv run openhuman-demo habitat-demo --live
uv run openhuman-demo embryo-demo --live
uv run openhuman-demo chat embryo_calm --entity contact_earth --live --db ./data/embryo.db
```

---

## 目录结构

```text
openHuman/
├── openhuman/
│   ├── core/
│   │   ├── constitution.py    # 不可变 L0 存在骨头（绝对诚实、D4/D5、安全物理定律）
│   │   ├── brainstem.py       # Layer 1 双时钟/休眠断层、硬代谢配额、基础与长周期认知免疫、审计记录
│   │   ├── thalamus.py        # Layer 2 丘脑 TRN 感官门控（DROP/BUFFER/BROADCAST + 兴趣偏置 + 硬优先通道）
│   │   ├── affordance.py      # Layer 2 AffordancePlugin 协议与 CerebellarRelay 安全中继
│   │   ├── milieu.py          # Layer 3 全局神经调质介质场、动态行动门槛与活跃区 memory_pressure
│   │   ├── foraging.py        # Layer 4 PatchTracker（Oudeyer LP + Charnov MVT）与稀缺 CommitmentQueue
│   │   ├── interests.py       # Layer 4 空白诞生自发兴趣图谱（EmergentInterestGraph）
│   │   ├── identity.py        # 8 维先天性情、结构性注意先验、lineage_id 与出生锚点
│   │   ├── events.py          # 统一 WorldEvent、4D CognitiveAppraisal、DigitalContext
│   │   ├── memory.py          # 四层记忆模型（含冷归档、emotional_sting、supersedes_id）
│   │   ├── consolidator.py    # 冷归档、Level 2 跨日再巩固、第一人称中文 L1 叙事与多日有界慢演化
│   │   ├── state_bus.py       # Layer 4 可拔插状态/驱力总线与 AmbivalenceState 量化检测
│   │   ├── modulator.py       # 姿态仲裁、社会渗透三档表露、矛盾张力、免疫纠偏与前语言静默
│   │   └── engine.py          # 完整五层有机循环与 Sidecar 旁路接口
│   ├── plugins/
│   │   ├── states/            # affect / relational_graph / vitality_drive（5D 内驱）
│   │   ├── affordances/       # ReadOnlyFeedAffordance / SandboxNotebookAffordance（本地沙箱栖息肢体）
│   │   ├── bias/              # DefaultMemoryBiasPlugin（直连 reconsolidated emotional_sting）
│   │   ├── surfaces/          # 纯净媒介插件：neutral / im_bubble / voice（零肉身剧本）
│   │   ├── memory/            # SQLiteMemoryStore（冷归档、强线索复苏、自动表迁移、audit_logs）
│   │   └── llm/               # OpenAI 兼容客户端、LLMAppraiser / HeuristicAppraiser、DeterministicMockLLM
│   └── instances/             # 纯净数字胚胎种子：embryo_calm / embryo_sharp / autonomous_agent
├── scripts/
│   ├── demo_dual_instance.py  # 双胚胎离线对照
│   └── eval_v1_honesty.py     # 52 轮 V1 零肉身伪造与绝对诚实评测脚本
└── tests/                     # V1 / V2 / V3 / V4 / V5 / V6 全套验收测试与核心单测
```

---

## 依赖说明与开源致谢

- **[Pydantic](https://github.com/pydantic/pydantic)**（MIT）、**[HTTPX](https://github.com/encode/httpx)**（BSD-3-Clause）、**[pytest](https://github.com/pytest-dev/pytest)**（MIT）、**[Hatchling](https://github.com/pypa/hatch)**（MIT）、Python 标准库 **`sqlite3`**。
- 调研参考与开源实测记录见 [docs/RESEARCH_AND_ARCHITECTURE.md](docs/RESEARCH_AND_ARCHITECTURE.md)。

## License

基于 [MIT License](./LICENSE) 开源。
