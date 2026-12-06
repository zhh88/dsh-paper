# DeepSeek Harness 接入实施清单（P0–P4）

> 定位：DeepSeek Harness（`dsh`）是**受限编排层 + 草稿生成层 + 工具调用层**，不是主编、发布器或事实来源。
> 核实日期：2026-12-05。官方状态为 Developer preview，安全说明明确“尚未安全审计，不得视为生产安全软件”。
> 本地状态：`.venv-dsh` 存在但 SDK 未完成安装；当前 shell 无 `DEEPSEEK_API_KEY`；Node v22.22.2（源码要求 24+，源码尚未 build）。当前 `dsh-paper` 还不是 Git 仓库，P3 的 worktree 方案必须先完成 `git init`。
>
> **源码级修正见 `docs/agent-dsh-integration.md`**：dsh `0.2.3-alpha.3` 原生提供 `tools/pre-execute` / `guard()` / `post-execute` 门禁落点；headless 官方自带 worktree + `--add-dir` 范例；`--json` 是有损投影，取证须读持久 Session 日志；Windows 沙箱为 partial 强制，不能承担物理气隙。以下规划中"门禁全部外挂"的表述以该文档为准。
> 已落盘：`dshpaper/contract.py`、`dshpaper/gates.py`、`dshpaper init`、`tests/test_contract_gate.py`。2026-12-05 实测 tools 全量 22 项测试通过，内容管线三个样例与站点 33 项回归全绿。

## 0. 五条补充建议的采纳判断

| 建议 | 判断 | 修正点 |
|---|---|---|
| ① 工具契约加幂等性 + 证据快照 | 全采纳 | 区分 `artifact_hash`（工具产物哈希）与 `evidence[].content_hash`（原始证据字节哈希）；`spdx_license` 必须是 SPDX 表达式，自定义非商业许可用 `LicenseRef-*`，未知用 `NOASSERTION` |
| ② git worktree 隔离沙箱 | 采纳，但有前置 | 当前目录不是 Git 仓库；必须先 `git init` + 基线提交。不要例行 `git worktree remove --force`，只在确认沙箱全是 disposable 文件时使用 |
| ③ 视觉验收门禁 | 采纳方向，修正实现 | matplotlib 是重型依赖，不能放进零依赖 `repro_minimal.py`。要求复现脚本用标准库输出 SVG + PPM/PGM，门禁侧再做静态检查与像素方差检查 |
| ④ 统一主键 paper_uid | 全采纳 | 从第一篇论文开始强制生成；贯穿长文 frontmatter、复现目录、site、SQLite、日志、分发物料 |
| ⑤ 匿名与商业物理气隙 | 全采纳并加强 | 做成**单向数据流**：公开匿名层 → 商业层；商业层任何文件不得进入 dsh 可读的 workspace 或其父目录 |

## 1. 工具契约 v1（Tool Contract v1）

所有窄工具必须返回以下 JSON 外壳。`payload` 内部可以不同，元字段不可省略。

```json
{
  "schema_version": "dsh-tc/1.0",
  "status": "ok | error | blocked",
  "tool": "paper.verify",
  "tool_version": "sha256:<tool-source-or-release-hash>",
  "run_id": "20261205T221700Z-<paper_uid>-<8hex>",
  "paper_uid": "2026-siggraph-nexus-mesh-diffusion-4f2a9c1e",
  "idempotency_key": "sha256:<canonical-inputs+tool_version+paper_uid>",
  "artifact_hash": "sha256:<canonical-artifact-bytes>",
  "evidence": [
    {
      "source_url": "https://arxiv.org/abs/2607.13563",
      "http_status": 200,
      "content_hash": "sha256:<raw-fetched-bytes>",
      "license_spdx": "MIT",
      "license_source": "https://github.com/<owner>/<repo>/LICENSE",
      "verified_at": "2026-12-05T22:17:00+08:00"
    }
  ],
  "payload": {}
}
```

字段纪律：

- `status=ok`：执行与策略均通过；`status=error`：工具执行失败；`status=blocked`：执行成功但门禁拒绝。
- `artifact_hash` 只能由确定性脚本对**实际产物字节**计算，禁止由模型填写。
- `evidence[].content_hash` 是抓取到的原始 HTML/PDF/JSON 字节哈希；门禁只接受能回指该哈希的事实。
- `idempotency_key` 由规范化输入、`tool_version`、`paper_uid` 生成；相同 key 必须复用缓存，不重复消耗 API。
- `license_spdx` 使用 SPDX 表达式：`MIT`、`Apache-2.0`、`CC-BY-4.0`、`NOASSERTION`、`LicenseRef-Inria-NonCommercial`。
- 命中 `CC-BY-NC-*`、`LicenseRef-*NonCommercial*`、`AGPL-3.0`、`NOASSERTION` 或 research-only 声明时：**阻断商业化打包，不阻断免费科普**。
- 下游门禁不信任 `dsh` 的自然语言描述，只校验工具契约、证据哈希与退出码。

