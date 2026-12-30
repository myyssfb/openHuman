# openHuman 开源调研实测与 V0.0.1 架构决策

> 所有结论均基于 `research/` 目录下实际浅克隆后的源码与依赖清单核验（2026-12-25），不采信二手搜索摘要。

---

## 一、开源候选实测核验结论

| 候选项目 | 本地实测路径 | 真实形态与源码核验 | 能否直接用？ | 最终决策 |
| :--- | :--- | :--- | :--- | :--- |
| **`mem0ai/mem0`** (`v2.2.1`, Apache-2.0) | `research/mem0` | 成熟 Python/TS 记忆库（421 `.py`），支持本地 Qdrant（无需 Docker）+ SQLite 历史。**但实测 `mem0/memory/notices.py`（L129-133）明确写死：OSS 版本不支持 `decay`（遗忘衰减）与 `timestamp`/`reference_date`（时序检索），仅限付费云端；且含 PostHog 遥测与远程 notice 拉取。** | **部分可用**（仅作基础向量记忆，缺衰减与时序） | **不作为内核底座**；保留 `MemoryStore` 接口，未来可按需写可选适配器插件。 |
| **`getzep/graphiti`** (`v1.0.1`, Apache-2.0) | `research/graphiti` | 严肃的双时序知识图谱库（356 `.py`），支持 Neo4j / FalkorDB / Relate。**但实测 `graphiti_core/graphiti.py`（L1558-1628）显示：单次 `add_episode` 触发 4+ 轮 LLM 抽取/消歧/属性水合调用，延迟与 token 成本高，且依赖图数据库驱动。** | **真实可用，但过重**（绝不能放进实时聊天热路径） | **V0.0.1 不引入**；定位为 V0.2+ 的异步离线图谱沉淀插件（`ConsolidationPlugin`）。 |
| **`letta-ai/letta`** | `research/letta` | **实测主分支已精简为 12 个文件（0 行 Python 代码）**，`README.md` 声明核心代码已迁移至 TypeScript 运行时 `letta-ai/letta-code`（完整 Agent OS / App Server），旧 Python 服务端已归档。 | **不能作为轻量 Python 库嵌入** | **不复用代码，只吸收思想**：Core Memory 与 Episodic/Archival 分层 + Sleep-time Compute（离线反思沉淀）。 |
| **`gnipbao/OpenHer`** | `research/OpenHer` | **实测打假**：并非网传的“神经驱力/人格引擎”，而是基于 MOSS-Live 1.1 + SoulX-FlashHead + Vidu 的 **全双工音视频数字人 + 抖音直播推流工作台**（仅 58 文件），不含认知状态机代码。 | **不可用**（属于上层音视频外壳，非认知内核） | **剔除**。 |
| **`luishg/soul-protocol`** | `research/soul-protocol` | 纯 Markdown 文件规范与静态官网（62 文件，43 `.md`，0 行运行时代码）。 | **无代码可复用，但规范清晰** | **吸收 3 条设计原则**：分级可变性、显式冲突优先级裁决、人类可读可迁移的 Identity 种子格式。 |

---

## 二、复用 vs 自研边界（实事求是）

### 直接复用的成熟开源件（仅选极简、零坑、Apache/MIT 许可）
1. **`pydantic >= 2.10`**：严格约束 `Identity`、`MemoryItem`、`StateSnapshot`、`ModulationDirective`、`TurnTrace` 的数据结构与校验。
2. **`httpx >= 0.28`**：统一对接所有 OpenAI-compatible 模型接口（DeepSeek / OpenAI / Qwen / Ollama / vLLM），不绑死重型厂商 SDK。
3. **Python 标准库 `sqlite3`**：零外部服务、零 Docker、Windows 原生稳定的持久化存储。
4. **`pytest >= 8.0`**：内核行为与双实例演化对照自动化验证。

