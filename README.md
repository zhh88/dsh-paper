# dsh-paper

**一条把顶级期刊论文变成可验证数字化资产的本地流水线。**

零第三方依赖 · 零云端 API 账单 · 断网可跑 · 每条结论必须过确定性门禁。

在线站点 **<https://zhh88.github.io/dsh-paper/>** —— 由 `site/` 里的 Markdown 每次 push 自动构建发布。

```
论文（arXiv / SIGGRAPH / RSS / ICRA）
        │  radar 抓取 · 人工选题
        ▼
   四段长文 + 零依赖最小复现 + 复现仓库 + 分发物料
        │  四道门禁：证据哈希 / SPDX / AST 零依赖 / 视觉双跑
        ▼
   paper_uid 贯穿：manifest → 证据快照 → 门禁报告 → SQLite 飞轮 → 站点 meta
        │
        ▼
   知识库站点 / 复现仓库 / 四平台分发 → metrics 回流
```

它不是一个"用 AI 写文章"的工具。它是一个**验收系统**：模型可以生成草稿，
但没有任何一段文字能自证为真——真相只能来自可复算的哈希、AST 检查和双跑一致的像素。

---

## 1. 它解决什么问题

生产一篇技术长文，真正贵的不是写字，是**事后被证明写错了**。

| 常见失败 | dsh-paper 的应对 |
|---|---|
| 引用了一篇不存在的论文 / 记错 DOI | 证据必须落盘快照 + SHA-256，manifest 里对不上就直接 block |
| 把 `fTetWild`（C++）写成 `pytetwild`（Python 包） | 发布前检查清单 + 结构验收脚本强制核对 |
| "复现"其实是 `pip install` 了官方仓库 | 门禁扫描 AST，只许标准库 import，第三方一律拦下 |
| 图是模型"画"的，两次跑不一样 | 视觉门禁双跑比对 SVG 哈希 + PPM 像素一致性 + 灰度方差 |
| 用了 NC 许可的代码却在卖钱 | SPDX 解析器把非商业许可标成 `commercial_allowed=false` |
| 文章发出去就断了，不知道哪篇有效 | `paper_uid` 把阅读、下载、订单写回同一张表 |

一句话：**模型负责产出，代码负责否决。**

## 2. 30 秒上手

```bash
git clone git@github.com:zhh88/dsh-paper.git
cd dsh-paper
python -m dshpaper --help
```

只要 Python 3.10+，没有任何 `pip install`。

```bash
# 1) 结构验收：三个内置样例，纯离线
python -m dshpaper check --topic examples/vio-fusion            # 23 项
python -m dshpaper check --topic examples/nexus-mesh-diffusion  # 26 项
python -m dshpaper check --topic examples/sparse-to-complete    # 24 项

# 2) 四道门禁 + 写入飞轮
python -m dshpaper verify \
  --manifest examples/nexus-mesh-diffusion/paper-manifest.json \
  --evidence-dir agent/state/evidence/2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54 \
  --artifacts-dir agent/state/artifacts/2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54 \
  --gate-report agent/state/gate_results/2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54.json \
  --register

# 3) 查这条论文的完整链路
python -m dshpaper flywheel report --paper-uid 2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54

# 4) 生成知识库站点并验收
python -m dshpaper site build --site-root site --base-url "https://zhh88.github.io/dsh-paper"
python -m dshpaper site verify --site-root site    # 项数随论文数增长

# 5) 离线单元测试
python -m unittest discover -s tests -v            # 38 项
```

预期结果：`check` 全绿、`verify` 四门禁通过、`report` 显示 2 篇 / 6 证据 / 10 门禁记录 / 7 指标、`site verify` 全绿、测试 38/38。

## 3. 命令一览

