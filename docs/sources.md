# 论文数据源与首发情报规范

> 面向顶刊拆解的「输入端」。管线已有产出能力，本规范补齐选题情报。
> 所有额度、接口与发布日期于 **2026-12** 核实；超过 3 个月必须重查。

## 0. 核心判断：不存在「一个源打天下」

一篇顶刊论文有四个不同的「首发时刻」，各有各的一手源和风险。**抢选题用①，写成稿用③**——这是本规范最重要的纪律。

| 阶段 | 事件 | 时间特征 | 一手源 | 风险 |
|---|---|---|---|---|
| ① 预印本公开 | 作者上传 arXiv | 最早，常比会议早数周至数月 | arXiv RSS / 检索 API | 标题、作者、实验会变；不是最终版 |
| ② 录用公开 | 决定发布 | 会议决定日，常早于全文 | OpenReview `venueid`、会议官网/博客 | 有结果未必有全文 |
| ③ 官方定稿 | proceedings 上线 | 有固定发布日 | CVF OA / roboticsproceedings / ACM DL | 最权威，引用真值以此为准 |
| ④ 社区放大 | 讨论与复现涌现 | 发布后数天至数周 | HF Daily Papers / GitHub / X | 热度不等于质量，偏 AI 话题 |

**硬门禁**：在①阶段写的任何数字、作者、标题，到③阶段必须复核一次；预印本阶段发布的文章要显式标注「预印本，非最终版」。

## 1. 一手源清单（按你的领域）

| 源 | 覆盖 | 获取方式 | 成本 | 节奏与坑 |
|---|---|---|---|---|
| **arXiv 分类 RSS** | `cs.GR` 图形学、`cs.RO` 机器人、`cs.CV` 视觉、`cs.AI`、`cs.LG`、`cs.MA` | `https://rss.arxiv.org/rss/<分类>`，多类用 `+` 连接 | 免费无 key | 每日美东 0 点更新；**周六/周日与假日按官方 `skipDays` 返回空 feed，属正常**；只有当日一批，不回溯；单源上限 2000 条。旧域名已迁到 `rss.arxiv.org` |
| **arXiv 检索 API** | 全部预印本，可按 `submittedDate` 回溯 | `https://export.arxiv.org/api/query` | 免费无 key | **每 3 秒最多 1 次请求、单连接**（跨你所有机器合计）；单查询上限 3 万条、单次最多 2000；返回 Atom XML 不是 JSON；结果按日缓存；元数据 CC0，但 PDF/源码不可擅自再分发 |
| **CVF Open Access** | CVPR / ICCV / WACV 全文 | `openaccess.thecvf.com` 静态列表 | 免费 | CVPR 2026 主会 2026-05-23、Findings 05-27、Workshops 05-26 发布；WACV 2026 02-24；ICCV 2025 10-14。无 RSS，需自己盯页面 |
| **Robotics Science Systems** | RSS 2026 全文与 DOI | `roboticsproceedings.org/rss22/` | 免费 | 论文页含 DOI `10.15607/RSS.2026.XXII.xxx`；无 API。2026 具体日程以大会官网为准 |
| **Ke-Sen Huang 图形学资源页** | SIGGRAPH / SIGGRAPH Asia / TOG / Eurographics 等 | `kesen.realtimerendering.com`，重点盯 `sig2026-changelog.html`、`siga2026-Changelog.htm` | 免费 | **图形学最强的一手雷达**：作者主动登记，条目按日期倒序，逐篇带 ACM DOI / Paper Abstract / Author Preprint / Paper Video / Demo Program or Source Code / Paper Data 链接。**页面无 RSS/Atom**，需网页变更监测；SIGGRAPH Asia 2026 于 12-01~04 吉隆坡举行，changelog 于 09-17 建页 |
| **ACM SIGGRAPH** | 技术论文、TOG 专刊、奖项 | `s2026.siggraph.org`、`asia.siggraph.org/2026/`、`blog.siggraph.org` | 免费 | SIGGRAPH 2026：03-30 决定、04-29 修订、05-06 终稿、**07-03 正式出版**、07-19~23 洛杉矶。SIGGRAPH Asia 2026：05-12 截稿、12-01~04 吉隆坡。ACM 自 2026-01-01 全面 OA，**内容免费读下载，但 Bulk Downloads / AI 检索 / Guide 等属 Premium 功能**；论文配图/视频版权与 ORCID 要求另算 |
| **OpenReview API v2** | ICLR / NeurIPS / ICML 等公开评审 | `api2.openreview.net` + `openreview-py` | 免费 | venue id 形如 `ICLR.cc/2026/Conference`；录用判定看投稿的 `content.venueid` 是否被改写为正式 venue，不要猜邀请名。**不覆盖 SIGGRAPH / RSS / ICRA** |
| **IEEE Xplore / T-RO / RA-L** | ICRA / IROS、T-RO、RA-L 的 Early Access | 免费注册账号 → 搜索 → **Save This Search** → My Settings → Saved Searches → **RSS** 链接；另有期刊新卷期 / 作者 / 被引邮件 Alerts | 账号免费；全文多需机构订阅 | 不是「期刊页右上角点 RSS 图标」这么直接，**必须先登录并保存搜索**；无机构 IP 时 Early Access 标记与摘要可能缺失，只能靠 Crossref 标题+日期降级；拆解时以作者 arXiv/项目页为准并注明版本 |

