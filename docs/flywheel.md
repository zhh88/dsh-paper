# paper_uid 与数据飞轮

> 目标不是"发了很多篇"，而是"知道哪一篇真的有用，并且能复刻它的生产路径"。

实现：`dshpaper/flywheel.py` + `dshpaper/schema.py`。

## 1. 主键规则

```
paper_uid = f"{year}-{venue}-{slug}-{sha256(year, venue, slug, title, doi, arxiv_id)[:8]}"
```

例：`2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54`

| 段 | 来源 | 约束 |
|---|---|---|
| `year` | manifest `year` | 4 位数字 |
| `venue` | manifest `venue` | 小写、无空格（`siggraph` / `rss` / `icra` / `troc`） |
| `slug` | manifest `slug` | 小写连字符 |
| `8hex` | 六字段 canonical JSON 的 SHA-256 前 8 位 | 决定唯一性 |

为什么不用自增 ID：跨机器、跨仓库、跨数据库必须能对上。为什么不用纯哈希：
人要在目录名和 URL 里一眼认出这是哪篇论文。

为什么要 8 位哈希：`year + venue + slug` 有碰撞可能（重名、改名、同题不同版）。
6 个字段一起哈希，改 DOI 或 arXiv 号就会换主键——**这正是期望行为**，
因为改 DOI 意味着"这不是同一篇论文了"。

校验正则：`^\d{4}-[a-z0-9]+-[a-z0-9-]+-[0-9a-f]{8}$`

## 2. 六张表

```
papers ──1:N──> evidence
   │
   ├──1:N──> runs ──1:N──> costs
   ├──1:N──> gates_log
   └──1:N──> metrics
```

| 表 | 主键 / 唯一约束 | 一行代表 |
|---|---|---|
| `papers` | `paper_uid` | 一篇论文的身份、评分、耗时、成本 |
| `evidence` | `(paper_uid, source_url, content_hash)` | 一次证据快照 |
| `runs` | `run_id` | 一次工具执行（幂等键 + 产物哈希 + 退出码） |
| `gates_log` | `(paper_uid, gate_name, rule_id, checked_at)` | 一条门禁判定 |
| `metrics` | `(period, paper_uid, platform)` | 一个周期一个平台的曝光/点赞/下载/订单 |
| `costs` | `(run_id, model, recorded_at)` | 一次 token 花费（本地模型恒为 0） |

单文件 SQLite，零运维：`data/flywheel.db`。备份就是复制一个文件。

## 3. 幂等怎么做的

`register` 对每张表用不同策略，因为它们的"同一件事"定义不同：

| 表 | 语句 | 语义 |
|---|---|---|
| `papers` | `ON CONFLICT(paper_uid) DO UPDATE` | 同一篇论文，覆盖最新元数据 |
| `evidence` | `INSERT OR IGNORE` | 同一 `(url, hash)` 不重复记 |
| `runs` | `INSERT OR IGNORE` | 同一 `run_id` 不重复记 |
| `gates_log` | `INSERT OR IGNORE` | 同一时刻同一规则不重复记 |
| `metrics` | `ON CONFLICT(period, paper_uid, platform) DO UPDATE` | 同一周期同一平台，用新数据覆盖 |

实测：对同一 manifest 连跑两次 `register`，`evidence` 仍是 2 行、`metrics` 仍是 4 行。
有 `test_register_is_idempotent_for_evidence_and_metrics` 守着。

**幂等的边界要说清**：`runs` 与 `gates_log` 是**追加式审计**，`run_id` 里带 UTC 时间戳，
所以同一篇论文校验两次会多一行 run、每道门禁多一行判定。这是**设计**，不是幂等失效——
"幂等"在这里指**身份型数据**（论文、证据、指标）不会重复，而"某时某刻跑过一次"本身
就是两条不同的事实。要看当前状态看 `report`，要看历史看 `runs`。

两篇已注册时的基线：`papers 2 / evidence 6 / metrics 7`（`runs` 与 `gates_log` 随校验次数增长）。

## 4. 命令

```bash
# 只算主键，不写库
dshpaper flywheel uid --manifest examples/nexus-mesh-diffusion/paper-manifest.json

# 抓证据快照：下载原始字节 → 写 evidence_N.bin → 回填 content_hash/http_status/etag
dshpaper flywheel capture \
  --manifest examples/nexus-mesh-diffusion/paper-manifest.json \
  --evidence-dir agent/state/evidence/2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54

# 写库（会先校验快照哈希，不符直接 blocked，退出码 4）
dshpaper flywheel register \
  --manifest examples/nexus-mesh-diffusion/paper-manifest.json \
  --evidence-dir agent/state/evidence/2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54 \
  --db data/flywheel.db

# 查链路
dshpaper flywheel report --db data/flywheel.db \
  --paper-uid 2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54
```

`capture` 有一条硬规则：**URL 必须是 http/https**，否则 `INVALID_SOURCE_URL`。
不许写 `file://` 或相对路径冒充证据。

## 5. report 输出

```json
{
  "paper_uid": "2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54",
  "title": "Nexus: Native Mesh Generation with Diffusion",
  "source_stage": "proceedings",
  "score": 8.0,
  "duration_ms": 724,
  "cost_usd": 0.0,
  "counts": { "evidence": 2, "runs": 1, "gates_log": 5, "metrics": 4, "costs": 1 },
  "gates": [
    { "gate_name": "gate_1_fact_provenance", "passed": 1, "blocked": 0 },
    { "gate_name": "gate_2_spdx_license", "passed": 2, "blocked": 0 },
    { "gate_name": "gate_3_zero_dep_ast", "passed": 1, "blocked": 0 },
    { "gate_name": "gate_4_visual_determinism", "passed": 1, "blocked": 0 }
  ]
}
```

`gates` 里 `passed`/`blocked` 是计数不是布尔：同一篇论文可以跑很多次，
能看到"历史上被拦过几次"才有诊断价值。

## 6. 闭环怎么转起来

```
inbox/ 雷达简报 ──> 选题 ──> examples/<slug>/
                                   │
                          capture（证据快照）
                                   │
                          verify（四门禁 → gates_log）
                                   │
                      site build（站点 meta 带 paper_uid）
                                   │
                        分发（UTM 带 paper_uid）
                                   │
                  metrics（周报回填 impressions/orders）
                                   │
                        report（哪篇值得复制？）
                                   │
                    └──> 下一篇的选题偏好
```

`metrics` 现在是手工/半自动回填的（4 条基线：站点、GitHub、知乎、X）。
真正自动化的口子在各平台后台导出 CSV → 一个 `import-metrics` 子命令（尚未实现，见 `docs/agent-plan.md` 的 P3）。
