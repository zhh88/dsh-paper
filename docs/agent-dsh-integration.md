# DeepSeek Harness 源码级接通评估

> 依据本地源码 `E:\zh\apps\dsh\deepseek-harness`（`@deepseek-ai/dsh` `0.2.3-alpha.3`，MIT）实读结论。
> 本文覆盖此前基于官方网页的推测；凡有冲突，以本文为准。

## 1. 对此前判断的五处纠偏

| 此前判断 | 源码事实 | 对流水线的影响 |
|---|---|---|
| 门禁只能作为外部 wrapper 包在 dsh 外面 | dsh 工具流水线原生提供 `tools/pre-execute`、`ctx.tools.guard()`（单调拒绝，后续监听器无法撤销）、`tools/post-execute`（block）、`tools/result`，以及按 agent 作用域的 `allow`/`deny` 工具限制 | 门禁可以内化为插件，在模型看到结果之前就拒绝；当前 `gate.py` 外挂是可用但非最优形态 |
| 模型名 `deepseek-v4-flash` 疑似已退役 | 源码随附配置仍以 `deepseek-official` + `deepseek-v4-flash` 为默认（ACP README、Python SDK README、base patch 一致） | 保持默认即可；仍建议把模型名放进配置，不硬编码 |
| worktree 方案只是我们的设计 | headless 官方 README 直接给出 `git worktree` + `--add-dir "$git_dir"` + `--json` + `--session-id` 的监督范例 | 用户提出的 worktree 隔离方向与官方一致；前置仍是 `dsh-paper` 尚未 `git init` |
| `--json` 事件流可作为证据 | `--json` 是**投影**不是日志：除 `final` 外每个字符串/对象键上限 8 KiB，单事件行 32 KiB，省略未建模事件 | 取证必须读持久 Session JSONL，不能只存 stdout NDJSON |
| 沙箱可承担物理气隙 | Windows 使用 ACL runner，官方自报 `partial` 强制：NTFS 硬链接可别名同一文件对象、读取不受限、AppContainer 标记目录不可读 | 商业气隙不能依赖 dsh 沙箱，必须靠目录/机器/账号隔离 |

## 2. 四种表层与选择

dsh 不是单一 CLI，而是同一套 Cordis 插件树上的多个 profile：

| 表层 | 运行方式 | 适用 |
|---|---|---|
| `web` | 本地 127.0.0.1:3080 Web UI | 人工探索，不进自动化 |
| `headless` | 一次性任务，无服务器、不监听端口，退出码 0/1 | **P1–P3 首选**：CI、批处理、worktree 沙箱 |
| `sdk` | stdio 按行 JSON-RPC，Python SDK 驱动 | **P4 常驻编排**：批量处理 `inbox/` |
| `acp` | Agent Client Protocol stdio，标准化自动化 | 需要标准 ACP 客户端时再用 |
| `sdk-minimal` | 独立显式配置树，不基于 `dsh-base` | 固定 `danger-full-access`，禁止在主工作区使用 |

headless 每次调用只跑一个任务；多步工作必须拆成多次调用或改用 sdk。

## 3. 门禁的正确落点（本次最重要的架构发现）

源码的工具执行顺序是：

```text
模型 tool_call
  → tools/pre-execute   allow | deny | cancel | ask（可走审批）
  → ctx.tools.guard()   单调拒绝，无法被后续监听器撤销
  → 工具 execute        参数已被 defineTool 校验并冻结
  → tools/post-execute  accept | replace content/value | block（附纠正反馈）
  → tools/result        只读观测，不可变更
```

关键约束：**参数在记录后不可改写**（历史、审计、UI、执行必须一致）。所以门禁只能 `deny` 或 `block`，不能"修正"模型参数。

建议映射：

| 现有门禁 | 短期（外挂 `gate.py`） | 长期（内化插件） |
|---|---|---|
| 事实与溯源 | `verify_paper.py` 校验后写 envelope | `tools/guard()` 校验 `artifact_hash` 与证据哈希，失败即拒绝 |
| SPDX 许可 | `gate.py` 返回 `commercial_allowed` | `tools/pre-execute` 对商业打包目标 `deny` |
| 零依赖 AST | `gate.py` 扫描产物 | `tools/post-execute` 对生成文件 `block` 并回纠错反馈 |
| 视觉确定性 | `gate.py` 双跑哈希 + 像素 std | 同上，且只接受确定性工具返回的规范 JSON 值 |

`ctx.tools.guard()` 是"最小权限"的硬落点：它不提供 allow 结果，监听器顺序无法把拒绝翻回放行，这与"模型说的话一律不算证据"的纪律天然吻合。

## 4. 证据链与完成判定

- 会话日志遵守"模型可见即已记录"。工具调用有持久 `tool/call` / `tool/result` 事件；规范值 `value` 只在执行期存在，不落盘。
- 因此证据优先级应为：**原始证据快照字节哈希 > 持久 Session 事件 > `--json` 投影 > 模型自然语言**。
- headless 完成判定必须同时满足：进程退出码 `0` **且** `final.reason.kind === 'completed'`。
- `tool_result` 的 `completed` 只表示工具已返回，其中 shell 命令仍可能非零退出；不能据此判定验收通过。

