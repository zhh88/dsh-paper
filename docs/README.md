# 文档索引

## 阅读顺序

第一次接触，按这个顺序读三篇就够上手：

1. [`quickstart.md`](quickstart.md) —— 从零到一篇过门禁的论文（能跑起来）
2. [`gates.md`](gates.md) —— 四道门禁到底在拦什么（理解为什么可信）
3. [`flywheel.md`](flywheel.md) —— paper_uid 与六张表（理解怎么积累）

要改代码之前，加读 [`architecture.md`](architecture.md) 与 [`contract.md`](contract.md)。

## 全部文档

### 核心机制

| 文档 | 讲什么 | 读它的时机 |
|---|---|---|
| [`architecture.md`](architecture.md) | 五层分层、模块依赖、数据流、dsh 接通点 | 想知道"为什么这么切" |
| [`contract.md`](contract.md) | Tool Contract v1 字段、canonical JSON、幂等键 | 要加字段或调试哈希不符 |
| [`gates.md`](gates.md) | 四道门禁的判据、原因码、反例、加新门禁的步骤 | 门禁报红 / 要加门禁 |
| [`flywheel.md`](flywheel.md) | 主键规则、六张表、幂等策略、闭环 | 要让数据说话 |
| [`../templates/rubric.json`](../templates/rubric.json) | 验收标准本体（四类 discipline 的判据） | 要加一类论文 / 改判据 |

### 生产流程

| 文档 | 讲什么 |
|---|---|
| [`quickstart.md`](quickstart.md) | 十步走完全流程 |
| [`sources.md`](sources.md) | 论文数据源、四阶段情报模型、额度与发布日核实 |
| [`sources-fluent-reader.md`](sources-fluent-reader.md) | Fluent Reader 接入（OPML + 过滤规则） |
| [`reproduction.md`](reproduction.md) | 复现仓库规范（目录、README、badge、环境锁） |
| [`distribution.md`](distribution.md) | 一鱼多吃分发 SOP（四平台派生） |
| [`monetization.md`](monetization.md) | 收款路径：Creem / Gumroad / Dodo 费率与大陆提现实情 |
| [`assets-protection.md`](assets-protection.md) | 资产分级、双许可、历史清除步骤、红线 |
| [`toolchain.md`](toolchain.md) | AI 科研工具链与免费额度边界 |
| [`environment.md`](environment.md) | 无人值守情报站的四步实测报告 |

### Agent

| 文档 | 讲什么 |
|---|---|
| [`agent-local-4090.md`](agent-local-4090.md) | 本地 4090 + qwen3 的实测结论、配置、踩过的坑 |
| [`agent-dsh-integration.md`](agent-dsh-integration.md) | dsh 源码级接通评估（四种表层、门禁落点、阻断项） |
| [`agent-plan.md`](agent-plan.md) | Agent 接入 P0–P4 清单与退出条件 |
| [`../dshpaper/agent.py`](../dshpaper/agent.py) | 已实现的修复闭环：rubric 失败 → 草稿 → 预测门禁（不改正文） |

### 检查清单

| 文档 | 用途 |
|---|---|
| [`checklists/pre-publish.md`](checklists/pre-publish.md) | 发布前零错误清单（人工签署） |

## 文档维护约定

- 每个文档开头写清"实现是哪个文件"，代码是唯一真相源
- 规则类事实（费率、免费额度、发布日）必须写核实日期，过期重查
- 不写"应该"、"大概"、"可能"——要么给命令，要么给原因码
- 新增子命令时同步更新 `README.md` 的命令表和本文档索引