| 命令 | 作用 | 需要联网 |
|---|---|---|
| `dshpaper init [--db P] [--describe]` | 建 `data/flywheel.db` 六张表 | 否 |
| `dshpaper radar` | arXiv RSS / API / HF Daily Papers → `inbox/` | **是** |
| `dshpaper watch` | 无 RSS 页面的 ETag + 正文哈希变更监测 | **是** |
| `dshpaper new --slug X --title T` | 从 rubric 生成话题脚手架，并列出待办 | 否 |
| `dshpaper check --topic DIR` | 单话题结构验收（四段 / 纪律 / 零依赖 / badge / 分发） | 否 |
| `dshpaper rubric --topic DIR` | 同一套 rubric 的机器可读视图（JSON） | 否 |
| `dshpaper agent run --topic DIR` | 本地模型补写草稿 + 预测合并后门禁 | 否（走本机 Ollama） |
| `dshpaper distribute --manifest M` | 生成 Creem / Gumroad 上架物料与到手金额 | 否 |
| `dshpaper verify --manifest M [--target free\|commercial]` | 四道门禁 + 回写 manifest + 可选写库 | 否 |
| `dshpaper audit --topic DIR \| --all` | 数字溯源审计：正文里的指标数字是否真在论文原文里 | 否 |
| `dshpaper demand --all [--topic DIR] [--funnel]` | gate 0 需求证据报告；`--funnel` 看内容→触达→痛点→成交 | 否 |
| `dshpaper package --bundle products/X.json` | 打包成可售合集（含可售性拒绝检查） | 否 |
| `dshpaper flywheel uid/capture/append/register/report` | 主键、证据快照、追加全文证据、写库、链路查询 | `capture` / `append` 需联网 |
| `dshpaper site build/verify/import/dark-svg` | 静态站点生成与验收 | 否 |

每个子命令也能独立运行，参数定义只有一份：

```bash
python -m dshpaper.verify --help
python -m dshpaper.radar --help
```

## 4. 从 1 篇到 N 篇：标准是数据，不是 if/else

第 2 篇论文不需要改代码。验收规则写在 `templates/rubric.json` 里，
三个消费者共用同一份：`check`（打印）、`new`（脚手架）、`agent`（修复闭环）。

```bash
# 1) 建脚手架：四段正文 + repro + tests + README + 分发物料一次生成
dshpaper new --slug nerf-slam --title "神经辐射场 SLAM" --discipline rendering

# 2) 它不会自动变绿——失败的项就是待办清单
dshpaper check --topic examples/nerf-slam

# 3) 让本地模型补"文字缺口"（代码缺口它不碰，也不该碰）
dshpaper agent run --topic examples/nerf-slam --model qwen3:14b
```

四种 `discipline` 对应四套判据，加一类只改 JSON：

| discipline | 额外强制什么 |
|---|---|
| `registration` | 逆变换真值、`apply(c, d)` 签名、控制点噪声与残差分离 |
| `rendering` | 指标定义、场景前提、原文分辨率与硬件声明 |
| `generative` | 输入条件、无官方代码边界、消融与局限性 |
| `generic` | 输入条件、消融、局限性、自绘素材（新方向先用这套） |

**为什么门禁不放宽**：`new` 生成的骨架故意过不了 `check`（脚本 `SystemExit`、
测试 `self.fail`）。一个能自己变绿的脚手架，等于给空壳文章发了合格证。

### 判据里不许出现某篇论文的常数

第一个版本把 `rendering` 判据写成「正文必须含 `1080p`、`30 FPS`、`RTX 2080`」——
这三个字符串是第 1 篇（3D Gaussian Splatting）的事实。第 2 篇一进来，脚手架就提示
「去补 RTX 2080」，而那是**逼模型编造**，恰好是这套系统存在的目的的反面。

所以规则引擎现在有两条「从论文自己取值」的类型：