## 2. paper_uid 与 SQLite 主键

格式：`YYYY-VENUE-slug-<8hex>`，例如 `2026-siggraph-nexus-mesh-diffusion-4f2a9c1e`。

- `YYYY`：论文公开年份；
- `VENUE`：`siggraph`、`siga`、`rss`、`icra`、`cvpr`、`tog`、`arxiv`；
- `slug`：小写连字符标题缩写；
- `8hex`：规范化标题 + DOI/arXiv ID 的 SHA-256 前 8 位，避免同名冲突。

SQLite 单文件放在 `data/flywheel.db`，零运维。至少包含：

| 表 | 关键字段 |
|---|---|
| `papers` | `paper_uid`, `title`, `venue`, `source_stage`, `doi`, `arxiv_id`, `score`, `created_at` |
| `evidence` | `paper_uid`, `source_url`, `content_hash`, `license_spdx`, `verified_at` |
| `runs` | `run_id`, `paper_uid`, `tool`, `idempotency_key`, `artifact_hash`, `status`, `exit_code`, `duration_ms` |
| `gates_log` | `paper_uid`, `gate`, `rule_id`, `status`, `message`, `dsh_session_id`, `created_at` |
| `metrics` | `period`, `paper_uid`, `platform`, `impressions`, `upvotes`, `stars`, `downloads`, `orders`, `note` |
| `costs` | `run_id`, `model`, `tokens_in`, `tokens_out`, `cost_usd`, `recorded_at` |

`gates_log` 中同一 `rule_id` 累计 20 次拦截后，必须反向修订提示词或工具契约，而不是继续让模型重复犯错。

## 3. P0：契约、密钥、状态底座

- [ ] 建立 `agent/` 目录：`TOOLS.md`、`policies.md`、`patches/`、`workspace/`、`runs/`、`state/`。
- [x] 新增 `dshpaper/contract.py`：规范化 JSON、双哈希、`idempotency_key`、契约运行时校验，仅用标准库。
- [ ] 将 `paper_radar.py`、`watch_pages.py`、`verify_pipeline.py`、`dshpaper site build`、`dshpaper site verify` 包成窄工具，全部返回 Tool Contract v1。
- [x] 新增 `dshpaper/gates.py`：四道门禁已实现，含 `artifact_hash` 复核、证据快照哈希、SPDX 安全列表、AST 动态导入拦截、P3/P6 视觉双跑一致性。
- [ ] 建立 `agent/policies/spdx-blacklist.json`：`CC-BY-NC-*`、`LicenseRef-*NonCommercial*`、`NOASSERTION`、research-only。
- [x] 建立 SQLite 表结构，第一篇论文起写入 `paper_uid`；Nexus 已注册（2 条证据、1 次运行、5 条门禁、4 条指标基线）。
- [ ] 完成 `deepseek-harness-sdk` 安装与最小握手；`DEEPSEEK_API_KEY` 只通过进程环境/凭据管理器注入，不写入仓库或 `.env`。
- [ ] dsh workspace 指向 `agent/workspace/`，不得指向 `<workspace>` 或 `dsh-paper` 根目录。
- [ ] `.gitignore` 排除 `.venv/`、`agent/runs/`、`agent/state/`、`agent/workspace/`、`artifacts/`、`.dsh-home/`。
- [ ] 关闭或最小化会话日志贡献与遥测；不要向模型发送税务、收款、未公开稿件。

P0 退出条件：任意一个窄工具都能独立返回契约 JSON；门禁脚本能拒绝伪造哈希与 NC 许可。

## 4. P1：只读 dry-run

- [ ] dsh 只读 `inbox/` 与规范文档，输出“今日候选 3 篇 + 理由 + 风险”。
- [ ] dsh 不得写入 `examples/`、`site/content/`、`inbox/`。
- [ ] 所有输出写入 `agent/runs/<run_id>/`，并附 Tool Contract v1。
- [ ] 每条候选必须携带 `paper_uid`、`source_stage`、一手源 URL、证据哈希。
- [ ] 关闭联网写入类工具；只允许读取本地文本与已缓存证据。
- [ ] 记录本次 token 数、成本、耗时到 `costs` 表。
- [ ] 人工抽查：模型中提到的每个 DOI、作者、日期都能回指证据哈希。

P1 退出条件：连续 3 次 dry-run 不出现无证据事实；门禁拦截原因全部落入 `gates_log`。

## 5. P2：草稿生成，不自动发布

- [ ] dsh 基于已核验证据生成四段长文草稿、图解说明、分发卡。
- [ ] 未能回指证据的句子一律标记 `[NEEDS_VERIFY]`，不得润色成确定语气。
- [ ] `source_stage` 缺省为 `preprint`；没有 proceedings 证据不得写“最终版”。
- [ ] 非商业许可论文只允许进入免费科普层，禁止进入商业包。
- [ ] `dshpaper check --topic examples/<paper_uid>` 退出码 0。
- [ ] `docs/checklists/pre-publish.md` 全部勾选，且由人工签署。
- [ ] 发布动作保持人工；dsh 只生成草稿包，不登录平台、不触发发布。

