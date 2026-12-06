# Changelog

所有重要变更记录在此。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### Added

- **GitHub Pages 自动发布**：`.github/workflows/pages.yml` 先探测 Pages 是否已启用，
  启用后走 `configure-pages → build + verify → upload-pages-artifact → deploy-pages`；
  站点每次改动 `site/` 或 `dshpaper/site/` 自动重建发布。线上地址 <https://zhh88.github.io/dsh-paper/>。
- 站点验收增至 **35 项**，新增"论文页 / 首页无外部 CDN 依赖"。

### Changed

- **去掉 KaTeX CDN**：全站不再请求 jsDelivr，只剩本地 `_static/` 与 `assets/`，
  断网也能完整渲染（正文当前没有公式，需要时自托管 KaTeX）。
- 首页 `<title>` 不再出现"硬核技术实验室 · 硬核技术实验室"这类重复。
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