| 规则类型 | 写法 | 语义 |
|---|---|---|
| `meta_echo` | `{"type":"meta_echo","meta_key":"hardware"}` | 读 `paper.md` frontmatter 的 `hardware`，要求其值出现在**正文**里 |
| `code_status` | `{"type":"code_status","file":"paper.md"}` | 读 `official_code`：有仓库就必须点明可获取，没仓库就必须写「无官方代码」 |

两个细节是必须的：

- **frontmatter 先剥掉再匹配**。否则 `hardware: "RTX 2080"` 自己就满足了自己。
- **占位符不算事实**。`【待核实：硬件型号】` 一律判定失败，防止 agent 把占位符搬进正文充数。

判据只约束**结构**（你必须声明并复述），事实仍归论文。

## 5. 四道门禁

**先说 gate 0：需求门禁。** `dshpaper demand --all` 独立于下面四道门禁——那四道问「做得对不对」，
gate 0 问「有没有人要」。信号分三档：`purchase`（有人明确愿付/已付）、`pain`（有人卡在复现上）、
`attention`（star、浏览）。**1 条购买信号或 2 条独立痛点信号**才算 `VERIFIED`；关注信号不算需求。
`status` 由信号算出，manifest 里手写 `status: verified` 无效。无信号的文章可以做免费科普，
但 `dshpaper package` 会拒绝把它放进付费包；已上架商品可在 bundle 里显式列
`allow_unverified_papers` 继续维护，代价是包内 README 与 listing 都打印警告。

`dshpaper demand --all --funnel` 是同一批证据的营销视角：已发布文章数、可量化触达、
痛点、购买，以及每一步的下一步建议。博客文章只在 `channel=blog` 时计入"内容"，
它的 tier 仍是 `attention`——**写文章和拿 star 一样，都不解锁付费包**。
没有阅读统计就留空 `reach`，不填猜测数字。当前实测：`sparse-to-complete`
因官方仓库两条独立复现受阻记录（issue #2 缺评估协议、issue #1 缺许可证）升为 VERIFIED；
`buyers_confirmed=0` 仍写在报告里，痛点验证不等于定价验证。

`dshpaper verify` 依次判定，任何一道不过即 `status=blocked`、退出码 4：

| 门禁 | 规则 ID | 判据 |
|---|---|---|
| `gate_1_fact_provenance` | `SOURCE_STAGE_AND_EVIDENCE_HASH` | 证据快照存在、SHA-256 与 manifest 一致、`source_stage` 合法、DOI 形状合法、证据域名在可信注册表内、`paper.md` 的 `artifact_hash` 与磁盘一致 |
| `gate_2_spdx_license` | `PUBLICATION_ASSET_SPDX` / `EVIDENCE_PAGE_NOASSERTION` | SPDX 表达式解析；命中 NC 家族 → `commercial_allowed=false`（阻断商业打包，不阻断免费科普）；`NCSA` 不会被 `"NC" in str` 误杀 |
| `gate_3_zero_dep_ast` | `ZERO_DEP_IMPORT_WHITELIST` | `ast` 解析 `repro_minimal.py`，拦截第三方 import、`__import__`、`eval`、`exec`、`import *` |
| `gate_4_visual_determinism` | `VISUAL_DUAL_RUN_AND_STD` | 同一脚本跑两次：SVG 哈希必须一致，PPM 逐像素必须一致，灰度标准差 > 5.0（防纯色糊弄） |

两道门禁各自有一个「写死就错」的开关：

- **证据域名**走 `TRUSTED_EVIDENCE_DOMAINS` 注册表（出版商 / 预印本 / 索引 / 代码托管，
  加 `*.github.io` 项目页）。之前写死成第 1 篇的两个域名，第 2 篇一加项目页和官方仓库就误报。
- **发布目标** `--target free|commercial`，默认 `free`。之前把资产许可写死成
  「按商业打包判」，导致**任何非商用许可的论文永远过不了**。现在非商用许可会得到
  `publishable=true, commercial_allowed=false` ——可以免费发，不能卖。