P2 退出条件：一篇论文从 `inbox/` 到站点草稿无需手工复制粘贴，但发布前仍有人工闸门。

## 6. P3：worktree 沙箱 + 视觉门禁

前置：先 `git init` 并完成一次基线提交。当前目录不是 Git 仓库，worktree 方案现在不可用。

标准执行流：

```bash
git worktree add -b repro/<paper_uid> <sandbox-path> <base-commit>
python -m venv <sandbox-path>/.venv
```

启动 dsh 时：

- `cwd/workspace` = `<sandbox-path>`；
- `dsh_home` = `<isolated-dsh-home>/<paper_uid>`；
- `profile` = 标准 `sdk`，权限 `workspace-write` + 审批；不要在主工作区使用固定全权限的 `sdk-minimal`。

AST 静态检查：

- [ ] 用 `ast` 扫描 `repro_minimal.py`；
- [ ] import 白名单：Python 标准库，可选 `numpy`（必须写进白名单理由）；
- [ ] 拦截 `torch`、`tensorflow`、`ros`、`open3d`、`matplotlib` 等重型依赖；
- [ ] 拦截 `__import__`、`importlib.import_module`、`exec`、`eval` 等动态执行；
- [ ] 禁止 `from x import *`。

视觉门禁：

- [ ] `repro_minimal.py` 用标准库输出 `artifacts/<paper_uid>/metrics.json`；
- [ ] 输出固定尺寸 `figure.svg` 与 `figure.ppm`（建议 800×600），不使用 matplotlib；
- [ ] 门禁检查文件存在、尺寸正确、哈希与契约一致；
- [ ] 将 PPM 转灰度后计算像素标准差，`std > 5.0`，防止全黑/全白空图；
- [ ] 同输入连续运行两次，`artifact_hash` 必须一致；
- [ ] `metrics.json` 必须声明噪声条件、残差定义和阈值；缺失即 `blocked`。

合并与销毁：

- [ ] 仅当 AST、单测、数值门禁、视觉门禁、契约校验全部退出码 0，才允许合并；
- [ ] 合并后 `git worktree remove <sandbox-path>`，必要时再 `git worktree prune`；
- [ ] 只有确认沙箱全是 disposable 文件时才允许 `--force`；
- [ ] 记录最终 diff 与 `_verification.md` 到 `paper_uid` 资产目录。

P3 退出条件：一份由 dsh 辅助生成的复现代码，在干净 worktree 中通过全部门禁后合并，且沙箱被清理。

## 7. P4：定时化、飞轮与商业气隙

- [ ] 定时任务只执行“采集 → 契约 → 门禁 → 草稿”，不执行外部发布。
- [ ] 每次运行写入 `runs`、`gates_log`、`costs`。
- [ ] 每月 10 分钟人工录入 `metrics`：X 曝光、知乎赞同、GitHub Star 增量、下载、订单。
- [ ] 半年后按 `venue + topic + repro_depth` 汇总转化，不凭印象决策。
- [ ] 公开匿名层与商业层分仓/分目录：
  - 公开层：匿名代号、MIT/Apache 自产代码、自绘素材、科普长文、公开短链；
  - 商业层：收款账号、W-8BEN、提现流水、订单、税务文档。
- [ ] 商业层目录不得位于 dsh workspace 的父目录、子目录或软链接目标中。
- [ ] 数据流单向：公开层可导出到商业层；商业层不得反向进入草稿空间。
- [ ] 商业包导出脚本必须按 SPDX 白名单过滤，并生成导出清单。
- [ ] 非商业论文只输出免费内容；项目页、自绘教学伪代码与踩坑笔记可保留。
- [ ] Gumroad 商品页只放公开短链，不放订单号、税务主体、提现信息。
- [ ] 连续 7 天定时运行后进行审计：零自动发布、零敏感文件进入草稿、零 NC 资产进入商业包。

P4 退出条件：7 天无人值守运行后，飞轮表能回答“哪类选题产生了哪种反馈”，且商业气隙审计为零违规。

## 8. 当前阻断项

1. `dsh-paper` 不是 Git 仓库，P3 worktree 不可用。
2. `deepseek-harness-sdk` 未安装成功。
3. `DEEPSEEK_API_KEY` 未设置。
4. Tool Contract v1 与 `dshpaper/gates.py` 已实现并通过测试，但尚未接入 dsh profile。
5. GitHub 仓库、Pages 与 Actions 云端仍未验证。

已解除：`data/flywheel.db` 已生成，Nexus 的 `paper_uid`、证据、门禁、运行与指标基线已注册。

在这些项完成前，只能做 P0 设计与离线脚本，不能宣称“AI Agent 自动化生产就绪”。
