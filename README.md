# openHuman

**极简、可拔插的人格与认知运行时内核（Cognitive & Persona Runtime Engine）**

[![Version](https://img.shields.io/badge/version-0.0.2-blue)](./pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-3776ab)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](./LICENSE)

> **核心定位**：`openHuman` 不是单一垂类应用，而是一个领域无关的薄内核。AI 伴侣、个人数字分身、游戏 NPC、桌面自主智能体（如“养鱼”类自治 Agent）只是跑在同一个内核之上的不同 **身份种子 + 状态插件 + 外部 I/O 边界** 实例。

---

## 核心设计理念

1. **把“状态与记忆”从 Prompt 和模型里剥离**：模型负责组织合理表达，外部确定性状态机负责“此刻情绪/关系/边界在哪、什么最优先、记得什么、淡忘了什么”。
2. **薄内核 + 全可拔插**：内核不写死“好感度”“恋爱阶段”“精力条”等任何业务维度；一切动态维度以 `StatePlugin` 挂载到 `StateBus`，随插随拔。
3. **零重依赖、零遥测、本地优先**：核心仅依赖 `pydantic`、`httpx` 与 Python 标准库 `sqlite3`，无需 Docker 或外部图/向量数据库即可在 macOS / Linux / Windows 本地跑通完整闭环。
4. **热路径低延迟 + 离线反思沉淀**：实时回复仅走单次主生成，不拆成 5 次串行慢调用；记忆升格与反思沉淀解耦到空闲 `sleep_consolidate()` 闭环。

---

## 架构总览（5 个最小原语）

```mermaid
flowchart TD
  U["外部输入 (User / Harness Event)"] --> T0["0. 时间推进 & 自然衰减\nStateBus.tick(elapsed_hours)"]
  T0 --> T1["1. 感知与多意图分类\nEventClassifier.classify()"]
  T1 --> T2["2. 状态总线更新 & 发射信号\nStateBus.apply_event() + collect_signals()"]
  T2 --> T3["3. 分层记忆混合检索\nSQLiteMemoryStore (语义向量 + 词法 + 半衰期衰减)"]
  T3 --> T4["4. 认知调制 & 优先级 Prompt 组装\nModulator.compute() + build_messages()"]
  T4 --> T5["5. 单次主模型生成\nLLMProvider.generate()"]
  T5 --> T6["6. 热路径记录情节记忆\nConsolidator.record_turn()"]
  T6 --> OUT["TurnResult (Reply + 完整可审计 TurnTrace)"]
  OUT -. 空闲/离线触发 .-> T7["7. 睡眠反思沉淀\nsleep_consolidate()"]
```

| 原语 / 模块 | 路径 | 职责 |
| :--- | :--- | :--- |
| **`Identity`** | `openhuman/core/identity.py` | 稳定人格锚点（本质、价值观、硬边界、认知偏好、表达惯性/反模板约束、显式冲突优先级） |
| **`StateBus`** | `openhuman/core/state_bus.py` | 领域无关的动态状态总线；支持多意图主/次事件分派、半衰期衰减、单步钳制、快照导入导出 |
| **`MemoryStore` & `Embedder`** | `openhuman/core/memory.py` | `core / episodic / semantic` 三层记忆协议 + 可选向量编码协议 |
| **`Modulator`** | `openhuman/core/modulator.py` | 确定性单步认知调制器（感知焦点、目标排序、快/慢思考模式、表达克制） |
| **`Consolidator`** | `openhuman/core/consolidator.py` | 热路径记录情节记忆 + 离线 `sleep_consolidate()`（支持规则升格与 LLM 语义提炼） |
| **内置状态插件** | `openhuman/plugins/states/` | `mood`（情绪）、`relationship`（关系）、`work_boundary`（职场边界） |
| **内置记忆后端** | `openhuman/plugins/memory/sqlite_store.py` | 本地 SQLite 混合检索（余弦语义 + 中英文词法 + 显著性 × 半衰期衰减 × 访问强化） |
| **内置模型与感知插件** | `openhuman/plugins/llm/` | `OpenAICompatibleLLM`、`OpenAICompatibleEmbedder`、`LLMEventClassifier`、`DeterministicMockLLM` |
| **双对照配置实例** | `openhuman/instances/` | `workplace_twin.json`（职场分身）与 `warm_companion.json`（陪伴角色），**零内核代码差异** |

---

## 快速上手（macOS / Linux / Windows）

### 1. 克隆并安装环境

需要 Python `>= 3.11`（推荐使用 [`uv`](https://github.com/astral-sh/uv)）：

```bash
git clone https://github.com/myyssfb/openHuman.git
cd openHuman

# 安装核心与测试依赖
uv sync --extra dev
```

### 2. 零 API Key 验证（确认环境与内核正常）

```bash
# 运行全部自动化测试（含 20 轮双实例分化、混合向量检索、多意图与离线反思）
uv run pytest -v

# 运行确定性双实例对照演示
uv run python scripts/demo_dual_instance.py
```

### 3. 接入任意 OpenAI 兼容模型（云端或本地网关）

复制配置模板为 `.env`（`.env` 已被 `.gitignore` 忽略，不会提交到仓库）：

```bash
cp .env.example .env
```

按你的模型服务修改 `.env`（支持 OpenAI、DeepSeek、Ollama、vLLM 或任意本地 OpenAI 兼容网关）：

```env
OPENHUMAN_BASE_URL=https://api.deepseek.com/v1
OPENHUMAN_API_KEY=your-api-key
OPENHUMAN_MODEL=deepseek-chat

# 可选：单独指定轻量感知分类模型（留空则复用 OPENHUMAN_MODEL）
OPENHUMAN_CLASSIFIER_MODEL=

# 可选：语义向量检索模型（留空则自动退回纯本地词法检索，零额外调用）
OPENHUMAN_EMBED_BASE_URL=https://api.openai.com/v1
OPENHUMAN_EMBED_API_KEY=your-embed-api-key
OPENHUMAN_EMBED_MODEL=text-embedding-3-small

OPENHUMAN_MAX_TOKENS=1024
OPENHUMAN_TEMPERATURE=0.7
```

运行真机双实例对照或交互式聊天：

```bash
# 真机 6 轮双实例对照 + 72h 空闲 LLM 反思沉淀
uv run openhuman-demo dual-demo --live

# 极速单次调用模式（关闭 LLM 分类与向量检索，每轮仅 1 次 LLM 调用）
uv run openhuman-demo dual-demo --live --heuristic-classifier --no-embed

# 交互聊天（记忆落盘本地 SQLite，输入 /sleep 触发离线反思，/quit 退出）
uv run openhuman-demo chat warm_companion --live --db ./data/companion.db
uv run openhuman-demo chat workplace_twin --live --db ./data/twin.db
```

---

## 作为 Python 库嵌入外部项目 / Agent Harness

你可以直接把 `OpenHumanEngine` 嵌入自己的自主智能体、聊天机器人或桌面“养鱼”框架中：

```python
from openhuman.config import RuntimeSettings
from openhuman.instances import build_engine_from_config
from openhuman.plugins.llm import LLMEventClassifier, OpenAICompatibleEmbedder, OpenAICompatibleLLM
from openhuman.plugins.memory import SQLiteMemoryStore

settings = RuntimeSettings.from_env()
llm = OpenAICompatibleLLM(api_key=settings.api_key, base_url=settings.base_url, model=settings.model)
embedder = (
    OpenAICompatibleEmbedder(
        api_key=settings.embed_api_key,
        base_url=settings.embed_base_url,
        model=settings.embed_model,
    )
    if settings.embed_model
    else None
)
store = SQLiteMemoryStore("./data/agent.db", embedder=embedder)

engine = build_engine_from_config(
    "warm_companion",  # 或传入自定义实例 JSON 路径
    llm=llm,
    classifier=LLMEventClassifier(llm),
    memory_store=store,
    consolidation_llm=llm,
)

# 执行一轮交互（可传入距离上次互动流逝的小时数，自动驱动状态与记忆衰减）
result = engine.step("今天有点累，不太想说话。", elapsed_hours=3.5)
print(result.reply)
print(result.trace.state_after)

# 空闲时间执行离线反思与记忆升格
report = engine.sleep_consolidate(elapsed_hours=24.0)
print(report.distilled_insights)
```

### 自定义状态插件

只需实现 `StatePlugin` 协议（`name`、`tick`、`on_event`、`emit_signals`、`snapshot`、`restore`），即可通过 `extra_plugin_registry` 挂载到任意实例，例如为自主智能体新增 `energy`（精力）、`curiosity`（好奇心）或 `boredom`（无聊驱力）插件。

---

## 仓库目录与分支规范

```text
openHuman/
├── openhuman/
│   ├── core/            # 5 大最小原语薄内核
│   ├── plugins/
│   │   ├── states/      # 可拔插状态维度插件
│   │   ├── memory/      # 可拔插记忆存储后端
│   │   └── llm/         # 可拔插模型、向量与感知分类器
│   ├── instances/       # 纯 JSON 实例配置与加载器
│   ├── config.py        # 零依赖 .env 与运行配置加载
│   └── cli.py           # CLI 入口
├── scripts/             # 演示脚本
├── tests/               # 单元测试与 20 轮双实例验收测试
└── docs/
    └── RESEARCH_AND_ARCHITECTURE.md  # 开源源码实测调研与架构边界决策
```

- **`master`**：稳定发布分支。
- **`develop`**：日常开发与功能集成分支。

---

## 依赖说明与开源致谢（Dependencies & Acknowledgments）

### 直接依赖的开源项目
- **[Pydantic](https://github.com/pydantic/pydantic)**（MIT License）：内核数据模型、配置与追踪结构的强类型校验。
- **[HTTPX](https://github.com/encode/httpx)**（BSD-3-Clause License）：轻量、无厂商锁定的 OpenAI 兼容 HTTP 对话与向量客户端。
- **[pytest](https://github.com/pytest-dev/pytest)**（MIT License）：自动化单元与双实例演化验收测试。
- **[Hatchling](https://github.com/pypa/hatch)**（MIT License）：PEP 517 构建后端。
- **Python `sqlite3`**（PSF License）：零外部依赖的本地记忆持久化存储。

### 架构调研参考与设计启发
我们在项目启动前对多款社区开源记忆与人格方案进行了源码级实测（详见 [docs/RESEARCH_AND_ARCHITECTURE.md](docs/RESEARCH_AND_ARCHITECTURE.md)），并向以下开源项目的核心设计思想致谢：
- **[Letta (`letta-ai/letta` / `letta-code`)](https://github.com/letta-ai/letta)**（Apache-2.0）：启发了本项目 `CORE / EPISODIC / SEMANTIC` 分层记忆与 **Sleep-time Compute（空闲离线反思沉淀）** 思想。
- **[Soul Protocol (`luishg/soul-protocol`)](https://github.com/luishg/soul-protocol)**（MIT）：启发了本项目 `Identity` 原语中的**分级可变性（Graduated Mutability）**、**显式冲突优先级裁决**与人类可读可迁移的人格种子理念。
- **[Mem0 (`mem0ai/mem0`)](https://github.com/mem0ai/mem0)**（Apache-2.0）与 **[Graphiti (`getzep/graphiti`)](https://github.com/getzep/graphiti)**（Apache-2.0）：作为记忆层接口设计与未来可拔插后端（外部事实记忆 / 离线双时序知识图谱）的重要工程参照。

---

## License

本项目基于 [MIT License](./LICENSE) 开源。