## 2. 筛选与放大源（二手，不能当真值）

| 源 | 用途 | 免费边界 | 不能做什么 |
|---|---|---|---|
| **HF Daily Papers** | 社区热度、代码链接、upvote | 公开 JSON：`/api/daily_papers?date=YYYY-MM-DD`，无 key | 偏 AI/LLM，纯图形学、RTK、机械制造覆盖弱；本机 2026-12-05 实测该接口经代理返回 502，工具自动降级 |
| **OpenAlex** | 主题补漏、引文链、邮件提醒 | 免费个人 key **$1/日**额度（keyless $0.10/日）；10 req/s（keyless）/ 30 req/s（free key）；**saved search 与 alert 本身不花额度** | 组织 key 不能拥有 saved search；alert 首封只覆盖创建后新增的作品；摘要是倒排索引不是纯文本 |
| **Google Scholar 提醒** | 作者新作、论文被引 | 主题/作者/引用三类提醒免费，免登录邮箱也能建 | **只有邮件，无 RSS、不可导出、不可共享**；入库延迟数天到数周，不能用来抢首发 |
| **Semantic Scholar API** | 引文图遍历、相似论文 | 免费；匿名共享池 1000 req/s，免费 key 1 req/s | 免费 key 速率反而更低但可预测；摘要因授权原因可能缺失 |
| **Semantic Scholar 网页提醒** | 作者新作、论文被引、主题新论文 | 免费但**需登录**：作者页 `Create Alert` 选「新引用 / 新论文」，论文页与 Topic 页也有 `Create Alert`；Research Feed 需先标 5 篇相关 + 3 篇不相关才发邮件 | 依赖平台收录与实体消歧；属于索引后提醒，不是发布瞬间；不能替代 arXiv / Ke-Sen 抢首发 |
| **ResearchRabbit / Connected Papers** | 关系图谱、找前作 | RR 免费 50 seed；CP 免费 5 图/月 | RR 的 Project Alerts 属付费 RR+；都不是提醒主力 |
| **GitHub / X** | 代码落地、作者一手动态 | `github.com/<owner>/<repo>/releases.atom`、`/commits/main.atom` 可用 | GitHub Atom 未在官方文档中承诺，季度核查一次；X 匿名访问常被拦截 |

## 3. 第一手订阅落地配置（全 $0）

**A. 本地每日雷达（主力）** —— `dshpaper radar`，零依赖：

```bash
# 工作日：RSS 足够
dshpaper radar --categories cs.GR,cs.RO,cs.CV \
  --keywords "gaussian,splatting,SLAM,embodied,physics,NeRF,RTK"

# 周末/假日：RSS 停更，必须用 API 回溯
dshpaper radar --categories cs.GR,cs.RO,cs.CV \
  --keywords "gaussian,splatting,SLAM,embodied,physics,NeRF,RTK" \
  --api-days 5 --hf --min-upvotes 5
```

