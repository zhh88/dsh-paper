# 四道确定性门禁

> 原则：**模型散文永远不是证据。** 每一次"通过"都必须能追溯到一次哈希运算、
> 一次 AST 解析、或一次双跑逐像素比对。

实现：`dshpaper/gates.py`（521 行，纯标准库）。
执行入口：`dshpaper verify`（`dshpaper/verify.py`）。

## 前置：gate 0 — 有没有人要

下面四道门禁回答「做得对不对」。gate 0 回答「有没有人要」，因此**刻意不进 `verify`，也不进 `check`**：
把需求没验证做成结构验收失败，会得到一条永远红的门禁——那正是删掉 gaussian-splatting 样例的原因。
无需求的文章是完全合格的免费内容，只是不能进付费包。

执行入口：`dshpaper demand --all [--topic DIR]`（只读，退出码恒为 0；报告不是 pass/fail）。

证据写在 manifest 的 `demand.signals`，每条必须有 `kind / tier / url / observed / observed_at`：

| tier | 含义 | 例子 |
|---|---|---|
| `attention` | 有人注意到 | GitHub star、浏览量 |
| `pain` | 有人被卡住 | issue 问怎么复现、论坛求助 |
| `purchase` | 有人愿意掏钱 | 具名买家报价、真实成交 |

判定：**1 条 `purchase`，或 2 条相互独立的 `pain`** → `VERIFIED`；否则 `UNVERIFIED`。
`status` 由 `demand.evaluate()` 从信号算出，**不读 manifest 里的 `status` 字段**——手写
`status: verified` 无法绕过。缺 URL、tier 拼写错误、缺观测日期的信号一律不计入。

信号还可以带两个**不参与判定**的字段：

| 字段 | 作用 | 规则 |
|---|---|---|
| `channel` | `github` / `media` / `venue` / `blog` / `forum` / `direct` / `other` | 只有 `blog` 算"我们自己发布的文章"；非法值记问题并降级为 `other` |
| `reach` | 可量化触达（star、阅读数） | 非负整数可累加；留空或写错都只记问题，**绝不提升信号档位** |

`dshpaper demand --all --funnel` 把同一批证据展开成"内容 → 触达 → 痛点 → 成交"。
这是给个人博客/SEO 路线用的诚实视图：写了文章只是漏斗顶部，tier 仍是 `attention`，
不会把 `UNVERIFIED` 变成 `VERIFIED`。没有阅读统计就不要填 `reach`，触达显示 0 比填假数字强。
靠痛点升到 `VERIFIED` 时报告会额外打印一行警告——主题有人卡住，不等于有人肯为我们的整理付钱。

`dshpaper package` 在打包付费合集时调用同一套判定：未验证的论文直接 `REFUSED`。
已经上架的商品可以在 bundle 里列 `allow_unverified_papers`，这属于显式的风险接受，
不是后门——打包结果会打印警告，包内 `README.md` 与 `listing.md` 也会写明哪些文章
「通过的是质量门禁，不是有人愿意付钱的证据」。

## 0. 总览

| # | 门禁 | 规则 ID | 输入 | 阻断条件 |
|---|---|---|---|---|
| 1 | `gate_1_fact_provenance` | `SOURCE_STAGE_AND_EVIDENCE_HASH` | envelope + paper.md + 证据快照目录 | 契约不合法 / 快照缺失 / 哈希不符 / DOI 形状错 / 域名越界 / 产物哈希不符 |
| 2 | `gate_2_spdx_license` | `PUBLICATION_ASSET_SPDX`<br>`EVIDENCE_PAGE_NOASSERTION` | SPDX 表达式 | 商业打包目标 + 非商业许可 |
| 3 | `gate_3_zero_dep_ast` | `ZERO_DEP_IMPORT_WHITELIST` | `repro_minimal.py` | 第三方 import / 动态导入 / 危险调用 |
| 4 | `gate_4_visual_determinism` | `VISUAL_DUAL_RUN_AND_STD` | 两次运行的 SVG + PPM | 哈希不一致 / 尺寸不符 / 灰度方差过低 |

`verify` 一次跑出 **5 条记录**（门禁 2 拆成"发布物"与"证据页"两条），任何一条 `passed=false` → `status=blocked`、退出码 4。

## 1. 事实与溯源

```python
gate_fact_and_provenance(envelope_dict, article_markdown, raw_evidence_dir,
                         expected_artifact_file=None, allowed_domains=None)
```

检查顺序（先便宜的、后贵的）：

