# 架构

## 1. 分层

```
┌──────────────────────────────────────────────────────────────┐
│ 输入层  inbox/                                               │
│   radar（arXiv RSS / API / HF）· watch（无 RSS 页面变更）    │
└───────────────────────────┬──────────────────────────────────┘
                            │ 人工选题（模型只给候选与风险）
┌───────────────────────────▼──────────────────────────────────┐
│ 生产层  examples/<slug>/                                     │
│   paper.md（四段）· repro_minimal.py（L0 零依赖）             │
│   repo-README.md · distribution-kit.md · paper-manifest.json  │
└───────────────────────────┬──────────────────────────────────┘
                            │ 契约 + 门禁（模型无权自证）
┌───────────────────────────▼──────────────────────────────────┐
│ 裁决层  dshpaper.contract / dshpaper.gates                    │
│   证据哈希 · SPDX · AST 零依赖 · 视觉双跑                     │
└───────────────────────────┬──────────────────────────────────┘
                            │ 通过才允许落账
┌───────────────────────────▼──────────────────────────────────┐
│ 记账层  data/flywheel.db（papers/evidence/runs/gates_log/…）  │
└───────────────────────────┬──────────────────────────────────┘
                            │ paper_uid 贯穿
┌───────────────────────────▼──────────────────────────────────┐
│ 输出层  site/public · GitHub 复现仓库 · 四平台物料            │
└───────────────────────────┬──────────────────────────────────┘
                            │
                     metrics 回流 → report → 选题偏好
```

关键约束：**箭头是单向的。** 输出层不能反写生产层，模型不能反写裁决层。
`paper_uid` 是唯一贯穿五层的标识。

## 2. 模块依赖

```
cli.py
 ├── schema.py        （无内部依赖）
 ├── contract.py      （无内部依赖）
 ├── gates.py     ──> contract.py
 ├── flywheel.py  ──> contract.py, schema.py
 ├── verify.py    ──> contract.py, flywheel.py, gates.py
 ├── check.py         （只调子进程跑样例自身的 repro + tests）
 ├── radar.py         （无内部依赖）
 ├── watch.py         （无内部依赖）
 └── site/
      ├── build.py
      ├── verify_site.py
      ├── import_paper.py
      └── make_dark_svg.py
```

全图无环。`contract.py` 与 `schema.py` 是叶子，可以单独拿出去用。

## 3. 一次完整运行的数据流

```
paper-manifest.json                  paper.md
      │                                 │
      ├─ compute_paper_uid() ──> uid ────┤
      │                                 │
      ├─ EvidenceItem[] ──> ToolEnvelope.build(artifact_file=paper.md)
      │                          │ artifact_hash = sha256(paper.md)
      │                          ▼
      │                    gate_1_fact_provenance
      │                    gate_2_spdx_license ×2
      │                    gate_3_zero_dep_ast   ← repro_minimal.py
      │                    gate_4_visual_determinism
      │                          │  （跑 repro 两次 → run1/ run2/）
      │                          ▼
      │                   gates[]（5 条）+ run{run_id, idempotency_key}
      │                          │
      ├──────────────────────────┤
      ▼                          ▼
manifest 回写              gate_results/<uid>.json
(gates/runs/last_verified)        │
                                  ▼
                          flywheel.register → SQLite
                                  │
                                  ▼
                          site build → <meta name="paper_uid">
```

## 4. 为什么门禁放在包内而不是"外挂脚本"

外挂脚本的形态是这样的：模型跑完 → 人手动跑 gate.py → 看到红字 → 让模型改。
问题在于"人会不会跑"是概率事件。

把门禁做成 `dshpaper verify` 之后，它可以被三种东西调用：

1. 人（命令行）
2. CI（`.github/workflows/ci.yml`）
3. Agent 的工具层（见下节）

三者跑的是同一份代码，同一个退出码语义。

## 5. 与 DeepSeek Harness 的接通点

dsh（`0.2.3-alpha.3`）原生提供三个钩子，正好对应三层门禁：

| 钩子 | 语义 | 本项目的用法 |
|---|---|---|
| `tools/pre-execute` | `allow` / `deny` / `ask` | 写 `examples/`、`site/content/` 之前先 `deny`，除非 manifest 已存在 |
| `ctx.tools.guard()` | 单调拒绝，后续监听器无法撤销 | 校验 `artifact_hash` 与证据哈希，不符即拒 |
| `tools/post-execute` | `accept` / `replace` / `block`（带纠正反馈） | 对生成文件跑 AST 门禁，失败回灌原因给下一轮 |

当前状态：**外挂形态已跑通**（`dshpaper verify` 在 dsh 之外被调用），
内化为插件尚未实现。外挂是可用但非最优的形态——它依赖"有人调用"，
插件形态则在模型看到结果之前就拒绝。

判定上限也要说清楚：Windows 下 dsh 的 fs-sandbox 是**部分强制**，
`deny` 列表挡不住恶意代码，只能挡误操作。真正的气隙靠断网 + 本地模型 + 人工发布闸门。

## 6. 本地模型接在哪一层

模型**只能碰生产层的草稿**：

```
允许：读 inbox/ → 输出候选清单 + 理由 + 风险
允许：读 paper.md 草稿 → 提修改建议（人决定是否采纳）
禁止：写 examples/、site/content/、inbox/
禁止：修改 manifest 里的任何哈希字段
禁止：调用任何外部发布接口
```

`agent/local-ollama.patch.yml` 通过配置而不是提示词来落实这些限制：
关掉全部云端 provider、cwd 钉死在仓库内、session 落盘到 `agent/state/sessions/`。

## 7. 零依赖的边界

"零依赖"指 **Python 运行时**零第三方包，不指"不用外部服务"。

| 组件 | 需要网络 | 需要 GPU |
|---|---|---|
| `check` / `verify` / `site` / 单元测试 | 否 | 否 |
| `radar` / `watch` / `flywheel capture` | 是 | 否 |
| 本地 Agent（dsh + Ollama） | 否（模型已拉取） | 是（4090 24GB） |

所以"断网可跑"的准确表述是：**验收与出站全链路断网可跑；取数环节需要一次性联网。**
证据快照一旦落盘，后续所有门禁都可以离线复算。
