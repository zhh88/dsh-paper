# Tool Contract v1

> 为什么需要契约：模型可以编造"我已经核对过了"。契约的作用是把"核对"变成一次可复算的哈希运算，
> 让模型没有任何字段可以自己填。

实现：`dshpaper/contract.py`（235 行，纯标准库）。

## 1. 三层防线

| 层 | 谁执行 | 能做什么 |
|---|---|---|
| 输入 | `ToolEnvelope.build()` | 只接受模块自己算出的哈希，模型无法注入 |
| 运行时 | `ToolEnvelope.validate()` | 结构不合法直接返回 `reasons`，不进入下游 |
| 门禁 | `dshpaper/gates.py` | 拿不到证据就算 block，不看模型的自然语言 |

## 2. 信封字段

`SCHEMA_VERSION = "dsh-tc/1.0"`

| 字段 | 类型 | 校验规则 | 失败原因码 |
|---|---|---|---|
| `schema_version` | str | 必须等于 `dsh-tc/1.0` | `SCHEMA_VERSION_MISMATCH` |
| `tool_name` | str | 非空 | `MISSING_TOOL_NAME` |
| `tool_version` | str | 非空 | `MISSING_TOOL_VERSION` |
| `run_id` | str | `<UTC时间戳>-<paper_uid>-<幂等键前8位>` | — |
| `paper_uid` | str | `^\d{4}-[a-z0-9]+-[a-z0-9-]+-[0-9a-f]{8}$` | `INVALID_PAPER_UID` |
| `status` | enum | `ok` / `error` / `blocked` | `INVALID_STATUS` |
| `artifact_hash` | str | `^sha256:[0-9a-f]{64}$` | `INVALID_ARTIFACT_HASH` |
| `idempotency_key` | str | 同上，SHA-256 形式 | `INVALID_IDEMPOTENCY_KEY` |
| `evidence[]` | list | 逐项见下 | `INVALID_EVIDENCE_HASH[i]` 等 |
| `payload` | dict | 自由结构，但哈希会被算进 `artifact_hash`（无产物文件时） | — |
| `blocked_reasons` | list | `status=blocked` 时不能为空 | `BLOCKED_WITHOUT_REASONS` |
| `verified_at` | str | 带时区的 ISO 8601 | `INVALID_VERIFIED_AT` |

`evidence[]` 单项：

| 字段 | 校验规则 | 失败原因码 |
|---|---|---|
| `source_url` | 必须是 `http://` 或 `https://` | `INVALID_SOURCE_URL[i]` |
| `content_hash` | `sha256:` + 64 hex | `INVALID_EVIDENCE_HASH[i]` |
| `http_status` | 必须等于 200 | `EVIDENCE_HTTP_STATUS[i]` |
| `license_spdx` | 非空 | `MISSING_LICENSE_SPDX[i]` |
| `fetched_at` | 可解析的 ISO 8601 | `INVALID_FETCHED_AT[i]` |
| `verified_at` | 空或可解析 | `INVALID_EVIDENCE_VERIFIED_AT[i]` |
| `evidence_id` | 缺省时自动生成 `sha256(source_url, content_hash)[:16]` | — |

## 3. Canonical JSON

哈希必须可复算，所以序列化规则写死：

```python
json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
```

四个参数缺一不可：
- `sort_keys` —— 字典顺序不影响哈希
- `ensure_ascii=False` —— 中文标题不会因转义差异导致哈希漂移
- `separators=(",", ":")` —— 压掉空白
- `allow_nan=False` —— `NaN` 不是合法 JSON，出现即报错而不是静默写 `NaN`

## 4. 幂等键与 run_id

```python
idempotency_key = sha256_json({tool_name, tool_version, paper_uid, inputs})
run_id = f"{UTC:%Y%m%dT%H%M%SZ}-{paper_uid}-{idempotency_key[:8]}"
```

含义：**同样的工具、同样的版本、同样的论文、同样的输入 → 同一个幂等键**。
`run_id` 额外带时间戳，所以它标识"某一次执行"，幂等键标识"同一件事"。

数据库里 `runs.run_id` 是主键，`gates_log` 用 `(paper_uid, gate_name, rule_id, checked_at)` 做唯一约束，
所以重复 `register` 不会把门禁记录刷成 10 条、20 条。

## 5. 一个真实信封

```json
{
  "schema_version": "dsh-tc/1.0",
  "tool_name": "paper.verify",
  "tool_version": "1.0",
  "run_id": "20261206T063515Z-2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54-1f3c9a2e",
  "paper_uid": "2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54",
  "status": "ok",
  "artifact_hash": "sha256:….（paper.md 的文件哈希）",
  "idempotency_key": "sha256:….",
  "evidence": [
    {
      "source_url": "https://arxiv.org/abs/2612.xxxxx",
      "content_hash": "sha256:….",
      "fetched_at": "2026-12-05T14:22:31+00:00",
      "media_type": "text/html",
      "http_status": 200,
      "license_spdx": "NOASSERTION",
      "evidence_id": "9c1f…"
    }
  ],
  "payload": {
    "source_stage": "proceedings",
    "doi": "10.1145/xxxxxxx.xxxxxxx",
    "title": "Nexus: Native Mesh Generation with Diffusion",
    "spdx_license": "LicenseRef-Inria-NonCommercial"
  },
  "blocked_reasons": [],
  "verified_at": "2026-12-06T06:35:15+00:00"
}
```

## 6. 反模式（都被测试锁死）

| 反模式 | 后果 | 对应测试 |
|---|---|---|
| 让模型填 `artifact_hash` | 模型可以随便写一个 64 位 hex 蒙过去 | `test_artifact_hash` 相关断言 |
| 不校验 `artifact_hash` 的格式 | 空字符串也能"通过" | `validate()` 的 `INVALID_ARTIFACT_HASH` |
| `passed = not reasons`，通过时还往 `reasons` 追加 INFO | 成功被翻成失败（或反过来遮住真问题） | `test_visual_gate_pass_blank_and_determinism` |
| `if "NC" in spdx` 判断非商业 | `NCSA` 被误杀成非商业 | `test_spdx_gate_does_not_false_block_ncsa` |
| 只查 `import x` 不查 `__import__("x")` | 动态导入绕过零依赖 | `test_ast_gate` |

## 7. 想扩展一个字段

1. 加进 `ToolEnvelope` dataclass（给默认值，保持向后兼容）
2. 在 `validate()` 加原因码
3. 在 `tests/test_contract_gate.py` 加一条"故意写坏必须被拦住"的用例
4. 升级 `SCHEMA_VERSION` 小版本号，并在 `CHANGELOG.md` 记一行

顺序不能反：先有拦住坏数据的测试，再有字段。
