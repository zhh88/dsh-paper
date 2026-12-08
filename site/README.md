# 知识库站点（零依赖静态生成器）

> 把 `examples/` 的顶刊拆解接入可发布的站点。纯 Python 标准库，不装 npm 包、不需要 Hugo。
> 内容层保持 Markdown + frontmatter 中立，将来迁移 Quartz 4 / AstroPaper 时**正文不用重写**。

## 1. 为什么先做这一版

原架构卡在「Quartz 4 还是 AstroPaper」的选型上，导致内容无处上线。这一版绕开卡点：

- **不押注主题**：只产出干净的 Markdown（`content/`）和静态 HTML（`public/`）
- **零依赖**：生成器在 `dshpaper/site/build.py`，只用标准库
- **可迁移**：frontmatter 字段与双链语法同时被 Quartz 4 / AstroPaper 识别，换渲染器即可
- **可验收**：`dshpaper site verify` 检查链接、素材、渲染结构、RSS、`paper_uid` 透传，35 项全绿才算完

## 2. 目录结构

```
site/                            ← 只有内容与素材，代码在 dshpaper/site/
├── README.md                    本说明书
├── content/                     内容层（Markdown 主权所在）
│   ├── index.md                 首页
│   ├── manifesto.md             探索清单（替代 About）
│   ├── apps.md                  独立实验室
│   └── papers/
│       └── nexus-native-mesh-diffusion.md   首篇接入的顶刊拆解
├── assets/                      自绘 SVG，亮版 + .dark.svg 暗版
└── public/                      生成产物（已 gitignore，用 make site 重建）
    ├── index.html
    ├── papers/<slug>/index.html
    ├── tags/index.html
    ├── graph/index.html
    ├── feed.xml
    └── _static/{style.css,site.js}
```

生成与验收代码在包里：

| 模块 | 作用 |
|---|---|
| `dshpaper/site/build.py` | 零依赖静态生成器（核心） |
| `dshpaper/site/import_paper.py` | 从 `examples/` 导入文章 |
| `dshpaper/site/make_dark_svg.py` | 浅色 SVG → 暗色 SVG |
| `dshpaper/site/verify_site.py` | 端到端验收（35 项） |

## 3. 本地跑通

```bash
cd E:/zh/apps/dsh/dsh-paper

# 构建（纯标准库，无需 pip install）
dshpaper site build --site-root site \
  --base-url "https://<你的账号>.github.io/<仓库名>" \
  --title "硬核技术实验室"

# 端到端验收
dshpaper site verify --site-root site
```

打开 `site/public/index.html` 即可预览；右上角 ◐ 切换亮暗主题。

## 4. 接入下一篇论文

```bash
# 1) 导入正文（自动转图片语法、追加 tags/description、补双链）
dshpaper site import \
  --src "examples/<topic>/paper.md" \
  --assets "examples/<topic>/assets" \
  --site-root site --slug "<slug>" \
  --description "一句话摘要" \
  --tags "会议,方向,方法" \
  --repo "examples/<topic>"

# 2) 生成暗版素材
dshpaper site dark-svg \
  --src "examples/<topic>/assets" --out site/assets

# 3) 构建 + 验收
dshpaper site build --site-root site
dshpaper site verify --site-root site
```

### 让文章可转化（可选）

paper 页支持四个 frontmatter 字段，只在 `cta_url` 是绝对 http(s) 链接时渲染商品卡片：

```yaml
cta_url: "https://nobodylabs.gumroad.com/l/siggraph-repro-kit"
cta_title: "SIGGRAPH 2026 复现工具包 · 第 1 辑"
cta_copy: "深度拆解、零依赖复现代码，以及正文里每个数字的出处。"
cta_label: "看看商品页 →"
```

卡片固定带一行免责说明："先用免费正文判断有没有用，付费买的是整理、复现与证据链，不是论文本身"。
**免费/未验证的论文不要填 `cta_url`**——TSDF 页就是这么保持无购买入口的。
每页还会输出 `canonical` + Open Graph + Twitter card，避免搜索把 `/` 和 `/index.html`
当成两篇；阅读统计未接之前，`demand --funnel` 的触达数字只能留空。

## 5. 发布

`public/` 是纯静态目录，但它**不入库**（构建 1 秒内完成，没必要提交产物）。两条零成本路径：

- **GitHub Actions → Pages**：仓库 Settings → Pages → Source 选 `GitHub Actions`，
  在 workflow 里 `dshpaper site build` 后 `actions/upload-pages-artifact` 上传 `site/public`
- **Cloudflare Pages**：构建命令 `python -m dshpaper site build --site-root site`，输出目录填 `site/public`

> 注意 `--base-url` 只影响 RSS 里的绝对链接；站内链接全用相对路径，所以子路径部署也能打开。上线前把示例域名换成真实地址。

## 6. 迁移到 Quartz 4 / AstroPaper

内容层不用改。迁移时只做三件事：

| 目标 | 内容放置 | 需要补的适配 |
|---|---|---|
| **Quartz 4**（双链图谱、Obsidian 兼容） | `content/` 整个目录复制到 Quartz 的 `content/` | frontmatter 的 `title`/`tags`/`date` 已兼容；自绘 SVG 放 `static/assets/`；双链 `[[...]]` 原生支持 |
| **AstroPaper**（转化落地页、SEO） | `content/` 的文章移到 `src/content/blog/` | `[[双链]]` 需改用 Astro 的 link 组件或普通链接；图谱页需另做 |

选择建议：**有知识库沉淀诉求 → Quartz 4；以转化落地页为主 → AstroPaper**。当前零依赖版本两者都不是，只是「先让内容有地方落地」的中立底座。

## 7. 已落地的资产

- 首篇接入：`papers/nexus-native-mesh-diffusion/`（SIGGRAPH 2026 / TOG，无官方代码，已诚实标注边界）
- 3 张自绘 SVG × 亮暗双版 = 6 个素材，全部 XML 合法
- 双链：首页 / manifesto / apps ↔ 论文页，backlinks 自动生成
- 标签页、图谱页、RSS（RFC 822 pubDate）

## 8. 诚实边界

- 订阅框与内测通道是**占位说明**，没有假邮箱、假下载链接——账号与身份分层尚未完成，见 `docs/environment.md`
- **不引任何外部 CDN**：全站只请求本站的 `_static/` 与 `assets/`，断网也能完整打开；数学公式需要渲染时，把 KaTeX 自托管到 `site/assets/katex/` 再在 `page_html` 里引一次本地路径
- 公式与数字的核实来自论文原文与 ACM DL，记录在 Nexus 长文与 `verified-sample-2026-09-18.md`
- 站点是静态生成，不涉及评论与统计；Giscus / Cloudflare Web Analytics 待站点路线确定后再接

## 9. 验收记录（2026-12-05）

- 站点验收 **35/35 通过**（页面、链接、素材、渲染、RSS、`paper_uid` 透传、构建报告、无外部 CDN）
- 内容管线回归：Nexus 26 项、3DGS 24 项、VIO 23 项全绿
- 雷达测试 12 项通过
- 构建报告 `public/_build.json` 断链列表为空
