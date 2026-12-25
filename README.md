# openHuman

**轻量、可拔插的人格与认知运行时内核（Cognitive & Persona Runtime Engine）**

[![Version](https://img.shields.io/badge/version-0.0.4-blue)](./pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-3776ab)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](./LICENSE)

`openHuman` 将“组织语言的大模型”与“持续演化的心智状态”解耦，用于构建与用户**平等互动**、具备稳定性格、情绪惯性、个人生活主线与时间衰减记忆的对话主体。

它不绑定某一种上层产品——**同事/个人分身、朋友陪伴、游戏 NPC、桌面自主智能体（如“养鱼”类生态）**都可以运行在同一个薄内核之上，仅通过配置与插件区分。

---

## 核心解决的问题

仅靠一段系统提示词驱动大模型扮演角色，在长对话中通常会暴露三类典型问题：
1. **服务型助手惯性**：无论对方是在吐槽、发火还是闲聊，模型默认倾向于给建议、列清单、讨好道歉或追问引导；
2. **表达均质化与剧本腔**：句长均匀、爱用书面修辞和完整因果解释，缺少真人在即时通讯中忽长忽短的节奏感；
3. **无状态、无生活背景**：情绪与关系随窗口重置，缺少时间流逝感、个人日常主线与当下情境。

`openHuman` 通过外部确定性状态机 + 分层记忆 + 认知调制层，在**不增加主生成轮次（单次 LLM 调用）**的前提下，从系统机制上控制“怎么想、要不要解题、怎么说、以及说完后记住什么”。

---

## 核心机制与架构

```mermaid
flowchart LR
  IN["外部输入 + AmbientContext"] --> P1["感知分类\n(多意图事件)"]
  P1 --> P2["StateBus\n(可拔插状态 & 时间衰减)"]
  P2 --> P3["MemoryStore\n(分层语义检索 & 遗忘曲线)"]
  P3 --> P4["Modulator\n(姿态路由 + 非对称节奏)"]
  P4 --> P5["单次 LLM 双通道生成\n(<inner> 思考 / <reply> 出口)"]
  P5 --> P6["情节记录\n& 离线睡眠反思沉淀"]
```

| 核心环节 | 带来的交互体感 | 对应模块与机制 |
| :--- | :--- | :--- |
| **身份与生活档案** | 性格稳定不漂移，聊到周末或爱好有真实个人细节，懂的能聊、不懂直说 | `Identity` + `PersonalLife`（习惯、兴趣、癖好、近期经历）+ 正面表达样本 `voice_samples` |
| **可拔插动态状态** | 情绪、亲近度、防备心、边界压力随事件推进，并随时间流逝按半衰期平复 | `StateBus` + `StatePlugin` 协议（内置 `mood`、`relationship`、`work_boundary`，按需拔插） |
| **实时情境注入** | 回复自然带出当前时段、手头正在干的事与外部新鲜事，不再活在真空里 | `AmbientContext`（支持 `engine.set_ambient()` 或单轮传入，方便对接自主调度框架） |
| **姿态路由与非对称节奏** | 吐槽时不硬给建议，越界时说完就停；不爽回几个字，聊到兴趣突然连发几条 | `InteractionStance`（`just_talk / stop_here / casual / solve_together`）+ `BurstMode`（`minimal / short_casual / chatter`） |
| **双通道表达** | 内部权衡与腹诽留给观测日志和记忆，对外只输出自然简短的聊天短气泡 | 单次生成拆分 `<inner>`（进 `TurnTrace`）与 `<reply>`（进对话历史） |
| **分层记忆与离线反思** | 重要事件留得久、琐事自然淡忘；空闲时归纳第一人称长期印象，不拖慢聊天 | `SQLiteMemoryStore`（语义向量 + 词法 + 半衰期衰减）+ `Consolidator.sleep_consolidate()` |

---

## 实测效果对比（不改内核，仅换配置与插件）

以下均来自本机实测原话（`everyday-demo --live`）。两个实例共享同一套内核，仅挂载不同插件与个人档案：**老林**（研发同事：爱骑车/数码/冰美式，挂 `work_boundary`）与 **阿苏**（熟人朋友：爱猫/探店/燕麦拿铁，挂 `mood` + `relationship`）：

| 场景输入 | 老林（研发同事） | 阿苏（熟人朋友） | 触发机制 |
| :--- | :--- | :--- | :--- |
| **路边看到一只很肥的橘猫蹲在便利店门口** | `便利店门口的猫都这样 专等投喂` / `肥成这样肯定天天有人孝敬` | `哈哈哈哈肥橘蹲便利店门口` / `那是在等哪个心软的给开罐头吧` / `我们小区门口有只三花也是这路数...` | 阿苏命中兴趣 `橘猫`，自动切为 `chatter` 展开个人经历；老林保持 `short_casual` |
| **算了你肯定不懂，跟你说这些也是白搭** | `行 那当我没说` / `我这边 bug 还没复现出来呢，正烦` | `行 那别说了` | 触发边界与 `stop_here` + `minimal`：瞬间收敛为短句，无讨好、无说教；老林自然带出当前手头的 `AmbientContext` |
| **下周发工资打算换副降噪耳机，有推荐吗** | `预算多少啊` / `通勤用还是办公室坐着用 这俩需求差挺多` / `我最近也在翻参数 头戴的降噪猛但夏天戴着闷` | `这个我真不懂 参数更是一窍不通` / `我买耳机全看哪个颜色好看哈哈` / `试完顺便捎杯咖啡？` | 兴趣反转由老林切 `chatter`；阿苏坦承不懂，并跨 34 小时自然召回前序“请喝咖啡”记忆 |

---

## 适用形态

| 上层形态 | 典型配置方式 |
| :--- | :--- |
| **平级同事 / 个人分身** | 挂载 `work_boundary`，配置专业边界、表达节奏与事实优先视角 |
| **朋友 / 情感陪伴** | 挂载 `mood` + `relationship`，经历升温、摩擦、冷场与自然修复 |
| **游戏 NPC** | 为角色配置独立生活档案、立场地带与衰减记忆，跨天交互自然演化 |
| **桌面自主智能体（如“养鱼”）** | 将定时日程、精力条、刚刷完的动态写入 `AmbientContext` 与自定义驱力插件 |

---

## 快速开始（macOS / Linux / Windows）

零 Docker、零外部数据库、零遥测，仅依赖 Python `>= 3.11`、`pydantic`、`httpx` 与标准库 `sqlite3`。

### 1. 安装与离线验收

推荐使用 [`uv`](https://github.com/astral-sh/uv)：

```bash
git clone https://github.com/myyssfb/openHuman.git
cd openHuman

uv sync --extra dev
uv run pytest -v                          # 运行全部 18 项单元测试
uv run python scripts/demo_dual_instance.py  # 零 API Key 确定性对照演示
```

### 2. 接入 OpenAI 兼容模型

复制模板为 `.env`（已被 `.gitignore` 忽略）：

```bash
cp .env.example .env
```

```env
OPENHUMAN_BASE_URL=https://api.deepseek.com/v1
OPENHUMAN_API_KEY=your-api-key
OPENHUMAN_MODEL=deepseek-chat

# 可选：语义记忆检索模型（留空则自动使用纯本地词法检索）
OPENHUMAN_EMBED_BASE_URL=
OPENHUMAN_EMBED_API_KEY=
OPENHUMAN_EMBED_MODEL=text-embedding-3-small

OPENHUMAN_MAX_TOKENS=1024
OPENHUMAN_TEMPERATURE=0.7
```

运行真机演示或交互聊天：

```bash
# 日常情境对照演示（AmbientContext + 兴趣触发 + 非对称节奏）
uv run openhuman-demo everyday-demo --live

# 职场冲突、底线演化与 72 小时离线反思演示
uv run openhuman-demo dual-demo --live

# 切换模型横向对比
uv run openhuman-demo everyday-demo --live --model your-other-model-id

# 交互聊天（记忆持久化至本地 SQLite；输入 /sleep 触发离线反思，/quit 退出）
uv run openhuman-demo chat warm_companion --live --db ./data/asu.db
uv run openhuman-demo chat workplace_twin --live --db ./data/laolin.db
```

### 3. Python 嵌入示例

```python
from openhuman import AmbientContext, RuntimeSettings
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

engine = build_engine_from_config(
    "warm_companion",  # 支持内置实例名或自定义角色 JSON 路径
    llm=llm,
    classifier=LLMEventClassifier(llm),
    memory_store=SQLiteMemoryStore("./data/agent.db", embedder=embedder),
    consolidation_llm=llm,
)

# 外部调度/自主框架可随时注入当下时段与生活动态
engine.set_ambient(
    AmbientContext(
        time_of_day="晚上 21:30",
        current_activity="刚刷完视频窝沙发发呆",
        environment="外面在下雨",
        recent_self_events=["刚看到一条很有意思的猫猫视频"],
    )
)

result = engine.step("在干嘛呢", elapsed_hours=2.5)
print("姿态/节奏:", result.trace.directive.stance.value, result.trace.directive.burst_mode.value)
print("内部思考:", result.trace.inner_thought)
print("对外回复:", result.reply)

# 空闲期执行离线反思与记忆升格
report = engine.sleep_consolidate(elapsed_hours=24.0)
print(report.distilled_insights)
```

---

## 目录结构与分支规范

```text
openHuman/
├── openhuman/
│   ├── core/            # 5 大核心原语薄内核（不含具体业务维度）
│   ├── plugins/
│   │   ├── states/      # 可拔插状态插件（mood / relationship / work_boundary）
│   │   ├── memory/      # 可拔插记忆存储（内置 SQLite 混合衰减存储）
│   │   └── llm/         # 可拔插对话、向量与感知分类器
│   ├── instances/       # 纯 JSON 角色配置与加载器
│   ├── config.py        # 零依赖 .env 配置加载
│   └── cli.py           # CLI 入口
├── scripts/             # 演示脚本
├── tests/               # 单元测试与双实例演化验收测试
└── docs/
    └── RESEARCH_AND_ARCHITECTURE.md  # 开源方案源码级实测调研与自研边界报告
```

- **`master`**：稳定版本分支
- **`develop`**：日常开发与实验分支

---

## 依赖说明与开源致谢

### 直接依赖
- **[Pydantic](https://github.com/pydantic/pydantic)**（MIT）：数据结构与配置校验。
- **[HTTPX](https://github.com/encode/httpx)**（BSD-3-Clause）：轻量、无厂商锁定的 OpenAI 兼容对话与向量客户端。
- **[pytest](https://github.com/pytest-dev/pytest)**（MIT）：自动化单元与双实例演化验收测试。
- **[Hatchling](https://github.com/pypa/hatch)**（MIT）：Python 包构建工具。
- **Python `sqlite3`**（PSF）：本地零依赖记忆持久化存储。

### 调研参考与设计致谢
立项前对社区多款记忆与人格项目进行了源码级实测评估（详见 [docs/RESEARCH_AND_ARCHITECTURE.md](docs/RESEARCH_AND_ARCHITECTURE.md)），感谢以下项目的思路启发：
- **[Letta (`letta-ai/letta` / `letta-code`)](https://github.com/letta-ai/letta)**（Apache-2.0）：分层记忆与 **Sleep-time Compute（离线反思沉淀）** 范式。
- **[Soul Protocol (`luishg/soul-protocol`)](https://github.com/luishg/soul-protocol)**（MIT）：人格锚点的**分级可变性**、**显式冲突优先级**与跨模型可迁移理念。
- **[Mem0 (`mem0ai/mem0`)](https://github.com/mem0ai/mem0)**（Apache-2.0）与 **[Graphiti (`getzep/graphiti`)](https://github.com/getzep/graphiti)**（Apache-2.0）：记忆存储抽象与未来可拔插外部知识图谱后端的工程参照。

---

## License

基于 [MIT License](./LICENSE) 开源。
