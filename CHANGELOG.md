# Changelog

所有重要变更记录在此。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### Added

- **需求深挖（2026-12-08）**：把"有需求"从直觉改成可核对证据。S2C-3D 官方仓库 issue #2
  （Wusheep 请求复现 Table 1 的场景划分/位姿对齐/数据集，作者 12-01 补齐后关闭）与
  issue #1（ghost 在跑代码前发现缺许可证）是两条**独立真实痛点**，按既有规则把
  `sparse-to-complete` 从 UNVERIFIED 升为 VERIFIED；`buyers_confirmed` 仍为 0，
  报告额外警告"痛点验证≠定价验证"。Nexus 记录 SIGGRAPH 收录、Best in Show、
  第三方综述与本站文章，均为 `attention`；TSDF 二次检索仍为零。
- **`dshpaper demand --funnel`**：新增 `channel` / `reach` 字段与漏斗视图，输出
  "已发布内容 / 可量化触达 / 痛点 / 购买 / 下一步"。博客文章只算漏斗顶部，
  不参与 VERIFIED 判定；没有阅读统计就留空，不臆测。单测 107 → 111。
- **站点精致化与转化**：静态站加入 canonical、Open Graph、Twitter card 元信息；
  paper 页可按 frontmatter `cta_url/cta_title/cta_copy/cta_label` 显示商品入口，
  并附 `paper_uid` 证据链说明。免费/未验证的 TSDF 页**没有**购买按钮。
  站点验收 47/47，线上 `https://zhh88.github.io/dsh-paper/` 已发布。
- 合集豁免收敛：`allow_unverified_papers` 只保留仍无信号的 `nexus-mesh-diffusion`；
  `sparse-to-complete` 已按规则验证，不再靠豁免进入付费包。
- **gate 0：需求证据门禁**。`dshpaper demand --all [--topic DIR]` 只读出报告，
  manifest 新增 `demand.signals`（`kind/tier/url/observed/observed_at`）。三档信号：
  `purchase`（愿付/已付）、`pain`（卡在复现）、`attention`（star/浏览）。**1 条购买
  或 2 条独立痛点**才算 `VERIFIED`；`status` 由代码从信号计算，manifest 手写无效。
  `dshpaper package` 拒绝未验证论文进入付费包；已上架商品可在 bundle 里列
  `allow_unverified_papers` 显式豁免，包内 README 与 listing 均打印警告。
  刻意不塞进 `check`/`verify`——需求为零是事实，不是结构错误，做成永远红的门禁
  等于重犯 gaussian-splatting 的错。
- 首轮查证结论：**4 篇样例 0 篇 VERIFIED**（已被上面的 2026-12-08 深挖更新，此条保留为过程记录）。两篇已上架商品属于先供给后验证；
  S2C-3D 的 31 star / 3 fork / 2 closed issue（其中一条问的是官方评估协议）
  只算 `attention`，不冒充需求；第 4 篇预印本零信号，仅作免费科普。
- 单测 **93 → 107**：新增「手填 status 不能绕过」「star 不算痛点」「信号缺 URL 不计入」
  「显式豁免必须在产物留痕」等 14 项。

- **第 4 篇拆解：TSDF Surface Verification in Stereo SLAM**（arXiv:2612.11133，2026-12-07 预印本，
  机器人 SLAM 方向）。`examples/tsdf-surface-verification/` 全链路跑通：check 23/23、
  audit 34/34 数字 100% 可溯源、四门禁全绿、17 项单测、站点 47/47。
- 这篇特意选了**与前三篇相反的代码事实**：论文**有官方代码**（arXiv ancillary zip）。
  正文与 README 都显式写明，避免重犯"无官方代码"式的虚假陈述；也如实标注预印本、非最终版。
- `repro_minimal.py` 复现五个纯几何机制：投影式 TSDF 融合与截断、zero-crossing 插值、
  **修正法线模板**（式 7，单侧跨度 v / 双侧 2v / 边弦兜底，论文据此把倾斜场角度误差
  从 15.79° 降到 0°）、可见性投票与保留规则（式 5/6）、first-hit 指标与保守投影边界
  （式 8 Cauchy–Schwarz）。断言锁的是数学不变量，不是论文实测数字。

### Fixed