设计取舍写在 [`docs/gates.md`](docs/gates.md)：为什么用 PPM 而不是 PNG（标准库可解析）、为什么双跑而不是单跑、为什么拒绝"通过时追加 INFO 到 reasons"（会让 `passed = not reasons` 翻假）。

### 5.1 门禁管不到的那一半：数字到底从哪来

四道门禁证明的是「这个 URL 被取过、字节没变、许可证能解析」。它们**不读正文里的数字**。
于是一篇从头到尾没存过 PDF 的文章，可以四道门禁全绿——它的每一个 PSNR 都可能是抄的、记错的、
或者编的，而门禁看不出来。

`dshpaper audit` 补这一半：

```bash
python -m dshpaper audit --all          # 4 篇通用
python -m dshpaper audit --topic examples/sparse-to-complete --json
```

它抽取正文里所有 ≥2 位小数的字面量（像「实测结果」的形状，而不是「4 张照片」），逐个去证据快照里找，
给出四档结论：

| 结论 | 含义 | 是否阻断 |
|---|---|---|
| `exact` | 原文逐字存在 | 否 |
| `embedded` | 存在，但排版上与邻列黏连（表格同格）。若能整行对齐，列归属由顺序背书 | 否 |
| `derived` | 原文没有这个数，但能由原文两个数值相减精确复现（消融差值） | 取决于正文是否写出算式 |
| `absent` | 找不到 | **是** |

`embedded` 还分两种。原文里的表格是这样一个文本 run：

```
MeshAnything0.3270.1280.2640.110
```

数字之间没有分隔，单看无法判断哪个是 HD、哪个是 CD。但**顺序**是可比的：
正文那一行若原样复现了 `0.3270.1280.2640.110`，列映射就不需要人猜。
`audit` 会对每一行 Markdown 表格做这个串联比对，报 `NUMBERS_SEQUENCE_VERIFIED`。
一篇 6 行表的文章因此从「24 个数字待人工确认」变成「22 个由顺序背书，剩 2 个在正文叙述里」。

对 `absent` 的处理是这里唯一有争议的设计：消融表的差值通常是作者自己减出来的，
直接判红会制造噪音；判绿又会放过编造。折中办法是**要求把算式写进正文**——
`audit` 会去正文里找 `20.360 − 18.522`，找到才算 `derived`，找不到仍是阻断项
（`NUMBERS_DERIVED_UNANNOTATED`）。读者能自己复核的派生量不是问题，不能复核的才是。

首次运行暴露的真实缺陷：`examples/sparse-to-complete` 的 37 个指标数字里，
证据链可查 **4 个（11%）**——34 个 Table 1/2 数值只存在于一个从未入库的 PDF 里。
`examples/nexus-mesh-diffusion` 更差：**2/30（7%）**。两篇在此前都是"四道门禁全绿"的状态。

把 arXiv 全文登记为证据之后：

| 论文 | 全文 | 指标数字 | 精确 | 黏连 | 派生 | 缺失 | 可查率 |
|---|---|---|---|---|---|---|---|
| sparse-to-complete | 3.87 MB | 42 | 29 | 10 | 3 | 0 | **100%** |
| nexus-mesh-diffusion | 52.36 MB | 30 | 6 | 24 | 0 | 0 | **100%** |

**为什么当初会漏**：`capture` 的 `--max-bytes` 默认 500 KB，而论文 PDF 是 4–50 MB；
更糟的是超限时它只读前缀、照旧算哈希、照旧报 `ok` —— 一份 500 KB 的残片能在 `gate_1` 里自证清白。
现在 `--max-bytes 0` 表示不限，超限记 `TRUNCATED` 且不写快照；补全文用 `flywheel append`，
索引与哈希由代码排，不再手改 manifest：