### 必须自研的核心部分
1. **薄内核（`openhuman/core/`）**：5 个最小原语（`Identity`、`StateBus`、`MemoryStore`、`Modulator`、`Consolidator`），**内核不写死任何具体业务维度（不写死好感度、不写死大五公式、不写死职场/伴侣逻辑）**。
2. **可拔插状态总线与维度插件（`openhuman/plugins/states/`）**：把情绪、关系、职场边界等做成独立可拔插模块，统一遵循 `StatePlugin` 协议（衰减 + 事件更新 + 边界钳制 + 调制信号输出）。
3. **分层衰减记忆默认实现（`openhuman/plugins/memory/sqlite_store.py`）**：原生实现 `episodic / semantic / core` 三层记忆 + 显著性加权 + 半衰期时间衰减 + 访问强化，填补 `mem0` OSS 缺失的核心能力。
4. **双实例对照验证（`openhuman/instances/` + `scripts/demo_dual_instance.py`）**：用“不改一行内核代码、仅换配置与插件”的方式，证明内核能同时驱动差异极大的上层形态。

---

## 三、单项目 vs 拆分独立项目决策

**V0.0.1 结论：保持单个项目（单仓模块化），不拆分多仓库。**

- **原因**：5 大原语之间的 Protocol 合同还在早期演进期，此时拆多项目只会增加联调与版本同步成本，没有实际收益。
- **可拔插保障**：在单仓内通过严格的目录隔离与 Python `Protocol` 接口解耦：
  ```text
  openhuman/
  ├── core/              # 薄内核：只依赖 pydantic + stdlib，不含具体领域维度
  ├── plugins/
  │   ├── states/        # 可拔插状态维度（mood / relationship / work_boundary）
  │   ├── memory/        # 可拔插记忆后端（内置 SQLite 衰减记忆，预留 mem0/graphiti 扩展位）
  │   └── llm/           # 可拔插模型后端（OpenAI-compatible + 确定性 Mock）
  └── instances/         # 纯配置实例（workplace_twin / warm_companion）
  ```
- **未来何时独立拆项目？** 仅当出现重依赖或独立部署需求时（例如：接入 `Graphiti + Neo4j` 独立记忆服务、或独立语音/IM 外壳网关），再按对应 Protocol 拆出独立子项目。

---

## 四、第二阶段竞品源码级核验（2026-12-30：`Miru` / `Noema` / `sophon-realtime`）

> 所有结论均直接核验 `research/` 下浅克隆源码与具体行号，不采信 README 宣传口径。