- **Gumroad 的成本一直少算了支付通道费**。`take_home` 只减了 "10% + $0.50"，
  没减底下那条通道的 2.9% + $0.30 —— $29 的单子因此被报成到手 $25.09，实际 $23.97，
  每单虚高 $1.12、回本单量少算 1 单。现在 `rate/fixed`（平台抽成）与
  `processor_rate/processor_fixed`（支付通道）分开记，`fees_total` 与 `after_fees` 显式给出。
  Creem 的 3.9% 已含通道，对应位置填 0，避免反向的重复计费。
- **`capture` 会静默截断并报成功**。`--max-bytes` 默认 500 KB，超出时只读前缀、照旧算哈希、
  照旧返回 `status: ok` —— 一份 500 KB 的 PDF 残片能在 `gate_1` 里通过与自己比较而"自证清白"。
  这正是"每篇论文的指标数字都不在证据链里"的机械原因：全文根本进不来，而进来的是半份还没人发现。
  现在超限记 `TRUNCATED` 且不写快照（`--max-bytes 0` 表示不限）。
- **`distribute` 的物料里还留着"SVG 图解（亮/暗两版）"这句假话**。assets 里只有一版，
  README 改过了这里漏了。改成"矢量，可缩放"。

### Added

- **Gumroad 商品页物料（英文）**。`package --platform gumroad` 现在多输出一节可直接粘贴的
  商品页字段：name / blurb / description / tags / 退款与许可 / 感谢信，外加按顺序排列的
  上架步骤与「首发 7 天监测」表。英文文案里主动写明**正文是简体中文**——
  让买家付完钱才发现，那是退款加差评，不是惊喜。
  同时记下两个同名不同物的坑：`Payout Method` 是提现出口（大陆只有 PayPal），
  `PayPal Connect` 是买家结账选项（需 $100 + 一次成功提现），互不影响。
- **`dshpaper package`**：把若干篇打成一个可售合集（文章 + 复现代码 + 自绘 SVG +
  证据收据 + 审计报告 + 哈希清单）。它**首先是个拒绝器**：含论文 PDF/位图、
  指标可查率 <100%、缺 `repro_minimal.py`、缺 `effort` 声明、输出目录已存在，
  任一命中都直接拒绝打包，不是警告。
  证据以 `URL + SHA-256 + 许可证` 随包，买家自己下载核对——**可核验，但不侵权**。
  许可拆成两层：本包授予买家的（`license.grant`）与论文原始许可（仅供判断引用边界）。
  修掉一处信息错误：许可缺 `commercial_allowed` 时曾一律标成"非商用"，
  把 `CC-BY-4.0` 的论文也说成不能商用——安全方向的错也是错，它剥夺了买家本有的权利。
  实测：解压后 `python repro_minimal.py` + 单测全过，零第三方依赖。
- **成本可算**：`dshpaper audit --hourly-rate R` 报单篇成本与回本单量，manifest 新增 `effort` 块。
  `cost_usd` 长期是 0 不是漏填，而是它只记 token——两篇都是人机协作写的，于是它诚实地报了 0，
  然后被读成"这篇不要钱"。现在两种投入分开记：`measured`（机器数的行数/机器秒）与
  `declared`（自报人时**区间** + 依据 + `self_reported` 标记）。人时用区间不用点值，
  因为点值会假装精确，那正是 `score: 8.0` 两篇同值犯过的错。
- **时薪没有内置默认值**。写死一个数字就是重犯 rubric 里硬编码 `1080p / 30 FPS` 的错。
  优先级：`--hourly-rate` > `effort.hourly_rate`（manifest 声明）> 只报人时、不折钱。
  所以"每篇按 $10/h 记"是 manifest 里的一行声明，不是代码里的恒等式。
  `effort` 缺失报 `EFFORT_NOT_DECLARED` 阻断。
- **token 算力单独记**：`effort.compute` 记 `tokens_in/out` 与单价，成本表里与人力分列。
  实测 token 占 **3.4–4.2%**——"AI 写的所以应该很便宜"这个直觉在成本表上是错的。
  这个数是估算（`source: estimated`），但结论对它不敏感：放大五倍仍是零头。
- **价位敏感度**：一次算出 $9 / $19 / $49 三档各需多少单回本，回本基数一律取成本上限。
  实测：两篇合计 14–25 人时 + 14.8M token，按 $10/h 折 **$150–260**（token 占 3.9%），
  单篇 $19 各需 7 与 9 单，**合计 16 单**；同一批内容按 $50/h 则是 72 单——
  **结论对时薪敏感 4.5 倍**，所以它必须是显式假设而不是内置常数。
  合集 $29 只需 **10 单**：省下的不是内容成本，是获客成本。