```bash
python -m dshpaper flywheel append \
  --manifest examples/<topic>/paper-manifest.json \
  --evidence-dir agent/state/evidence/<paper_uid> \
  --url "https://arxiv.org/pdf/XXXX.XXXXX" \
  --license CC-BY-4.0 --license-source "arXiv abstract page"
```

PDF 文本提取不引入任何依赖：`dshpaper/pdftext.py` 用 `zlib` 解 FlateDecode 流，
再把 TeX 为字距拆开的片段接回去（`(Captur)8(es)` → `Captures`）。子集字体（CID）解不出来的
PDF 会被判 `FULLTEXT_UNREADABLE`，而不是"零命中所以零溯源"——静默给 0 分比报错更危险。

**它仍然不证明结论对不对。** 数字对得上原文，只说明"没记错"；至于这个消融是否说明问题、
这个指标是否代表真实场景，机器判不了，只能靠人。

### 5.2 成本：`cost_usd = 0` 是设计缺陷，不是省事

两篇论文的 manifest 里 `cost_usd` 长期是 `0`。原因不是漏填，而是**这个字段只记 token**——
两篇都是人机协作写的，token 花了不到一块钱，于是它诚实地报告了 0，然后被读成"这篇不要钱"。
`duration_ms` 更糟：它是 `verify` 跑了两秒，跟"写这篇花了多久"毫无关系。

现在 manifest 里有一个 `effort` 块，**两种投入分开记，不许混**：

| 类别 | 来源 | 例子 |
|---|---|---|
| `measured` | 机器数出来的 | 机器秒数、正文行数、复现代码行数、测试行数 |
| `declared` | 作者自报 | 人时**区间** + 依据（`basis`）+ 来源标记（`self_reported`） |

人时是**区间**而不是点值。点值会假装精确——那正是 `score: 8.0` 犯过的错（两篇都 8.0，
仓库里没有任何代码算它）。区间做盈亏平衡足够，且承认了不确定性。

```bash
python -m dshpaper audit --all --hourly-rate 50     # 给时薪才折钱
python -m dshpaper audit --all                      # 不给就只报人时
```

**时薪没有默认值，这是故意的。** 你的时间值多少钱，这个工具无从知道；写死一个 `$50/h`
就是重犯 rubric 里硬编码 `1080p / 30 FPS` 的错——一个恰好对某一种情况成立的常数，其余情况全在撒谎。

跑出来的真实结果（时薪 $10，token 按 $0.5/M in、$2/M out）：

| 论文 | 产物行数 | 人时（自报） | 算力 | 成本 | $9 | $19 | $49 |
|---|---|---|---|---|---|---|---|
| nexus-mesh-diffusion | 555 | 6–11 h | $3.90 | $64–114 | 15 单 | 7 单 | 3 单 |
| sparse-to-complete | 750 | 8–14 h | $6.20 | $86–146 | 19 单 | 9 单 | 4 单 |
| **合计** | 1305 | **14–25 h** | **$10.10** | **$150–260** | — | **16 单** | — |

回本单量一律取**成本上限**（保守），净单价按 `distribute` 的费率表算（含平台抽成与出款摊销）。

三个结论，按重要性排：

1. **token 占成本的 3.4–4.2%。** 即使把 token 估算放大五倍，它仍是"零头"。
   "这东西是 AI 写的所以应该很便宜"这个直觉，在成本表上是错的：便宜的是算力，贵的是判断。
2. **结论对时薪极其敏感。** 同一批内容，按 $50/h 算是 72 单回本，按 $10/h 算是 16 单——
   差 4.5 倍。所以时薪必须是 manifest 里显式声明的假设，不能藏在代码里。
3. **$9 档依旧不成立。** 19 单/篇意味着按 1% 转化要 1900 阅读/篇；这对"复现一篇 SIGGRAPH
   论文"的极小众需求仍然偏高。$19 档 9 单、$49 档 4 单，更现实。

结论指向的不是"再写 50 篇"，而是**合集（获客只付一次）或 B2B（提高单价）**——见 5.3。

