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