- `make money RATE=50`。
- **表格行序核对**：`embedded`（数字与邻列黏连）不再只能"建议人工看"。
  原文的表格在文本流里是一个 run（`MeshAnything0.3270.1280.2640.110`），
  正文那一行若原样复现这个串联，列归属就由顺序背书，报 `NUMBERS_SEQUENCE_VERIFIED`。
  nexus 的 6 行表因此从"24 个待人工确认"变成"22 个已背书，剩 2 个在正文叙述里"。
- **`dshpaper flywheel append`**：把 arXiv 全文 PDF 作为一条新证据追加，快照命名、`sha256:` 前缀、
  `evidence_id`、索引顺序全部由代码排。此前两次入库都是手改 manifest，
  一次漏了 `sha256:` 前缀（`EVIDENCE_HASH_MISSING`），一次被 `sort_keys` 打乱索引
  （`evidence_4.bin` 对不上第 4 行）。
- **`tests/test_evidence_capture.py`**：7 项，含「超限必须报错且不落盘」「append 保持索引顺序」
  「重复 URL 拒绝追加」。

- **`dshpaper audit`：数字溯源审计**。四道门禁只证明「URL 取过、字节没变、许可证可解析」，
  从不读正文里的数字；`audit` 补这一半：抽取正文所有 ≥2 位小数字面量，逐个到证据快照里找，
  分 `exact` / `embedded`（表格同格黏连）/ `derived`（可由原文两数相减复现）/ `absent` 四档，
  只有 `absent` 和「派生但没写算式」阻断。
  首次运行结果：`sparse-to-complete` 37 个指标数字里只有 4 个（11%）可查，
  34 个 Table 1/2 数值所在 PDF 从未入库；登记全文后该篇 **42/42（100%）**。
  `nexus-mesh-diffusion` 当时 28/30 不可查；补入 52.36 MB 全文后同样达到 **30/30**。
- **`dshpaper/pdftext.py`：零依赖 PDF 文本提取**。`zlib` 解 FlateDecode 流 + 还原 TeX 字距拆分
  （`(Captur)8(es)` → `Captures`）。CID 子集字体解不出时返回 `FULLTEXT_UNREADABLE`，
  不把「解不出」静默算成「零命中」。
- **`examples/sparse-to-complete` 补第 5 份证据**（arXiv 全文 PDF，sha256 入库）；
  消融段落的五个差值改为写出算式（`20.360 − 18.522 = 1.838 dB`），从不可复核变为可逐条复核。
- **`tests/test_audit.py`**：14 项。其中三项是「审计必须能说不」——无全文时判 `NUMBERS_UNTRACEABLE`、
  派生量没写算式时判 `NUMBERS_DERIVED_UNANNOTATED`、占位符阻断。
- **第二篇论文 `examples/sparse-to-complete`**（Sparse-to-Complete, SIGGRAPH 2026,
  DOI `10.1145/3799902.3811099`）：完整走通 `new → check → agent → verify → flywheel →
  site` 全链路，用来验证「第 2 篇不用改代码」这个承诺是否真的成立。
  该篇为 arXiv 默认非独占分发许可（非 CC），因此 `--target free` 下得到
  `publishable=true, commercial_allowed=false`——流水线第一次真正区分了「能免费发」与「能卖」。
- **`meta_echo` / `code_status` 两种规则类型**：判据不再写死某篇论文的常数。
  `meta_echo` 要求论文在 frontmatter 声明事实（如 `hardware`、`metric_literals`）并在**正文**
  复述；`code_status` 按 `official_code` 决定该声明「有代码」还是「无官方代码」。
  frontmatter 匹配前剥离；占位符（`【待核实…】`）不计数。
- **`TRUSTED_EVIDENCE_DOMAINS` 可信证据源注册表**：按类别登记出版商 / 预印本 / 索引 /
  代码托管 / `*.github.io` 项目页，替掉 `verify` 里写死两个域名的白名单；
  后缀放行会留 `INFO_EVIDENCE_DOMAIN_SUFFIX` 记录。
- **`dshpaper verify --target free|commercial`**（默认 `free`）与 `--allowed-domains` 覆盖；
  报告新增 `publishable` / `commercial_allowed` / `commercial_blockers`。
- **`templates/rubric.json` + `dshpaper/rubric.py`**：验收规则从 if/else 抽成数据，
  `check` / `new` / `agent` 三个消费者共用。加一类论文只改 JSON。
