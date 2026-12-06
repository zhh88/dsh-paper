# Fluent Reader 论文源接入指南

> 本机安装位置：`E:/zh/software/Fluent Reader/`（Fluent Reader.exe，2026-10-30 版本文件）。
> 导入包：`config/paper-feeds.opml`（7 个订阅源，实测可达，XML 校验通过）。
> 核实日期：2026-12-05（周六）。

## 1. 三步导入

1. 启动 `E:/zh/software/Fluent Reader/Fluent Reader.exe`
2. 菜单栏 **File → Import OPML**（或设置里的「导入 OPML」），选择
   `E:/zh/apps/dsh/dsh-paper/config/paper-feeds.opml`
3. 导入后按分组确认源齐全：图形学 1 / 具身智能 3 / SLAM 2 / 会议官方 1

分组已在 OPML 里写好，导入后会自动形成文件夹结构。

## 2. 导入的 7 个源与实测状态

| 分组 | 源 | 地址 | 2026-12-05 实测 |
|---|---|---|---|
| 图形学 | arXiv cs.GR | `https://rss.arxiv.org/rss/cs.GR` | 可达，今日 0 条（周六停更） |
| 具身智能 | arXiv cs.RO | `https://rss.arxiv.org/rss/cs.RO` | 可达，今日 0 条 |
| 具身智能 | arXiv cs.AI | `https://rss.arxiv.org/rss/cs.AI` | 可达，今日 0 条 |
| 具身智能 | arXiv cs.MA | `https://rss.arxiv.org/rss/cs.MA` | 可达，今日 0 条 |
| SLAM | arXiv cs.CV | `https://rss.arxiv.org/rss/cs.CV` | 可达，今日 0 条 |
| SLAM | arXiv eess.SY | `https://rss.arxiv.org/rss/eess.SY` | 可达，今日 0 条 |
| 会议官方 | ACM SIGGRAPH Blog | `https://blog.siggraph.org/feed/` | 可达，**10 条**（唯一今天有内容的源） |

> **今天 0 条不是故障**。arXiv RSS 官方 feed 的 `<skipDays>` 明确写着 Saturday/Sunday。周一到北京时间早上会恢复每日一批。不要看到空列表就删源。

## 3. 设置自动刷新与通知

Fluent Reader 支持后台抓取 + 系统推送通知。

1. 右上角**设置（齿轮）→ 更新 / Refresh**：把自动刷新间隔设为 **15–30 分钟**；勾选后台自动获取
2. 设置 → **通知 / Notifications**：开启系统通知；Windows 若首次弹窗被拦截，到「系统设置 → 通知 → Fluent Reader」放行
3. 建议只对「会议官方」组开强通知，arXiv 组保持静默——否则每天上百条会淹没你

## 4. 关键词过滤（重要：Fluent Reader 的机制是「隐藏」，不是「高亮」）

网上常说「关键词高亮」是不准确的。Fluent Reader 的过滤规则是**正则规则 + 自动动作**：命中后自动隐藏、标记已读或加星标。

在设置 → 过滤规则中为不同分组配置：

**arXiv cs.GR 组**（正则，命中则加星标 / 不清空）：
```
gaussian|splatting|mesh|diffusion|SIGGRAPH|physics|simulation
```

**arXiv cs.RO / cs.AI 组**：
```
embodied|manipulation|sim-to-real|world model|vision-language-action|VLA
```

**arXiv cs.CV / eess.SY 组**：
```
SLAM|LiDAR|inertial|GNSS|RTK|sensor fusion|splatting
```

**通用降噪规则**（命中则隐藏，避免生物医学等无关领域）：
```
(?i)(protein|cell|clinical|patients|tumor|drug)
```

> 正则写法注意：Fluent Reader 规则作用于标题与正文；宽词如 `gaussian` 会带噪声，建议和领域词组合使用，或用本地雷达的 `--match all` 做精确筛选。

## 5. Fluent Reader 覆盖不了的部分（必须知道）

| 缺口 | 原因 | 补法 |
|---|---|---|
| **Ke-Sen Huang changelog** | 该页面是 HTML，**没有 RSS** | 用 `dshpaper watch`（已实测，ETag + 正文哈希 + difflib 监测变更），简报落 `inbox/pages-*.md` |
| **IEEE Xplore Early Access** | 必须先登录 → 保存搜索 → Saved Searches 里才有 RSS；无机构 IP 时标记与摘要可能缺失 | 登录后把 RSS 手动加进 Fluent Reader；或继续用 arXiv 作者版 |
| **HF Daily Papers** | 本机代理返回 502（非源失效） | 本地雷达 `--hf` 会自动降级记录，不阻塞 arXiv |
| **GitHub releases** | 本机代理读取超时 19s | 网络正常环境下手动加 `https://github.com/<owner>/<repo>/releases.atom` |
| **周末 arXiv 空 feed** | 官方 `skipDays` 规则 | 切本地雷达 `--api-days 5` 回溯，已在 `dshpaper radar` 实现 |

## 6. 接入后的完整链路

```
Fluent Reader（日常泛读 + 桌面通知）
    ↓ 看到值得拆的论文
dshpaper radar（精确关键词 + 周末回溯 + 去版本去重）
    ↓ 简报落 inbox/
examples/<topic>/（四段长文 + 零依赖复现）
    ↓ import_paper.py
site/content/papers/ → dshpaper site build → site/public/（知识库站点）
```

Fluent Reader 负责「**别漏掉**」，本地雷达负责「**别看错**」，站点负责「**沉淀下来**」。三者不互相替代。

## 7. 验证清单

- [ ] OPML 导入后 7 个源全部出现，分 4 组
- [ ] SIGGRAPH Blog 组能看到 10 条（今天就有）
- [ ] arXiv 组今天显示 0 条，且你能判断这是周六停更而不是订阅失效
- [ ] 自动刷新设为 15–30 分钟，后台抓取开启
- [ ] Windows 通知已放行 Fluent Reader
- [ ] 三组关键词过滤规则已配置
- [ ] Ke-Sen changelog 已用 `watch_pages.py` 纳入监测（因为它没有 RSS）