- 输出写入 `inbox/<日期>.md`，`.seen.json` 记住已见 ID，重复运行不会重复推送。
- HF 接口失败只记录降级原因，不影响 arXiv 结果；退出码仍是 0。
- 建议挂到系统定时任务（每天早 8 点）；脚本内已强制 3.2 秒请求间隔，不要并行跑多个实例。

**B. RSS 阅读器（兜底阅读）** —— 免费开源优先：桌面 `Fluent Reader`（BSD-3-Clause，Win/Mac/Linux，移动端另做）、Apple 端 `NetNewsWire`（开源免费，仅 macOS/iOS）、自托管 `FreshRSS` / `Miniflux`；`Inoreader` 免费 150 源、`Feeder` 免费 200 源但**不是开源**（付费 $7.99/月起）。
- `rss.arxiv.org/rss/cs.GR`、`rss.arxiv.org/rss/cs.RO`、`rss.arxiv.org/rss/cs.CV`
- `blog.siggraph.org` 的 WordPress feed、`github.com/<owner>/<repo>/releases.atom`
- IEEE：登录 → 保存搜索 → Saved Searches → RSS（见第 1 节）
- 看到空 feed 先查是不是周末，不要误判为订阅失效。

**C. 邮件兜底（低频、窄）** —— 只建 2–3 个窄提醒：
- OpenAlex saved search + weekly alert：一个精确主题（如 `title_and_abstract.search:"gaussian splatting" AND "SLAM"`）
- Google Scholar：关注 3–5 位关键作者 + 1 篇核心论文的被引提醒
- Semantic Scholar 网页提醒（需登录）：作者页 `Create Alert`，比 Scholar 索引更偏 CS
- 会议官网 newsletter / 日程页：SIGGRAPH、RSS、CVPR

**D. 网页变更监测（Ke-Sen changelog 专属，图形学必配）** —— `dshpaper watch`：对无 RSS 的静态页面做 ETag / Last-Modified / 内容哈希对比，变更才输出。目标页：
- `https://kesen.realtimerendering.com/sig2026-changelog.html`
- `https://kesen.realtimerendering.com/siga2026-Changelog.htm`
- 项目主页 / IEEE 期刊 Early Access 页也可纳入
这是对①→②之间「作者刚挂出 PDF/视频/代码」窗口最直接的监测手段。

**E. GitHub Actions（无人值守，可选）** —— 模板见 `.github/workflows/paper-radar.yml`：
- 免费额度：公开仓库完全免费、私有仓库 2000 分钟/月；Linux 1× 倍率；Artifact 500MB；单 job 最长 6 小时。
- **cron 用 UTC**：`0 22 * * *` = 北京时间早 6 点；免费仓库 60 天无活动会被自动停用。
- `GITHUB_TOKEN` 默认只读，要回写 `inbox/` 必须在 workflow 里显式声明 `contents: write`。
- 用 `workflow_dispatch` 手动触发先验证，再等定时。
- 现有开源轮子（如 `Vincentqyw/cv-arxiv-daily`，Apache-2.0）可做参考，但它**默认偏 CV、默认每两天跑一次**，且**不含大模型中文摘要**——「低成本 API 生成摘要」需自己加一步，密钥放 Actions Secrets，注意与匿名代号隔离。

**F. 事件型提醒（不靠轮询）** —— 会议决定日与出版日写进日历：SIGGRAPH 03-30 决定 / 07-03 出版，SIGGRAPH Asia 05-12 截稿 / 12-01 开幕，CVPR 05-23 前后 proceedings 上线，RSS 4 月底决定 / 5 月终稿。日期每年变，年初重查一次。

> 提醒的失败模式只有一个：太多、太宽，一个月后就不看了。**2–3 个窄提醒 + 固定周一集中处理**，胜过 10 个宽提醒。