`effort` 缺失时审计报 `EFFORT_NOT_DECLARED` 并阻断——**没有声明人力，就不能声称成本已被度量。**

### 5.3 打包：卖的是分析，不是论文

`dshpaper package` 把若干篇打成一个可售卖的合集：

```bash
python -m dshpaper package --bundle products/siggraph-2026-repro-kit.json
```

产物是 `dist/<slug>/` 加一个 zip，里面是文章、复现代码、自绘 SVG、证据收据、审计报告、哈希清单。

**它首先是拒绝器。** 以下任一情况直接拒绝打包，不是警告：

| 拒绝原因 | 为什么 |
|---|---|
| `含论文 PDF / 位图` | 转售别人的原件是侵权，不是"方便买家" |
| `指标数字可查率 < 100%` | 无法溯源的数字不能拿来卖钱 |
| `缺 repro_minimal.py` | 买家拿不到可跑的东西，就只是一篇文章 |
| `没有 effort 声明` | 无法计算成本，也就无法定价 |
| `输出目录已存在` | 打包工具不替你删文件 |

证据以 `URL + SHA-256 + 许可证` 的形式随包（`evidence/*.json`），买家自己下载、自己算哈希。
这样既绕开了"再分发论文"的版权问题，又比"相信我"强：**可核验，但不侵权。**

许可被拆成两层，这是必须说清的地方：

- **本包授予买家的**：自写分析、自绘 SVG、自写代码——由 `license.grant` 声明
- **论文原始许可**：只作为引用边界告知买家。`CC-BY-4.0` 的允许商用，arXiv 默认许可的不能

合集定价 29 美元（单篇 19，省 24%）。到手金额取决于渠道，差价不是零：

| 渠道 | 到手 | 回本 | 说明 |
|---|---|---|---|
| Creem | $27.12 | 10 单 | 提现走支付宝，费率最低 |
| **Gumroad（本轮先用）** | **$23.97** | **11 单** | 提现只能 PayPal，10%+$0.50 之外还有通道 2.9%+$0.30 |

选 Gumroad 不是因为它便宜——它每单少 $3.15——是因为这一轮要的是"有没有人愿意付钱"的信号，不是毛利。
合集省下来的不是内容成本，是获客成本：一个读者只付一次转化（分开卖要 16 单）。

已实测：解压后 `cd repro/<slug> && python repro_minimal.py && python -m unittest discover -s tests`
全部通过，不需要任何第三方依赖。

## 6. paper_uid：每篇论文一个主键

```
2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54
└─┬─┘ └──┬───┘ └──────────┬──────────┘ └────┬───┘
 year   venue            slug          sha256(year,venue,slug,title,doi,arxiv)[:8]
```

它同时出现在六处，任何一处对不上都能被查出：

```
examples/<topic>/paper-manifest.json       paper_uid 字段
examples/<topic>/paper.md                  frontmatter
site/public/papers/<slug>/index.html       <meta name="paper_uid">
agent/state/evidence/<paper_uid>/          证据快照目录
agent/state/gate_results/<paper_uid>.json  门禁报告
data/flywheel.db                           papers / evidence / runs / gates_log / metrics / costs
```

`register` 是幂等的：同一 `paper_uid` 重复注册不会产生重复证据行，`metrics` 按 `(period, paper_uid, platform)` 覆盖更新。

## 7. 本地 4090 智能体（可选增强）

流水线本身不需要模型。接上本地模型后，`dsh` 只做**受控编排与草稿生成**，
事实仍由门禁裁决，外部发布永远是人工闸门。

已验证形态（2026-12，RTX 4090 24GB）：

