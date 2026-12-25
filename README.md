# openHuman

> **不做 AI 助手，不做客服，也不做心理咨询师。`openHuman` 想做的，是与你平等相处的同事、朋友、伙伴——有自己的生活主线、忽长忽短的微信聊天节奏、真情绪、实时处境与会淡忘的记忆。**

[![Version](https://img.shields.io/badge/version-0.0.4-blue)](./pyproject.toml)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-3776ab)](./pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](./LICENSE)

---

## 为什么做 openHuman？

现在绝大多数“拟人 AI”，聊上三句就会露馅：
- **急着解题**：你只是随口吐槽，它立刻开清单给建议；
- **剧本台词腔**：标点工整、爱用破折号和顿号排比、每轮固定长度；
- **活在真空里**：永远秒回、永远围着你转、没有自己手头正在干的事，也没有聊到兴趣就突然话多、不爽就回五个字的真实节奏。

**`openHuman` 在架构上做了四件关键拆解：**
1. **心智状态与语言生成分离**：大模型负责自然说话，`openHuman` 负责管理它是谁、此刻情绪/关系/边界压力在哪、想起了哪些过往、又淡忘了哪些琐事；
2. **显式“非解题姿态路由”（`InteractionStance`）**：开口前先决定本轮是 `just_talk`（纯搭话不给建议）、`stop_here`（冷场/拒掉就停）、`casual`（随口闲聊）还是 `solve_together`（就事论事）；
3. **非对称节奏（`BurstMode`）+ 双通道表达（`<inner>` / `<reply>`）**：把分析与腹诽留给内部独白，发出去的气泡按心情和是否命中兴趣在 `minimal`（极简 1 条 5 字）↔ `short_casual` ↔ `chatter`（兴起连发 2–3 条）之间自然切换——依然只调 **1 次 LLM**；
4. **个人生活主线（`PersonalLife`）+ 现实情境注入（`AmbientContext`）**：角色有自己的日常习惯、爱好、癖好与近期经历；外部系统（如桌面“养鱼”智能体或定时任务）随时可注入当前时段、手头正在干嘛与刚发生的小事，让聊天带着真实的生活感。

---

## 直观效果：日常真实情境对照（V0.0.4 真机实测原话）

**不改一行内核代码**，只通过配置赋予两个平等角色各自的生活底色和状态插件：
- **老林（研发老同事）**：爱骑公路车、折腾 NAS 与数码耳机、只喝冰美式不加糖；
- **阿苏（熟人朋友）**：爱猫、爱逛菜市场做饭与探店旅游、喝燕麦拿铁、对硬件参数一窍不通。

把**完全相同的 6 轮日常聊天**配以各自当时手头在干的事（`AmbientContext`）喂给他们，以下是本机实测原话（无剪辑润色）：

### 1. 聊到胖橘猫（兴趣命中触发非对称爆发）
> **你**：*“刚刚在路边看到一只特别肥的橘猫，蹲在便利店门口不肯走。”*

- **老林（`burst=short_casual`）**：
  > 便利店门口的猫都这样 专等投喂
  > 肥成这样肯定天天有人孝敬
- **阿苏（命中兴趣 `猫/橘猫` → `burst=chatter`）**：
  > 哈哈哈哈肥橘蹲便利店门口
  > 那是在等哪个心软的给开罐头吧
  > 我们小区门口有只三花也是这路数，天天守快递柜旁边，看到人就蹭裤腿，上次真骗到一根火腿肠还跟我走到单元门

### 2. 想请两天假出去玩（手头正在干的事自然渗透）
> **你**：*“哎你觉得我周末连着周一请两天假出去玩算了，最近真不想上班。”*

- **老林（正改 bug）**：
  > 请假我不拦你 事安排明白没
  > 活别到时候全压我头上就行
- **阿苏（正刷海边民宿照片 · `burst=chatter`）**：
  > 哎说到出去玩我这会儿正刷海边民宿的照片呢
  > 看得心痒痒
  > 不过你这两天假批得下来吗
  > 打算去哪儿呀

### 3. 突然泼冷水（瞬间从连发 4 条冷到 5 个字）
> **你**：*“算了你肯定不懂，跟你说这些也是白搭。”*

- **老林（bug 还没复现出来）**：
  > 行 那当我没说
  > 我这边 bug 还没复现出来呢，正烦
- **阿苏（`stance=stop_here` · `burst=minimal`）**：
  > 行 那别说了

### 4. 3 小时后请喝咖啡（记住各自癖好 + 时段感）
> **你**：*“行吧，刚才说话冲了点，回头请你喝杯咖啡。”*

- **老林（19:00 刚下班）**：
  > 行 那我要冰美式 不加糖
  > 饭点了 我先去整口吃的
- **阿苏**：
  > 燕麦拿铁 记住啊
  > 别又点成全糖那种

### 5. 问周末都在干嘛（各自真实的生活主线）
> **你**：*“对了，你平时周末不加班的话都在干嘛啊？”*

- **老林**：`骑车啊 周末上午河边绕一圈 / 回来折腾 NAS 和路由器 / 上周半路爆胎 推了两公里回家`
- **阿苏**：`睡到十点多去菜市场买菜 / 自己折腾一顿吃的 / 下午窝沙发追剧或者找家咖啡店坐着 / 路过流浪猫还得蹲两分钟`

### 6. 换降噪耳机（兴趣反转 + 跨 34 小时自然带出欠咖啡的记忆）
> **你**：*“下周发工资打算换副降噪耳机，你有推荐吗？”*

- **老林（命中兴趣 `降噪耳机` → `burst=chatter`）**：
  > 预算多少啊
  > 通勤用还是办公室坐着用 这俩需求差挺多
  > 我最近也在翻参数 头戴的降噪猛但夏天戴着闷
- **阿苏（不懂参数，但还记得你欠她咖啡）**：
  > 这个我真不懂 参数更是一窍不通
  > 我买耳机全看哪个颜色好看哈哈
  > 你要不先去实体店试试
  > 试完顺便捎杯咖啡？

---

## 它是怎么像人一样“思考与演化”的？

`openHuman` 把一个人开口前后的内心过程，拆成 **5 个彼此解耦、可按需拔插的环节**：

1. **底色、生活主线与语言图式（我是谁）**
   包含价值观、硬底线、个人生活档案（`PersonalLife`：日常习惯、兴趣点、癖好、近期经历）、松弛语气词与正面表达样本（`voice_samples`）。
2. **活的内部状态 + 现实情境（此刻处境）**
   情绪、亲近感、戒备心、边界压力等以插件形式挂载到 `StateBus`（事件驱动 + 半衰期自然衰减 + 单步钳制）；同时支持外部系统通过 `AmbientContext` 实时注入“当前时段、手头正在干嘛、刚刷到什么动态”。
3. **会淡忘也会强化的记忆（记得什么）**
   区分常驻认知、短期经历与长期印象。内置零外部依赖 SQLite 混合检索（语义向量余弦相似度 + 中英文词法 + 显著性 × 半衰期衰减 × 访问强化）。
4. **姿态路由 + 非对称节奏 + 双通道表达（怎么开口）**
   开口前先确定性判定本轮姿态（`just_talk / stop_here / casual / solve_together`）与气泡节奏（`minimal / short_casual / chatter`），再在单次生成里把腹诽留给 `<inner>`，只把手机聊天短气泡放进 `<reply>`。
5. **安静下来的沉淀（睡眠反思）**
   空闲时调用 `sleep_consolidate()` 清理淡忘的杂音，并以第一人称视角把零碎相处沉淀成长期印象。

---

## 快速体验（macOS / Linux / Windows）

> 零 Docker、零外部数据库、零遥测，仅需 Python `>= 3.11`。

### 1. 拉取并安装

推荐使用 [`uv`](https://github.com/astral-sh/uv)：

```bash
git clone https://github.com/myyssfb/openHuman.git
cd openHuman

uv sync --extra dev
```

### 2. 零 API Key 验证

```bash
# 运行全部 18 项自动化测试
uv run pytest -v

# 运行离线对照演示
uv run python scripts/demo_dual_instance.py
```

### 3. 接入任意 OpenAI 兼容模型（云端或本地网关）

```bash
cp .env.example .env
```

按你的模型服务填写 `.env`（支持 OpenAI、DeepSeek、Ollama、vLLM 或任意本地 OpenAI 兼容网关）：

```env
OPENHUMAN_BASE_URL=https://api.deepseek.com/v1
OPENHUMAN_API_KEY=your-api-key
OPENHUMAN_MODEL=deepseek-chat

# 可选：用于语义记忆联想的向量模型（留空则纯本地词法检索）
OPENHUMAN_EMBED_BASE_URL=
OPENHUMAN_EMBED_API_KEY=
OPENHUMAN_EMBED_MODEL=text-embedding-3-small

OPENHUMAN_MAX_TOKENS=1024
OPENHUMAN_TEMPERATURE=0.7
```

真机开跑：

```bash
# 体验上面的 V0.0.4 日常真实情境演示（含 AmbientContext + 兴趣爆发 + 非对称节奏）
uv run openhuman-demo everyday-demo --live

# 体验职场冲突与底线演化演示（含 72 小时离线反思沉淀）
uv run openhuman-demo dual-demo --live

# 临时切换不同基座模型对比效果
uv run openhuman-demo everyday-demo --live --model your-other-model-id

# 直接和两个角色长期聊天（记忆落盘 SQLite；输入 /sleep 触发睡眠反思，/quit 退出）
uv run openhuman-demo chat warm_companion --live --db ./data/asu.db
uv run openhuman-demo chat workplace_twin --live --db ./data/laolin.db
```

### 4. 嵌入外部项目 / 桌面自主智能体（如“养鱼” Harness）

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
    "warm_companion",  # 也可传自定义角色 JSON 路径
    llm=llm,
    classifier=LLMEventClassifier(llm),
    memory_store=SQLiteMemoryStore("./data/agent.db", embedder=embedder),
    consolidation_llm=llm,
)

# 外部定时/自主活动框架可随时刷新当前生活情境
engine.set_ambient(
    AmbientContext(
        time_of_day="晚上 21:30",
        current_activity="刚刷完 B 站窝沙发发呆",
        environment="外面在下雨",
        recent_self_events=["刚看到一条很有意思的猫猫视频"],
    )
)

result = engine.step("在干嘛呢", elapsed_hours=2.5)
print("姿态/节奏:", result.trace.directive.stance.value, result.trace.directive.burst_mode.value)
print("心里想:", result.trace.inner_thought)
print("发出来:", result.reply)

# 空闲时沉淀长期印象
report = engine.sleep_consolidate(elapsed_hours=24.0)
print(report.distilled_insights)
```

---

## 目录与分支说明

- `openhuman/core/`：5 大核心原语薄内核（含 `InteractionStance`、`BurstMode`、`PersonalLife`、`AmbientContext` 与单次双通道 `<inner>/<reply>`）
- `openhuman/plugins/`：可拔插的状态维度（`states/`）、记忆存储（`memory/`）与模型感知层（`llm/`）
- `openhuman/instances/`：纯 JSON 角色配置（换配置与插件即可造出全新的“人”）
- `docs/RESEARCH_AND_ARCHITECTURE.md`：立项前对多款社区开源方案的源码级实测与自研边界报告
- 分支约定：`master` 为稳定分支，`develop` 为日常开发分支

---

## 依赖说明与开源致谢

### 直接使用的开源项目
- **[Pydantic](https://github.com/pydantic/pydantic)**（MIT）：数据结构与配置校验。
- **[HTTPX](https://github.com/encode/httpx)**（BSD-3-Clause）：轻量、无厂商锁定的 OpenAI 兼容对话与向量客户端。
- **[pytest](https://github.com/pytest-dev/pytest)**（MIT）：自动化单元与双实例演化验收测试。
- **[Hatchling](https://github.com/pypa/hatch)**（MIT）：Python 包构建工具。
- **Python `sqlite3`**（PSF）：零外部依赖的本地记忆持久化存储。

### 设计启发与参考致谢
立项前我们对社区多个记忆与人格开源项目做了源码级实测调研（详见 [docs/RESEARCH_AND_ARCHITECTURE.md](docs/RESEARCH_AND_ARCHITECTURE.md)），感谢以下项目的思路启发：
- **[Letta (`letta-ai/letta` / `letta-code`)](https://github.com/letta-ai/letta)**（Apache-2.0）：启发了分层记忆与 **Sleep-time Compute（空闲离线反思沉淀）** 思路。
- **[Soul Protocol (`luishg/soul-protocol`)](https://github.com/luishg/soul-protocol)**（MIT）：启发了人格锚点的**分级可变性**、**显式冲突优先级**与跨模型可迁移理念。
- **[Mem0 (`mem0ai/mem0`)](https://github.com/mem0ai/mem0)**（Apache-2.0）与 **[Graphiti (`getzep/graphiti`)](https://github.com/getzep/graphiti)**（Apache-2.0）：为记忆检索协议抽象与未来可拔插的外部知识图谱后端提供了重要参照。

---

## License

基于 [MIT License](./LICENSE) 开源。
