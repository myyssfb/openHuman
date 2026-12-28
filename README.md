# openHuman

**轻量、可拔插的内驱认知运行时内核（Endogenous Cognitive Runtime Engine）**

[![Version](https://img.shields.io/badge/version-0.1.0-blue)](./pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-3776ab)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](./LICENSE)

`openHuman` 是一个领域无关、媒介无关的**薄运行核心**：它把“组织语言的大模型”与“持续演化的心智状态”拆开，让 AI 主体拥有稳定的底色、动态起伏的情绪与驱力、会遗忘也会反哺心态的记忆，以及**无人对话时也能自主运转的内驱心跳**。

它不是某个特定的聊天机器人或角色扮演脚本——**自主探索主体（如桌面“养鱼”智能体）、平级同事分身、微信熟朋友、游戏 NPC**，都是插上不同插件后运行在同一个内核上的不同实例。

---

## 核心双循环架构

`openHuman` 的内核只维护两个干净的主循环，本身不写死任何具体人格维度或聊天软件格式：

1. **交互循环 `step(input, elapsed_hours)`**：收到外界信息时，经历 `感知分类 → 状态更新 → 记忆召回与心态偏移 → 认知姿态调制 → 外层媒介渲染 → 单次双通道生成 (<inner>/<reply>) → 记忆与状态落盘`。
2. **自主心跳循环 `pulse(elapsed_hours)`**：**没人说话时**，外部定时器只需周期性推进时钟，内核自动评估内部驱力与未闭合记忆，自主决定：
   - **`SILENT`**：驱力未达阈值，保持安静发呆（零 LLM 调用）；
   - **`REFLECT`**：精力偏低或静置足够久，触发离线睡眠记忆整理与沉淀；
   - **`INITIATE`**：好奇心或连接欲攒够了，主动产生一段内部思考并开口/触发动作。
3. **旁路心智模式（Sidecar：`observe()` + `render_system_context()`）**：当外部宿主采用低延迟实时语音模型（如 Qwen-Omni-Realtime、GPT Realtime、Gemini Live）或游戏引擎直出回复时，`openHuman` 不挡在热路径前，而是异步接收双边转写更新心情/关系/记忆，并实时渲染最新心智上下文热注入外部会话；`pulse(generate=False)` 也可直接吐出主动开口提示给外部发声端。

```mermaid
flowchart TB
  subgraph Kernel["openHuman 薄内核 (领域无关 · 媒介无关)"]
    ID["Identity\n稳定底色与连续认知参数"]
    SB["StateBus\n状态衰减 + 内驱冲动汇总"]
    MB["MemoryBias\n记忆反哺心态偏移"]
    MOD["Modulator\n姿态仲裁 + 自主决策"]
    DB["SQLite 持久化\n记忆 + 状态 + 历史重启续接"]
  end

  P1["1. 状态与驱力插件"] --> SB
  P2["2. 记忆调制插件"] --> MB
  P3["3. 表达与媒介插件"] --> MOD
  P4["4. 记忆与存档插件"] --> DB
  P5["5. 外部插件插槽\nmodule.path:ClassName"] -.-> Kernel
```

---

## 5 类插件说明（通俗版）

把 `openHuman` 内核想象成一个**“空的神经中枢”**——它本身不预设这是同事、朋友还是电子宠物，你想要什么样的主体，就往中枢上插对应的模块：

| 插件类型 | 通俗理解 | 具体管什么 | 内置模块 |
| :--- | :--- | :--- | :--- |
| **1. 状态与驱力插件**<br>`StatePlugin` | **内分泌与心情表** | 管此刻的情绪、亲近度、边界压力、精力、无聊感与好奇心；会随事件波动、随时间自然平复；没人理它时，攒起来的驱力会推动它自主开口或休整。 | `mood`、`relationship`、`work_boundary`、`vitality_drive` |
| **2. 记忆调制插件**<br>`MemoryBiasPlugin` | **“一朝被蛇咬”的心态滤镜** | 不只是把旧聊天记录翻出来看，而是把过往经历折算成当下的心态偏移（例如近期反复冲突会自动拉高防备与审慎度，信任积累会带来缓冲，未闭合线索会持续被记挂）。 | `default_memory_bias` |
| **3. 表达与媒介插件**<br>`SurfacePlugin` | **不同场合的嘴** | 彻底把“怎么说话”从内核剥离出去。同一个内心判断，插 `neutral` 就是清爽中立的表达；插 `im_bubble` 就自动带上个人生活档案、口癖与微信/飞书式忽长忽短的气泡节奏；插 `voice` 就是适配实时语音通话的短句口语与打断规则。 | `neutral`（中立默认）、`im_bubble`（IM 短气泡）、`voice`（实时口语，零音频依赖） |
| **4. 记忆与存档插件**<br>`MemoryStore` | **海马体 + 存档盘** | 管三层记忆（常驻信念 / 近期经历 / 长期印象）的语义检索与遗忘曲线，并把当前情绪、关系、时钟、近期对话全部存盘——进程重启后 100% 续接，不会一睁眼失忆。 | `SQLiteMemoryStore`（本地单文件，零外部库） |
| **5. 外部插件加载器**<br>`PluginRegistry` | **USB 扩展插槽** | 让你在自己的外部项目（如桌面“养鱼”框架）里写的新插件也能即插即用：不用改 `openHuman` 源码，在配置里写 `"你的包.模块:插件类"` 或代码里调 `engine.use(...)` 就能挂载。 | `PluginRegistry` + `engine.use()` / `unplug()` |

---

## 实测效果：同一个内核，两种完全不同的形态

### 形态 A：自主内驱心跳（实例「十五」· `neutral` 表达 + `vitality_drive` + `mood`）
先丢给它一句 *“最近我在琢磨怎么做一个真正内驱的人格系统，先丢给你个念头，晚点再聊”*，之后 **25 小时完全不输入任何话**，只定时调 `engine.pulse()`（本机真机实测）：
- **`+1h` / `+5h`**：`action=SILENT` —— 驱力未达阈值，保持安静，**零模型调用**；
- **`+11h`**：`action=INITIATE`（`curiosity_explore` 达到 `0.65`）—— 自己浮现思考并主动开口：
  > *“今晚没人说话，白天那个‘真正内驱’的念头还悬着……卡住我的第一层是：内驱如果需要一个外部判据来确认‘我真的是自主的’，那它就已经不是自主了……第二层更麻烦：真正的内驱应该允许‘什么都不想做’。”*
- **`+25h`**：`action=INITIATE`（静置 14 小时后 `social_connection` 达到 `0.76`）—— 不再硬凑观点，而是如实表达连接欲：
  > *“安静了一阵，心里有点想搭句话，不算什么新结论……你那边最近怎么样？不用接昨晚的话头，随便聊点别的也行。”*

### 形态 B：挂载 IM 媒介插件的日常平等互动（`im_bubble` 表达）
同一内核换挂 `im_bubble` 插件与不同状态维度（**老林**挂 `work_boundary`，**阿苏**挂 `mood + relationship + vitality_drive`）：

| 场景输入 | 老林（研发同事） | 阿苏（熟人朋友） | 背后机制 |
| :--- | :--- | :--- | :--- |
| 路边看到一只很肥的橘猫蹲在便利店门口 | `便利店门口的猫都这样 专等投喂` / `肥成这样肯定天天有人孝敬` | `哈哈哈哈肥橘蹲便利店门口` / `那是在等哪个心软的给开罐头吧` / `我们小区门口有只三花也是这路数...` | `im_bubble` 命中个人兴趣 `橘猫`，拉高投入度展开连发 |
| 算了你肯定不懂，跟你说这些也是白搭 | `行 那当我没说` / `我这边 bug 还没复现出来呢，正烦` | `行 那别说了` | 触发 `stop_here` + 低投入度：瞬间冷场收尾，无讨好、无说教 |
| 下周发工资打算换副降噪耳机，有推荐吗 | `预算多少啊` / `通勤用还是办公室坐着用...` / `头戴的降噪猛但夏天戴着闷` | `这个我真不懂 参数更是一窍不通` / `试完顺便捎杯咖啡？` | 兴趣反转由老林展开；阿苏坦承不懂并自然召回 34 小时前“请喝咖啡”记忆 |

---

## 快速开始（macOS / Linux / Windows）

零 Docker、零外部数据库、零遥测，仅依赖 Python `>= 3.11`、`pydantic`、`httpx` 与标准库 `sqlite3`。

### 1. 拉取与离线验收

推荐使用 [`uv`](https://github.com/astral-sh/uv)：

```bash
git clone https://github.com/myyssfb/openHuman.git
cd openHuman

uv sync --extra dev
uv run pytest -v                              # 运行全部 29 项单元测试
uv run openhuman-demo pulse-demo              # 零 Key 验证自主心跳闭环
uv run python scripts/demo_dual_instance.py   # 零 Key 验证双实例分化
```

### 2. 接入 OpenAI 兼容模型

```bash
cp .env.example .env
```

按你的模型服务填写 `.env`（支持 OpenAI、DeepSeek、Ollama、vLLM 或任意本地 OpenAI 兼容网关）：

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

运行真机演示或持久化聊天：

```bash
# 1. 自主内驱心跳演示（无用户输入时的 SILENT / INITIATE / REFLECT）
uv run openhuman-demo pulse-demo --live

# 2. 日常 IM 媒介插件对照演示（AmbientContext + 兴趣爆发 + 非对称节奏）
uv run openhuman-demo everyday-demo --live

# 3. 职场冲突与 72 小时睡眠反思演示
uv run openhuman-demo dual-demo --live

# 4. 持久化交互聊天（重启后自动续接时钟、状态、对话历史与记忆；支持 /pulse、/sleep、/quit）
uv run openhuman-demo chat warm_companion --live --db ./data/asu.db
uv run openhuman-demo chat autonomous_agent --live --db ./data/shiwu.db
```

### 3. 嵌入外部项目 / 自主智能体宿主（Python 示例）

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

# 传入 SQLite 路径并开启 auto_persist，重启后自动续接全部记忆与状态
engine = build_engine_from_config(
    "autonomous_agent",  # 支持内置实例名或自定义 JSON 路径
    llm=llm,
    classifier=LLMEventClassifier(llm),
    memory_store=SQLiteMemoryStore("./data/agent.db", embedder=embedder),
    consolidation_llm=llm,
    auto_persist=True,
    auto_load=True,
)

# 随时注入外部宿主的实时环境与动态
engine.set_ambient(
    AmbientContext(
        time_of_day="晚上 21:30",
        current_activity="刚刷完几条帖子发呆",
        recent_self_events=["看到一条讨论长期记忆衰减的帖子"],
    )
)

# 1) 有人说话时：走交互循环
turn = engine.step("今天有想到什么吗", elapsed_hours=1.5)
print("心里想:", turn.trace.inner_thought)
print("发出来:", turn.reply)

# 2) 没人说话时：由外部定时器触发自主心跳
pulse = engine.pulse(elapsed_hours=6.0)
print("自主决策:", pulse.action.value, pulse.content)
```

> **挂载外部自定义插件**：只需实现 `StatePlugin` / `SurfacePlugin` / `MemoryBiasPlugin` 协议，然后在代码里调 `engine.use(MyPlugin())`，或在角色 JSON 里直接填 `"name": "your_pkg.plugins:YourPluginClass"` 即可自动加载。

---

## 目录结构与分支规范

```text
openHuman/
├── openhuman/
│   ├── core/            # 净化后的中立薄内核（Identity / StateBus / MemoryBias / Surface / Modulator / Consolidator / PluginRegistry）
│   ├── plugins/
│   │   ├── states/      # 状态与驱力插件（mood / relationship / work_boundary / vitality_drive）
│   │   ├── bias/        # 记忆调制插件（default_memory_bias）
│   │   ├── surfaces/    # 表达与媒介插件（neutral / im_bubble）
│   │   ├── memory/      # 记忆与全状态存档插件（SQLiteMemoryStore）
│   │   └── llm/         # 模型、向量与感知分类插件
│   ├── instances/       # 声明式角色配置（autonomous_agent / workplace_twin / warm_companion）
│   ├── config.py        # 零依赖 .env 配置加载
│   └── cli.py           # CLI 入口
├── scripts/             # 演示脚本
├── tests/               # 23 项单元与集成验收测试
└── docs/
    └── RESEARCH_AND_ARCHITECTURE.md  # 立项前开源方案源码级实测调研报告
```

- **`master`**：稳定版本分支
- **`develop`**：日常开发与实验分支

---

## 依赖说明与开源致谢

### 直接依赖
- **[Pydantic](https://github.com/pydantic/pydantic)**（MIT）：数据结构与配置校验。
- **[HTTPX](https://github.com/encode/httpx)**（BSD-3-Clause）：轻量、无厂商锁定的 OpenAI 兼容对话与向量客户端。
- **[pytest](https://github.com/pytest-dev/pytest)**（MIT）：自动化单元与演化验收测试。
- **[Hatchling](https://github.com/pypa/hatch)**（MIT）：Python 包构建工具。
- **Python `sqlite3`**（PSF）：本地零依赖记忆与状态持久化存储。

### 调研参考与设计致谢
立项前对社区多款记忆与人格项目进行了源码级实测评估（详见 [docs/RESEARCH_AND_ARCHITECTURE.md](docs/RESEARCH_AND_ARCHITECTURE.md)），感谢以下项目的思路启发：
- **[Letta (`letta-ai/letta` / `letta-code`)](https://github.com/letta-ai/letta)**（Apache-2.0）：分层记忆与 **Sleep-time Compute（离线反思沉淀）** 范式。
- **[Soul Protocol (`luishg/soul-protocol`)](https://github.com/luishg/soul-protocol)**（MIT）：人格锚点的**分级可变性**、**显式冲突优先级**与跨模型可迁移理念。
- **[Mem0 (`mem0ai/mem0`)](https://github.com/mem0ai/mem0)**（Apache-2.0）与 **[Graphiti (`getzep/graphiti`)](https://github.com/getzep/graphiti)**（Apache-2.0）：记忆存储抽象与未来可拔插外部知识图谱后端的工程参照。

---

## License

基于 [MIT License](./LICENSE) 开源。