- **`dshpaper new`**：一条命令生成话题脚手架（四段正文、零依赖 repro、失败测试、
  复现 README、四平台分发物料），并直接把 rubric 失败项打印成待办清单。
  脚手架**故意**过不了 check——能自动变绿的脚手架等于给空壳发合格证。
- **`dshpaper agent run`**：本地 Ollama 修复闭环。模型只写 `agent/drafts/` 草稿，
  不碰 `paper.md`；把草稿追加到副本后预测门禁通过数；代码类缺口不进模型上下文。
  实测 qwen3:14b 一轮 3.5–4.4s，第 1 篇 18/23 → 21/23，第 2 篇 16/24 → 19/24。
- **`dshpaper distribute`**：从 manifest 生成 Creem / Gumroad 上架物料，
  按批次摊平提现费算真实到手；NC 许可直接拒绝生成商业物料。
- **GitHub Pages 自动发布**：`.github/workflows/pages.yml` 先探测 Pages 是否已启用，
  启用后走 `configure-pages → build + verify → upload-pages-artifact → deploy-pages`。
  线上地址 <https://zhh88.github.io/dsh-paper/>。
- **`tests/test_rubric.py`**：锁住四个样例的规则数不被悄悄改动；
  `test_contract_gate.py` 新增域名注册表与外显白名单两项用例（总计 38 项）。

### Fixed

- **非商用许可的论文永远过不了门禁**：`verify` 曾把资产许可硬编码成
  `target_commercial=True`，导致 arXiv 默认许可、CC BY-NC 等一律 `blocked`——
  而免费科普正是这套流水线的主用途。
- **商业可行性聚合算错**：曾把「证据快照页无许可」也算进商业判定；证据快照永不转售
  （见 `NOTICE`），不再参与聚合。
- **`allowed_domains=None` 的语义漂移**：原本表示「不检查」，改注册表后变成「用注册表」。
  现在显式白名单是穷举的（后缀规则不叠加），`None` 才走注册表。
- **`new` 的待办会诱导编造**：第 1 篇的 `1080p` / `RTX 2080` 曾被当成 `rendering` 的
  通用判据，第 2 篇脚手架因此提示「去补 RTX 2080」。现在改为要求声明论文自身的值。
- 自绘 SVG 里误用 Markdown 的 `**`，在 SVG 中会原样显示星号。
- **`repro_minimal.py` 的对照基线是假的**：`with_interpolation(accepted, base, n)` 在
  `len(accepted) <= len(base)` 时提前返回，导致「只在输入间插值」这条基线从未真正插值。
  拆成 `interpolate_ring`（既有做法）与 `link_planned`（Eq.10）两个函数。

### Removed

- **`examples/gaussian-splatting`**。它是唯一没进证据链的样例：没有 manifest、
  没有任何快照，却声明了 `1080p / 30 FPS`，于是 `make audit` 长期是红的。
  一个永远红着的检查项会被读成背景噪音，等于把这个检查取消掉。
  它的位置由 `sparse-to-complete` 顶上（同为渲染类、24 条 rubric、数字 100% 可溯源）。

### Changed

- **站点验收项数不再写死**：随论文数增长（两篇时 41 项），文档里改为「随论文数增长」。
- **许可拆分为双许可**：`LICENSE` 只授权代码（MIT），新增 `LICENSE-CONTENT`
  （CC BY-NC-SA 4.0）与 `NOTICE`（逐目录清单 + 第三方边界）。
  此前整个仓库一份 MIT，任何人可合法转售长文与图解。
- **`data/flywheel.db` 移出版本库**：运行态数据不入库，改由 `init` + `verify --register`
  重建；`.gitignore` 增加 `dist/`、`agent/drafts/`、`private/`。
- **去掉 KaTeX CDN**：全站不再请求 jsDelivr，只剩本地 `_static/` 与 `assets/`，
  断网也能完整渲染（正文当前没有公式，需要时自托管 KaTeX）。
- 首页 `<title>` 不再出现「硬核技术实验室 · 硬核技术实验室」这类重复。
- Python 下限由 3.9 提到 **3.10**：`check.py` 用了 `list[str] | None` 且没带
  `__future__` 注解，3.9 导入即崩；CI 矩阵改为 3.10 / 3.11 / 3.13。

## [1.0.0] — 2026-12-06

首个产品化版本。把原先散落在 `content-pipeline` 里的脚本、规范与样例，
收拢成一个可安装、可复跑、可验收的产品：`dshpaper` 包 + 统一 CLI。

### Added