1. `validate_envelope_dict()` —— 契约结构，任何一条原因码直接累积
2. 证据逐条：快照文件存在 → `sha256_file(snapshot) == evidence.content_hash`
3. `source_stage` ∈ `{preprint, accepted, proceedings, unknown}`
4. DOI 形状 `^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$`
5. 证据域名：默认走内置**可信证据源注册表**（见下），`--allowed-domains` 可覆盖
6. `artifact_hash` 与磁盘上的 `paper.md` 实际哈希比对

第 6 条是关键：它把"文章被改过"这件事变成可发现的。改了正文却不重跑 `verify`，
下一次任何人复跑都会得到 `ARTIFACT_HASH_MISMATCH`。

## 2. SPDX 许可

分类是**保守**的：不在安全名单里的一律当非商业处理。

| 输入 | 判定 | 说明 |
|---|---|---|
| `MIT`, `Apache-2.0`, `BSD-3-Clause`, `CC-BY-4.0`, `CC0-1.0`, `NCSA` … | 允许商业 | 见 `SAFE_SPDX_EXACT` |
| `CC-BY-NC-*`, `LicenseRef-*-NonCommercial`, `LicenseRef-Research-Only` | 阻断商业 | `NON_COMMERCIAL_EXACT` |
| 含 `non-commercial` / `research only` / `evaluation only` 的字符串 | 阻断商业 | `NC_PATTERNS` 正则兜底 |
| `NOASSERTION` | 阻断商业 | 没声明就是没授权 |
| 任意 `LicenseRef-*` | 阻断商业 | 需人工核实（例如 arXiv 默认的 `nonexclusive-distrib`） |
| 其它未知 token | 阻断商业 | 保守失败 |

两个刻意的设计：

- **阻断商业 ≠ 阻断发布。** `gate_spdx_license(x, target_commercial_bundle=False)` 会返回
  `passed=True, commercial_allowed=False`，附 `INFO_FREE_ONLY`。免费科普可以发，付费包不能打。
- **不用子串匹配。** `if "NC" in spdx` 会把 `NCSA`（UIUC/NCSA，宽松许可）误判成非商业。
  必须按 `[\s()]+` 切 token 后精确比对。这条有专门的回归测试。

## 3. 零依赖 AST

```python
gate_zero_dependency_ast("examples/<topic>/repro_minimal.py")
```

用 `ast.parse()` 而不是正则，因为正则挡不住这些：

| 绕过手法 | AST 能抓到的原因码 |
|---|---|
| `import numpy` | `THIRD_PARTY_IMPORT: numpy` |
| `from scipy import ndimage` | `THIRD_PARTY_IMPORT: scipy` |
| `__import__("torch")` | `FORBIDDEN_CALL: __import__` |
| `eval(open("x").read())` | `FORBIDDEN_CALL: eval` |
| `exec(code)` / `compile(src, ...)` | `FORBIDDEN_CALL: exec` / `compile` |
| `from os import *` | `WILDCARD_IMPORT` |
| `os.system(...)` / `os.popen(...)` / `os.spawn*` | `FORBIDDEN_OS_ATTR: system` 等 |

白名单 `ALLOWED_IMPORTS` 是**精确集合**，不是前缀匹配。
新样例需要新标准库时，改白名单 + 加测试 + 在 CHANGELOG 记一行。

## 4. 视觉确定性

```python
gate_visual_determinism(svg_run1, ppm_run1, svg_run2, ppm_run2,
                        expected_size=(800, 600), min_std=5.0)
```

为什么是这套组合：

| 选择 | 原因 |
|---|---|
| 输出 **SVG** | 纯文本，标准库能写能读，哈希稳定，不依赖字体渲染 |
| 输出 **PPM（P6/P3）** | 标准库能逐像素解析；PNG 需要 zlib 之外的编码知识，JPEG 更是不可控 |
| **双跑** | 单跑无法区分"确定性输出"和"恰好这次一样" |
| **不同输出路径** | 同一路径两次会互相覆盖，看起来"一致"其实只跑了一次 → `SAME_SVG_FILE` |
| **800×600 固定尺寸** | 尺寸漂移说明布局依赖了环境 |
| **灰度 std > 5.0** | 防"输出一张纯色图"骗过哈希一致性 |

PPM 解析器支持 P3（ASCII）与 P6（二进制），跳过 `#` 注释，兼容 CRLF。
早期版本用 `pixel_offset = idx + 1` 定位像素，遇到注释或 CRLF 会整体错位——
现在按 header 逐 token 解析，有 `test_ppm_p3_parser_supports_comments` 兜底。

## 5. 一个必须记住的 bug

早期实现里，门禁通过时会把 `INFO_*` 追加进 `reasons`，而判定语句是：