## 5. worktree 沙箱（官方范例）

```sh
git_dir=$(git rev-parse --path-format=absolute --git-common-dir)
dsh headless --permission-mode workspace-write --add-dir "$git_dir" --json - < task.txt > run.jsonl
```

- `--add-dir` 授权共享 Git 目录以便暂存、提交、跑钩子，但不授予父检出目录源文件写权限；恢复会话时必须再次提供。
- 官方明确警告：后续主机 Git 命令可能在沙箱外执行被修改的钩子/配置；仅对可信任务授权，运行主机 Git 操作前审查元数据变更。
- Windows 上 ACL 后端对带额外根目录的子进程调用有限制；文件系统工具独立执行授权。
- 结论：worktree 隔离可用，但"物理气隙"必须另行实现。

## 6. 规范注入技能发现

本地 skill 发现优先级（项目根由最近 `.git` 祖先决定）：

```text
100  <projectRoot>/.dsh/skills
200  <projectRoot>/.agents/skills
300  Config.customSkillDirs
400  <dshHome>/skills
500  <agentsHome>/skills
600  bundled
```

接受 `<name>/SKILL.md` 目录包与 `<name>.md` 平铺文件；名称为 kebab-case。

建议把四段结构、`source_stage` 纪律、包名核验、许可证红线写成一个项目级 SKILL.md，让模型在 dsh 内直接加载，而不是每次在 prompt 里重复。

持久插件用 `dsh plugin --profile sdk add file:/abs/path/bundle`；单次变更用有序 `--patch` 文件。

## 7. headless 凭据与匿名

- 随附 headless profile 禁用托管凭据存储；API key 按"启动环境 → 运行目录 `.env` → `$DSH_HOME/.env`"解析，GUI 保存的密钥不会被使用。
- 这对匿名有利：key 不进入会话日志，也不需要 GUI 登录态。
- 启动时必须显式指定 Harness home（`dsh_home` 或 `DSH_HOME`），SDK 刻意不发现 `~/.dsh`。

## 8. 当前本地阻断项

| 项 | 实测状态 |
|---|---|
| Node 版本 | 本机 `v22.22.2`；源码 engines 要求 `^24.22.3 \|\| >=26.13.1`，不满足 |
| 构建产物 | `apps/cli/lib/bin.js` 不存在，源码尚未 build |
| 全局 dsh | 无 |
| Python SDK | `.venv-dsh` 存在，SDK/runtime-bin 未安装成功 |
| `DEEPSEEK_API_KEY` | 未设置 |
| `dsh-paper` Git | 非仓库，worktree 不可用 |
| `E:\zh\apps\dsh\dsh-paper` | 只有 README 一行 `aiagent-paper`，是空壳，不能复用 |

注意：本机 Node 版本只影响"从源码运行"；`npx @deepseek-ai/dsh` 拉发布版可能有不同 engines 要求，需实测，不能据此直接判定不可用。

## 9. 修订后的接通顺序

**P0（已完成，保持）**：契约与四道门禁、SQLite 飞轮、`paper_uid` 全链路。

**P0.5（新增，源码对齐）**：
- [ ] 写项目级 SKILL.md，放入 `dsh-paper/.dsh/skills/`。
- [ ] 把 `--json` 投影与持久 Session 日志区分开，取证只读日志。
- [ ] 完成 `git init` + 匿名身份的基线提交。

**P1（改为 headless 只读 dry-run）**：
- [ ] `dsh headless --permission-mode read-only --approval-policy never --json`，任务限定为"读 `inbox/`，输出今日值得拆解的 3 篇 + 理由 + 风险"。
- [ ] 退出码与 `final.reason.kind` 双判定；输出交给 `contract.py` 封装。

**P3（改为官方 worktree 范例）**：
- [ ] `git worktree add -b repro/<paper_uid> <sandbox> <base-commit>`
- [ ] 在 worktree 内启动 headless，`--permission-mode workspace-write --add-dir <git-common-dir> --json`。
- [ ] 跑 `verify_paper.py`（AST + 视觉双跑 + 契约），退出码 0 才合并。
- [ ] 审查钩子/配置元数据变更后再执行主机 Git 操作；清理 worktree。

**P4（常驻 sdk）**：
- [ ] Python SDK 显式隔离 `dsh_home` 与 `cwd`；用 `workspace-write` + 审批，不用 `sdk-minimal`。
- [ ] 门禁逐步内化为 `tools/guard()` 插件，外挂 `gate.py` 保留为交叉验证。

## 10. 一句话结论

dsh 的可接性比此前判断更高：它的工具流水线原生提供了门禁落点，headless 官方就带 worktree 范例；但 Windows 沙箱是 `partial` 强制、`--json` 是有损投影、源码尚未构建且 Node 版本不满足。因此正确路径是：**headless 先行、外挂门禁、worktree 隔离、日志取证、插件后置**，而不是一开始就把 Harness 接成常驻主编。