```bash
ollama pull qwen3:14b        # 20.9GB 的 32b 实测 2.18 tok/s，不适合作 agent 主力
cd E:/zh/apps/dsh/deepseek-harness
pnpm install && pnpm build
pnpm dsh --profile headless \
  --patch "E:/zh/apps/dsh/dsh-paper/agent/local-ollama.patch.yml" \
  "读 inbox/ ，列出今天值得拆解的 3 篇论文，给出理由与风险"
```

`agent/local-ollama.patch.yml` 干三件事：关掉全部云端 provider、把 OpenAI 兼容路由指向
`http://127.0.0.1:11434/v1`、把沙箱 cwd 与 session 落盘钉死在仓库内。
踩过的坑（`clampMaxTokensToContext` 兜底成 1、`/no_think` 无效必须 `reasoning_effort:none`、
`compat` 必须下沉到模型级）逐条记录在 [`docs/agent-local-4090.md`](docs/agent-local-4090.md)。

## 8. 目录结构

```
dsh-paper/
├── dshpaper/                 可执行产品本体（纯标准库）
│   ├── contract.py           Tool Contract v1：canonical JSON / 双哈希 / 幂等键
│   ├── gates.py              四道确定性门禁
│   ├── schema.py             SQLite 六张表
│   ├── flywheel.py           paper_uid 生成、证据抓取、注册、报告
│   ├── verify.py             单篇跑门禁并回写
│   ├── check.py              单话题结构验收
│   ├── radar.py              arXiv / HF 情报雷达
│   ├── watch.py              无 RSS 页面变更监测
│   ├── cli.py                统一入口
│   └── site/                 静态站点：build / verify / import / dark-svg
├── examples/                 三个可运行样例（配准 / 生成 / 渲染）
│   ├── vio-fusion/           配准类：逆变换真值 + 残差噪声分离
│   ├── nexus-mesh-diffusion/ 生成类：无官方代码的机制复现
│   └── sparse-to-complete/   渲染类：轨迹规划 + 数字逐条溯源
├── site/                     content（Markdown 主权）+ assets + public（构建产物）
├── docs/                     架构、契约、门禁、飞轮、数据源、分发、Agent
├── templates/                顶刊拆解长文模板
├── inbox/                    情报收件箱（radar 自动写入）
├── config/                   watch_pages.json / paper-feeds.opml
├── agent/                    本地模型 patch + 运行态目录
├── data/flywheel.db          SQLite 单文件飞轮
└── tests/                    25 项离线测试 + 夹具
```

### 站点发布

`site/public/` 不进版本库，由 `.github/workflows/pages.yml` 自动构建发布到
**<https://zhh88.github.io/dsh-paper/>**。任何改动 `site/content/`、`site/assets/`、
`dshpaper/site/` 或 `examples/` 的 push 都会触发：

```
push → 探测 Pages 是否启用 → configure-pages → build + verify（不过就中断）
     → upload-pages-artifact → deploy-pages
```

探测那一步是必要的：GITHUB_TOKEN 无权创建 Pages 站点（GitHub 把它归为管理员操作，
`POST /repos/{owner}/{repo}/pages` 会返回 `Resource not accessible by integration`），
所以首次需要在 Settings → Pages 把 Source 设成 **GitHub Actions**，之后全自动。
未启用时工作流输出一条 notice 并跳过部署，不会把 CI 拖红。

本地预览：`python -m dshpaper site build --site-root site`，然后打开 `site/public/index.html`。

## 9. 设计原则（不可妥协）

1. **零依赖最小复现是基石。** 每篇论文先有一份纯标准库可跑实现，再谈依赖库和 C++/引擎移植。
2. **算法残差与控制点噪声必须分开写。** 没声明噪声水平的"<5cm 残差"是可疑结论，禁止发布。
3. **包名、版本、论文元数据发布前逐一核实。** `fTetWild` 与 `pytetwild` 是两个东西，写进检查清单。
4. **complete = 测试通过 + 端到端实跑。** 代码写完不算完，要在干净环境从零跑通并留存输出。
5. **模型不能自证。** 任何"通过"必须能追溯到一个哈希、一次 AST 解析或一次双跑比对。
6. **先本地 Markdown，后多平台。** 平台只做派生，不做首稿。