- **统一 CLI** `dshpaper`：`init` / `verify` / `check` / `radar` / `watch` /
  `flywheel {uid,capture,register,report}` / `site {build,verify,import,dark-svg}`。
  每个子命令也可用 `python -m dshpaper.<module>` 独立运行，参数定义只有一份。
- **`dshpaper.contract`**：Tool Contract v1，canonical JSON（`sort_keys` /
  `ensure_ascii=False` / 紧凑分隔符 / `allow_nan=False`）+ 双哈希 + 幂等键 + 运行时校验。
- **`dshpaper.gates`**：四道确定性门禁
  - `gate_1_fact_provenance`：证据快照哈希、`source_stage`、DOI 形状、域名白名单、产物哈希
  - `gate_2_spdx_license`：保守 SPDX 分类，NC 家族阻断商业打包但不阻断免费科普
  - `gate_3_zero_dep_ast`：AST 级 import 白名单，拦 `__import__` / `eval` / `exec` / `import *` / `os.system`
  - `gate_4_visual_determinism`：SVG 双跑哈希一致 + PPM 逐像素一致 + 灰度 std > 5.0
- **`dshpaper.flywheel`**：`paper_uid`（`year-venue-slug-sha256[:8]`）与六张表的幂等注册，
  `report` 输出整条链路状态。
- **`dshpaper.check`**：单话题结构验收，按 `discipline` 切换纪律分支
  （配准 / 渲染 / 生成三类各自的关键词硬检查）。
- **`dshpaper.site`**：零依赖静态站点生成（frontmatter、wikilink、backlinks、
  标签索引、双链图谱、RSS），含 34 项端到端验收。
- **文档**：`docs/` 新增 `quickstart` / `architecture` / `contract` / `gates` /
  `flywheel` / `README` 五篇产品文档，并整理原有规范文档。
- **工程化**：`pyproject.toml`（`dependencies = []`）、`Makefile`、`.gitignore`、
  `.gitattributes`（全部 `eol=lf`，保证跨平台哈希一致）、GitHub Actions CI（3.9–3.13）。

### Changed

- 目录重排：`tools/*.py` → `dshpaper/*.py`，`03-examples/` → `examples/`，
  `01-specs/` → `docs/`，`00-inbox/` → `inbox/`，`00-templates/` → `templates/`，
  `tools/watch_pages.json` → `config/watch_pages.json`。
- 默认输出路径改为仓库内相对路径（`inbox/`、`config/`），不再依赖 CWD。
- `check.py` 的 `ROOT` 由"包所在目录"改为"当前工作目录"，相对 `--topic` 解析更符合直觉。
- 站点生成器与验收脚本从 `site/tools/` 移入 `dshpaper/site/`，成为包的一部分。

### Fixed

- `gate.py` 早期版本在通过时把 `INFO_*` 追加进 `reasons`，导致 `passed = not reasons` 翻假。
  现在先算 `passed` 再追加 INFO。
- `"NC" in spdx` 的字符串子串判断会误杀 `NCSA`，改为按 token 精确比对。
- PPM 解析用 `pixel_offset = idx + 1` 定位像素，遇 `#` 注释或 CRLF 会整体错位；
  改为逐 token 解析，并补 P3 注释用例。
- `verify_paper.py` 未校验 `artifact_hash` 与磁盘是否一致，改为强制比对。

### Known limitations

- 物理拔网线测试、门禁失败自动回灌修复闭环、GitHub Pages / Actions 实际部署、
  收款链路（Gumroad / Creem / Google Play）均只有方案，没有实跑证据。
- Windows 下 DeepSeek Harness 的 fs-sandbox 为部分强制，不能承担物理气隙的安全承诺。
- `metrics` 仍靠手工/半自动回填，`import-metrics` 子命令尚未实现。

## [0.1.0] — 2026-12-05

内部原型阶段（原 `content-pipeline` 仓库工作区）。

### Added

- `paper_radar.py`：arXiv RSS / API / HF Daily Papers 情报雷达，去版本去重、状态文件。
- `watch_pages.py`：无 RSS 页面的 ETag + 正文哈希 + difflib 变更监测。
- `verify_pipeline.py`：单话题结构验收。
- 三个样例：`vio-fusion`（配准）、`gaussian-splatting`（渲染）、
  `nexus-mesh-diffusion`（生成，无官方代码）。
- 站点生成器与 34 项站点验收。
- 本地 4090 Agent 实测：qwen3:14b 跑通工具调用；qwen3:32b 因 2.18 tok/s 与显存压力判定不可用。