| 竞品项目 | 许可与技术栈 | 源码核验真实状况 | 值得吸收的设计 | 必须避开的坑 |
| :--- | :--- | :--- | :--- | :--- |
| **`kiyotakali/Miru`** (`research/Miru`) | Apache-2.0；Python Flask (`app.py` 4,914 LOC, `core.py` 3,900 LOC) + JSON/Markdown 文件存储，无 SQLite/向量 | 1) **关系系统已实删**：`miru_emotion.py:57-61, 331-351` 因单调饱和锁死 `1.0`，现写死 `{"closeness": 1.0, "trust": 1.0}`；<br>2) **情绪纯 prompt 注入且线上绕过惯性**：`attention_engine.py:1932-1938` 直接用 LLM 输出覆写 `valence/arousal`，且代码中无任何情绪门控行为分支；<br>3) **静默心跳高消耗**：即使用户睡眠/离线，`AttentionEngine` 仍每 1–15 分钟调一次大上下文 LLM（约 120 次/天/人），且无代码级防打扰门控；<br>4) 所有心智模块强耦合 `flask.g` 与 `app.app_context()`。 | 1) 多级非对话世界信号过滤（`sig=2` 仅更新状态不污染记忆，`sig>=3` 经 Jaccard 去重入记忆）；<br>2) **主动发起反馈与未回复冷却**（`proactive_cadence` 防止连续无人理睬时刷屏）；<br>3) 权威身份隔离，禁止把自身回复反写为事实记忆。 | 1) Web 框架全局上下文侵入内核；<br>2) 静默期高频 LLM 轮询；<br>3) 纯 prompt 情绪与线性无阻尼的关系值（必饱和）。 |
| **`HappyFox001/Noema`** (`research/Noema`) | **AGPL-3.0-only**（禁止抄代码，仅参考架构思路）；TS/Electron + `onnxruntime-node` + `better-sqlite3` | 1) **无动态情绪/关系状态机**：`character-profile/index.ts:341-345` 把 `intimacy/trust` 写死为 `0.6` 从未更新，`EmotionalRuntime`（`emotional-runtime.ts:25-48`）只是无状态打包器；<br>2) **记忆检索未实现查询**：`MemoryEngine.retrieve(_query)`（`memory/index.ts:199-207`）完全忽略 `_query`，无向量/FTS/衰减，且每轮全表 `DELETE` + 字符串拼接重插；<br>3) **无自主主动对话**（仅支持后台工具任务进度播报）；<br>4) **语音工程扎实**：Silero VAD + Smart Turn ONNX 语义端点 + 400ms 持续说话防误打断 + 多泳道可打断管道。 | 1) **被打断记忆（Speaking Interruption Awareness）**：记录半截被打断的发言并注入下一轮上下文，让主体自然承接而非复读；<br>2) 情绪层与后台任务层分离（打断说话不杀后台任务）。 | 1) AGPL-3.0 代码直接复用；<br>2) 忽略查询词的假检索与每轮全表重写 SQLite；<br>3) 静态假情绪字段。 |
| **`adventists-ai/sophon-realtime`** (`research/sophon-realtime`) | Apache-2.0；端到端全双工语音模型（`DuplexJev` + `Qwen3-ASR` Ear + `Sophon-TTS-Flash`）+ OpenAI Realtime `/v1/realtime` 网关 | 1) 中英文第一梯队，自带全双工打断；<br>2) **Mac MLX 硬件门槛高**：v2 29B 常驻 ~20–24 GB 内存（作者标注未在 32 GB Mac 上验证，实用需 48 GB+ Max/Ultra），仅 v1 4B（~11 GB）能跑在 16 GB Mac；<br>3) **v2 MLX 旁路短板**：`MlxV2Adapter.set_instructions()`（`mlx_v2_adapter.py:495-496`）在未开 tools 时**静默忽略 `session.update` 的 `instructions`** 却仍返回 `session.updated`；且 Mac MLX `/v1/realtime` 丢弃文本 `conversation.item.create`、`say()` 返回 `False`（无法由 Sidecar 触发主动开口）；<br>4) 单进程仅支持 1 路并发，无内置 AEC，且频繁改写 `instructions` 会击穿 KV 前缀缓存。 | 1) **KV 前缀缓存友好**：稳定底色前置、动态状态后置，且仅在心智上下文发生实质变化时再推 `session.update`；<br>2) 后续可作为 48GB+ Mac 或 CUDA GPU 的实验性离线提供方。 | 现阶段不适合作为普通 16–32 GB Mac 开发机的默认离线语音后端。 |

### 本阶段审计得出的 `openHuman` 候选演进方向（暂未改动代码，待确认优先级）
1. **关系紧张/防备门控 + 未回复退避（`pulse()` 真克制）**：当 `relationship` 张力过高或 `mood` 防备偏高时，代码级强制拦截 `social_connection` 主动打扰（零 LLM 调用）；连续主动开口无人回应时自动抬高阈值并暂停刷屏。
2. **通用非对话世界感知（`WorldSignal` + `perceive_world()`）**：传感器无关的多级信号过滤（`sig=1` 丢弃、`sig=2` 仅扰动状态不污染记忆、`sig>=3` 经 Jaccard 去重入记忆），让桌面看屏、日程、IoT、游戏事件都能无痛接入内核。
3. **长周期防饱和、防重复与记忆去重**：关系维度改为渐近阻尼更新（避免 Miru 式的 `1.0` 单调锁死）；记忆写入去重强化（避免长对话膨胀）；自动检测近期回复复读并注入换说法提示；配套长周期稳定性压测。
4. **标准零依赖 `SidecarAdapter` + 打断感知（`on_interruption`）**：提供给 `openhuman-live`、`Pipecat`、`LiveKit`、DSH 或游戏引擎的标准旁路接口，内置 `instructions_changed` 脏检查保护 KV 前缀缓存，并支持记录语音半截被打断状态。