## 10. 边界与诚实声明

- **样例论文的正文是结构演示**，元数据（DOI / arXiv / 许可）已按一手源核实，但复现是**机制复现**，不是论文训练模型的复刻。`examples/nexus-mesh-diffusion` 明确标注"无官方代码"。
- **图片全部自绘**（`examples/*/assets/*.svg`），不复制论文原图。
- **云端部署已实跑**：CI 三档（3.10 / 3.11 / 3.13）与 Pages 发布流水线均在 GitHub 上真实执行通过，站点可从公网访问。
- **未完成的验证**：物理拔网线测试、门禁失败自动回灌修复闭环、Gumroad / Creem / Google Play 的实际收款链路——只有方案，没有实跑证据。
- **Windows 沙箱是部分强制**，不能承担"物理气隙"的安全承诺；气隙要靠断网 + 本地模型 + 人工闸门，不能只靠 deny 列表。
- 平台费率、免费额度这类**规则类事实**标注了核实日期（2026-12），过期必须重查。

## 11. 文档

| 文档 | 内容 |
|---|---|
| [`docs/README.md`](docs/README.md) | 文档索引与阅读顺序 |
| [`docs/architecture.md`](docs/architecture.md) | 分层架构、数据流、与 DeepSeek Harness 的接通点 |
| [`docs/quickstart.md`](docs/quickstart.md) | 从零到一篇过门禁的论文 |
| [`docs/contract.md`](docs/contract.md) | Tool Contract v1 字段与校验规则 |
| [`docs/gates.md`](docs/gates.md) | 四道门禁的判据、取舍与反例 |
| [`docs/flywheel.md`](docs/flywheel.md) | paper_uid 规则与六张表 |
| [`docs/sources.md`](docs/sources.md) | 论文数据源、额度、发布日核实 |
| [`docs/reproduction.md`](docs/reproduction.md) | 复现仓库规范 |
| [`docs/distribution.md`](docs/distribution.md) | 一鱼多吃分发 SOP |
| [`docs/monetization.md`](docs/monetization.md) | 收款路径：Creem / Gumroad 费率与大陆提现事实 |
| [`docs/assets-protection.md`](docs/assets-protection.md) | 资产分级、双许可、历史清除步骤 |
| [`docs/toolchain.md`](docs/toolchain.md) | 工具链与许可边界 |
| [`docs/agent-local-4090.md`](docs/agent-local-4090.md) | 本地 4090 实测结论 |
| [`docs/agent-dsh-integration.md`](docs/agent-dsh-integration.md) | dsh 源码级接通评估 |
| [`docs/agent-plan.md`](docs/agent-plan.md) | Agent 接入 P0–P4 清单 |
| [`docs/checklists/pre-publish.md`](docs/checklists/pre-publish.md) | 发布前零错误清单 |

## License

双许可，按资产类型区分（逐目录清单见 [NOTICE](NOTICE)）：

| 资产 | 许可 | 你能做什么 |
|---|---|---|
| 代码（`dshpaper/**`、`tests/**`、`.github/**`） | [MIT](LICENSE) | 复制、改造、商用、闭源分发 |
| 内容（`site/content/**`、`examples/**`、`docs/**`、`templates/**`） | [CC BY-NC-SA 4.0](LICENSE-CONTENT) | 转载翻译须署名、以同协议共享，**不得商用** |
| 证据快照（`agent/state/evidence/**`） | 不属于本仓库 | 版权归原权利人，仅为复算哈希存在，不得转售 |

商业使用内容资产需单独授权。样例论文的 `license_spdx` 会进 `gate_2_spdx_license`：
NC 许可的仓库，`dshpaper distribute` 直接拒绝生成商业物料。
