# 本地 4090 智能体引擎：实测结论与规划

> 状态：2026-12-06 本地实跑通过 P0。qwen3:14b 已能驱动 dsh headless 完成真实工具调用，全程只走 `127.0.0.1:11434`。
> 机器：RTX 4090 24 GB、Ollama、qwen3:14b（9.3 GB）、dsh 0.2.3-alpha.3 源码。
> 配套配置：`agent/local-ollama.patch.yml`

## 0. 结论

**P0 已成立**：本地模型 + dsh agent + 工具调用，可以完全离线跑。

```
TOOL_CALL   read {"file_path":"inbox/2026-12-05.md","limit":1}
TOOL_RESULT completed → "# 论文雷达 · 2026-12-05"
FINAL       reason: completed
```

会话日志核对：`provider_model = ('ollama-local','qwen3:14b')` 出现 10 次，`external_domains = NONE`。

## 1. 模型实测（同一台 4090）

| 模型 | 显存 | 纯生成速度 | 加载 | 工具调用 | 结论 |
|---|---:|---:|---:|---|---|
| qwen3:32b | 20.93 GB | **2.18 tok/s** | 5.4–240 s | 4 分钟超时 | ❌ 不可用 |
| **qwen3:14b** | **11.85 GB** | **75–79 tok/s** | **2.96 s** | ✅ 正常 | ✅ 主力 |

32b 的问题不是显存不够，是**带 tools 时 CUDA graph 从 28 段涨到 171 段**，warmup 超过 Ollama 内部 5 分钟上限，直接 abort。日志原文：

```
timed out waiting for llama-server to start
client connection closed before llama-server finished loading, aborting load
```

14b 留有约 11 GB 显存余量，足够 32k 上下文的 KV cache。

## 2. 三个必踩的坑（都已修复）

### 坑 1：contextWindow 配小 → maxTokens 被压成 1

这是最隐蔽的一个。现象是模型永远只输出 1 个 token、`reason: max-tokens`，看起来像 maxTokens 配置失效。

真相在 pi-ai 的 `clampMaxTokensToContext()`：

```js
const CONTEXT_SAFETY_TOKENS = 4096
available = model.contextWindow - estimateContextTokens(context) - CONTEXT_SAFETY_TOKENS
return min(maxTokens, max(1, available))
```

实测数据：

| contextWindow | 上下文估算 | available | 最终 max_tokens |
|---:|---:|---:|---:|
| 16384 | 15511 | **-3223** | **1** |
| 32768 | 15516 | 13156 | 4096 |

**dsh 的系统提示 + 工具定义约 15.5k tokens**，配 16384 时剩余空间为负，被 `max(1, …)` 兜成 1。所以 `contextWindow` 必须 ≥ 24576，取 **32768**（与 Ollama 实际 `num_ctx` 一致）。

### 坑 2：qwen3 默认开思考 → content 为空

qwen3 在 Ollama 的 OpenAI 端点上，`/no_think` 和默认都不生效，只有显式发 `reasoning_effort: "none"` 才关闭。否则 token 全花在 reasoning 上，`content` 为空。

配置方式：

```yaml
reasoning: off
models:
  - id: qwen3:14b
    reasoningEfforts:
      off: none      # 关键：off 必须映射为字符串 "none"
      high: high     # pi-ai 要求至少一个 off 以外的档位
```

### 坑 3：手工模型必须自带协议，否则 compat 无归属

`compat.supportsDeveloperRole` 挂在路由级会报 `INVALID_CONFIG`（"no model on the route speaks a protocol that takes it"）。必须把 `api` 和 `compat` 下沉到模型条目：

```yaml
models:
  - id: qwen3:14b
    api: openai-completions          # 模型自己声明协议
    compat:
      supportsDeveloperRole: false   # Ollama 不认 developer 角色
      maxTokensField: max_tokens     # Ollama 只认 max_tokens
```

另外 pi-ai 的 OpenAI 兼容实现**强制要求占位凭据**，Ollama 不需要认证也要设：`export OLLAMA_API_KEY=ollama`，否则 `MISSING_CREDENTIAL`。

## 3. 可用配置

完整文件：`agent/local-ollama.patch.yml`。核心四段：

1. **切云端**：`llm-deepseek`、`llm-deepseek-account`、`deepseek-account` 三个 `disabled: true`
2. **接本地**：`llm-pi-ai` 注册 `ollama-local` → `http://127.0.0.1:11434/v1`
3. **钉目录**：`fs-sandbox.cwd` 与 `sandbox-policy.workspaceRoot` 指向 dsh-paper；session 用绝对路径
4. **指模型**：`agent-default-model` 与 `agent-loop` 都指向 `ollama-local / qwen3:14b`

## 4. 运行方式与通过判据

```bash
cd E:/zh/apps/dsh/deepseek-harness
export OLLAMA_API_KEY=ollama

node --import tsx/esm apps/cli/src/bin.ts \
  --profile headless \
  --patch "E:/zh/apps/dsh/dsh-paper/agent/local-ollama.patch.yml" \
  --permission-mode read-only --approval-policy never --json \
  "<任务>"
```

**通过判据（三条全满足才算成功）**：

1. `final.reason.kind === "completed"`（不是 `max-tokens`，也不是 `error`）
2. 事件流里出现 `tool_call` 与 `tool_result`，且 result 内容真实
3. session 日志中 `provider` 只有 `ollama-local`，无任何外部域名

## 5. P1–P4

### P1 · 只读选题 dry-run
- 输入 `inbox/` 简报，输出"今日值得拆解 3 篇 + 理由 + 风险"
- `--permission-mode read-only`，不写文件
- 验收：3 条选题均引用真实文件名，无编造

### P2 · 草稿 + 外挂门禁
- agent 生成 `paper.md` 草稿与 `repro_minimal.py` 草案到沙箱
- 外部跑 `dshpaper verify`，把 `gates_log` 的 `reasons_json` 回灌下一轮
- 最多 3 轮修复，仍失败则 `status=blocked` 转人工
- `paper_uid` 与证据哈希由确定性脚本生成，不由模型生成

### P3 · worktree + MCP 门禁
- `git init` 基线提交（先确认匿名 author）
- `git worktree add ../dsh-sandbox-<paper_uid> -b repro/<paper_uid>`
- `verify_paper.py` 包成 MCP tool，agent 原生调用
- 四道门禁全绿才 merge

### P4 · 常驻编排
- Python SDK，显式隔离 `dsh_home` 与 `cwd`
- `workspace-write` + 审批；不用 `sdk-minimal`（固定 `danger-full-access`）
- 取证读 Session JSONL，不用 `--json` 投影（8 KiB 截断）

## 6. 边界

已成立：本地模型推理、工具调用、断网（无外部域名）、项目内 session、完成判定。

未验证：真正拔网线（当前证据是"无外部域名"而非物理断网）、写操作与门禁闭环（P2）、worktree（P3）、SDK 常驻（P4）。

**"零云端账单"的最终判据是：拔掉网线后仍能完成一轮工具调用并产出通过门禁的草稿。** 第一步已达成，第二步（P2）尚未做。