## 4. 关键词配方与噪声控制

- 宽配方 `gaussian,splatting,SLAM,embodied,physics,NeRF,RTK`：召回高，但 `gaussian` 会带进生物医学显微等无关领域。
- 收窄方式：把词组整体作为一个关键词，如 `"gaussian splatting","visual slam","physics engine"`（注意 shell 引号），或加 `--match all` 要求全部命中。
- arXiv 原生语法：`cat:cs.RO AND abs:"visual slam" AND submittedDate:[202611300000 TO 202612050000]`。
- 去重必须**去版本号**：`2612.01001v1` 与 `2612.01001v2` 是同一篇；RSS 的 `replace` / `cross` 公告要单独判断，别把修订版当新论文。

## 5. 从情报到选题的门禁（接回内容管线）

1. **三问**：有官方 OA 全文吗？有可核实的代码吗？能提炼出 50–100 行零依赖最小复现吗？三者缺一就先放候选池。
2. **标注阶段**：长文 frontmatter 增加 `source_stage: preprint | accepted | proceedings`，与 `discipline` 并列。
3. **复核时限**：预印本阶段成稿的，官方 proceedings 上线后 48 小时内复核标题、作者、DOI、实验数字并更新文章。
4. **许可证分查**：OA 不等于可商用；论文配图版权、代码 LICENSE、数据集条款分别核对，付费包只放自己产出的资产。
5. **匿名边界**：Google / GitHub / HF 账号用代号别名，不与实名收款主体交叉；commit 邮箱用别名。

## 6. 对「全自动第一手雷达」方案的核实修正

| 方案说法 | 核实结论（2026-12） |
|---|---|
| ACM OA 后「全部正式版 PDF 与补充材料免费下载」 | 方向对，表述过头。官方原文是**所有 ACM 出版物及相关 artifacts 开放获取**；但 DL 仍分 Premium / Basic，批量下载、AI 检索、Guide 属 Premium，补充材料是否齐全看单篇页面 |
| Ke-Sen Huang 是图形学第一手雷达 | **属实且强吸收**：changelog 按日期倒序，逐篇带 DOI / preprint / video / code / data 链接。但**没有 RSS**，必须靠网页监测 |
| IEEE 期刊页右上角点 RSS 即可 | 不准确：需登录 → 保存搜索 → Saved Searches → RSS 链接；无机构 IP 时 Early Access 标记与摘要可能缺失 |
| Semantic Scholar 可 Follow / Alert | 属实，官方 FAQ 有作者/论文/Topic 提醒（需登录）；Research Feed 要先标 5 篇相关 + 3 篇不相关。属于索引后提醒，不是发布瞬间 |
| GitHub Actions 免费无限、每天自动发中文摘要 | 免费额度属实（公开仓库不限、私有 2000 分钟/月），但 cron 用 UTC、60 天不活动停用、`GITHUB_TOKEN` 默认只读。开源项目 `cv-arxiv-daily` 偏 CV、默认两天一次、**不含大模型中文摘要**，这一环要自己加 |
| NetNewsWire / Feeder 都免费开源 | 一半对。NetNewsWire 开源免费但仅 Apple 平台；Feeder 有免费档（200 源）但**闭源且付费 $7.99/月起**；Fluent Reader 才是跨平台开源免费 |
| 加 `github.com` 关键词过滤就能筛出带代码论文 | 思路对但召回低：arXiv 摘要并非普遍写 GitHub 链接。图形学优先用 Ke-Sen 的 `Demo Program or Source Code` 标签，比文本过滤可靠 |

## 7. 本机实测记录（2026-12-05，周六）

- arXiv 三分类 RSS 均返回 892 字节空 feed，channel 明确含 `<skipDays>Saturday</skipDays>`——**不是抓取失败**。
- 切换 `--api-days 5` 后，三分类共抓取 **230 条**，关键词命中 48 条，去版本后 41 篇候选，HF 源 502 自动降级；9 项离线测试全通过。
- 简报落盘：`inbox/2026-12-05.md`。