```python
passed = not reasons      # ← 通过时 reasons 里塞了 INFO，passed 立刻变 False
```

表现是"明明过了却报失败"，而且原因列表看起来一切正常。
正确写法是**先算 `passed`，再追加 INFO**：

```python
passed = not reasons
if passed:
    reasons.append(f"INFO_VISUAL_STD: ...")
```

现在门禁 4 就是这样写的。任何新增门禁都必须遵守这个顺序。

## 6. 加一道新门禁

1. 在 `gates.py` 写 `gate_xxx(...) -> GateResult`
2. `GateResult(gate_name, passed, commercial_allowed, reasons)` 四要素齐全
3. 在 `verify.py` 的 `gates` 列表加一条 `gate_entry(name, rule_id, result)`
4. 在 `tests/test_contract_gate.py` 加"通过"和"必须被拦住"两条用例
5. `dshpaper check --topic examples/<demo>` 复跑全绿

第 4 步是硬要求：**没有反向用例的门禁等于没有门禁。**

## 可信证据源注册表

`TRUSTED_EVIDENCE_DOMAINS` 与 `TRUSTED_HOST_SUFFIXES` 在 `dshpaper/gates.py`，按**来源类别**登记：

| 类别 | 域名 |
|---|---|
| 出版商 / DOI | `doi.org` `dl.acm.org` `ieeexplore.ieee.org` `link.springer.com` `openaccess.thecvf.com` `www.sciencedirect.com` `onlinelibrary.wiley.com` `www.usenix.org` `proceedings.mlr.press` |
| 预印本 / 开放评审 | `arxiv.org` `export.arxiv.org` `openreview.net` |
| 索引与社区 | `kesen.realtimerendering.com` `paperswithcode.com` `huggingface.co` |
| 代码托管 | `github.com` `api.github.com` `raw.githubusercontent.com` `gitlab.com` |
| 托管后缀 | `*.github.io`（论文项目页的常见形态） |

三条语义约定：

1. **不再把某一篇论文用到的域名写成常量。** 之前 `verify` 里写死 `{"arxiv.org", "kesen.realtimerendering.com"}`，
   第 2 篇一加项目页与官方仓库就报 `EVIDENCE_DOMAIN_NOT_ALLOWED`——这是把样例的事实当成了普适规则。
2. **后缀放行必须留痕。** `*.github.io` 谁都能开，靠后缀放行的证据会追加
   `INFO_EVIDENCE_DOMAIN_SUFFIX[i]`，写进 `gate_report`。INFO 不参与 `passed` 判定。
3. **显式白名单是穷举的。** 传了 `--allowed-domains` 就只认那几个，后缀规则不再叠加——
   否则调用方给的限制会被悄悄放宽。

## 发布目标：`--target free|commercial`

`gate_spdx_license` 早就支持 `target_commercial_bundle`，但 `verify` 曾把它写死成 `True`，
后果是**任何非商业许可的论文都永远过不了门禁**——而免费科普恰恰是这套流水线的主要用途。

现在 `dshpaper verify --target free`（默认）下，非商业许可会得到：

```
status            ok          # 可以发布
publishable       true
commercial_allowed false      # 但不可打包售卖
commercial_blockers ["PUBLICATION_ASSET_SPDX"]
```

`--target commercial` 下同一篇会被 `COMMERCIAL_BLOCKED_BY_LICENSE` 拦下，退出码 4。

**商业可行性只按「会进商业包」的资产判**：`EVIDENCE_PAGE_NOASSERTION` 这一行（第三方页面留痕）
不参与聚合，因为快照永不转售（见 `NOTICE`）。

## 门禁之外：数字溯源审计

这四道门禁的共同盲区是**它们都不读正文里的数字**。`gate_1` 校验的是「快照存在且哈希未变」，
这说的是可达性，不是真实性：一篇从未保存 PDF 的文章，指标全凭记忆写，四道门禁照样全绿。

`dshpaper audit` 是补丁，不是第五道门禁——因为它需要「全文快照 + 人工确认列归属」这类
门禁不该承担的成本。它的判定见 README 5.1 节，核心只有一句：

> 数字要么在原文里，要么写成能被读者复算的算式；两样都不是，就是不可核验。

第一次跑出来的结果是：`sparse-to-complete` 37 个指标数字，可查 4 个（11%），
`nexus-mesh-diffusion` 30 个里可查 2 个（7%）。这不是笔误，是流程的结构性缺口——
PDF 读完了却没入库，而且 `capture` 的 500 KB 上限让 4–50 MB 的全文根本进不来。
补上全文之后两篇都是 100%。

教训与 §5 那条一样：**没有哪一道检查会因为"没被调用"而报错**。
