# 无人值守情报站 · 环境就绪实测报告

> 实测时间：2026-12-05（周六）20:20 GMT+8 · 工作区 `E:/zh/apps/dsh/dsh-paper`
> 判定口径：**本地能跑 ≠ 云端已跑 ≠ 端到端闭环已验证**。三者分别记录，不互相替代。

## 总结论

| 步骤 | 状态 | 证据 |
|---|---|---|
| ① 本机 Python + arXiv API 直连 | ✅ 通过 | 4.01s 抓到 3 篇真实论文，退出码 0 |
| ② GitHub Actions 云端无人值守 | ⚠️ 文件就绪，**云端未验证** | workflow 已写，但本机无 git 仓库、无 gh CLI、未推送 |
| ③ 本机 RSS 阅读器弹窗 | ❌ 未就绪 | Fluent Reader 未安装；feed 本机代理 3 次中 2 次 502 |
| ④ 情报→创作闭环（git pull） | ❌ 未就绪 | 当前目录不是 git 仓库，无 remote，无法 pull |

**所以「100% 具备生产条件」这个说法不成立**。目前是 1 步通过、1 步半就绪、2 步缺失。下面逐条给证据和补齐路径。

---

## 第一步：本机 Python 与网络直连 ✅

**命令**：`python tools/test_radar.py`（纯标准库，无需 pip install）

**实测输出**（2026-12-05）：

```
OK 本机 Python 环境与 arXiv 数据源直连成功（4.01s，3 篇）
- LoopDrive: Compact End-to-End Autonomous Driving with Selectively Looped Transformers
  http://arxiv.org/abs/2612.06316v1
- Introspective Features for Failure Prediction in Vision-Language-Action Models
  http://arxiv.org/abs/2612.06308v1
- DexNDF: Object-Aware Geometric Dexterous Hand Priors
  http://arxiv.org/abs/2612.06306v1
```

**环境**：Python 3.13.14（模拟示例要求的 3.11，语法兼容）；Git 2.55.0.windows.3。
**注意**：示例用 `http://`，实测可用；脚本改用 `https://`（官方推荐，云端更稳）。arXiv 返回的 `atom:id` 仍是 http 链接，属正常。

**雷达本体耗时**：`dshpaper radar --categories cs.GR ...` 实测 **2.11s**（退出码 0）。加上 Actions 冷启动与 checkout，单次远低于示例假设的 15 秒。

---

## 第二步：GitHub Actions 云端定时 ⚠️ 文件就绪，云端未验证

**已有**：`.github/workflows/paper-radar.yml`，含 UTC cron `0 22 * * *`（= 北京早 6 点）、`workflow_dispatch`、`contents: write`、雷达 + 网页监测 + 条件提交回写。

**本机缺失**：
- `git remote -v` → `fatal: not a git repository`。当前 `dsh-paper` 目录未初始化 Git。
- `gh --version` → `command not found`。无 GitHub CLI，无法用命令行建仓与触发。

**因此**：无法在本机证明「云端绿色对勾 + latest_papers.txt 自动生成」。任何声称已验证的说法都是假的。

**必须先核实的事实修正**（2026-12）：

| 示例说法 | 官方核实结果 |
|---|---|
| 私有仓库每月 2000 分钟免费 | GitHub Free 现在是 **$12 USD/月额度**，Linux 标准 runner $0.006/分钟（约合 2000 分钟，但口径是金额不是分钟） |
| 公开仓库无限免费 | ✅ 标准 GitHub-hosted runner 在公开仓库免费 |
| 每天北京时间 08:00 准时 | cron 默认 UTC 可设时区，但**官方明确不保证准点**：高负载（尤其整点）会延迟，极高负载会丢弃排队任务 |
| 60 天无活动仍运行 | ❌ 公开仓库 60 天无活动，定时 workflow 会被自动禁用 |

**补齐路径**（需要你操作，涉及账号授权）：
1. `git init` → 建私有仓库 → `git remote add origin <url>` → 首次 push（push 本身会验证 token/SSH 权限）。
2. 在 Actions 页手动触发一次 `workflow_dispatch`，看日志是否绿色、简报是否回写。
3. 确认默认分支就是 workflow 所在分支（schedule 只在默认分支触发）。
4. 私有仓库额度有限，建议加 `timeout-minutes: 20`（已有）并保留 `git diff --cached --quiet` 避免空提交。

---

## 第三步：本机 RSS 阅读器弹窗 ❌

**本机缺失**：`tasklist | grep -i fluent` → 无 Fluent Reader 进程；未安装该软件。

**feed 连通性实测**（`https://rss.arxiv.org/rss/cs.GR`）：

```
attempt1 FAIL Tunnel connection failed: 502 Bad Gateway (10.03s)
attempt2 FAIL Tunnel connection failed: 502 Bad Gateway (10.01s)
attempt3 OK bytes=892 items=0 elapsed=2.89s
```

**结论**：feed 本身可达，但本机代理不稳定（3 次中 2 次 502）；成功那次是 892 字节空 feed——今天是周六，arXiv 官方 `skipDays` 停更，属正常。GUI 弹窗必须在软件里实测，未安装就无法证明。

**建议**：RSS 阅读器是「锦上添花的推送层」，不是生产必需品。真正的兜底是第二步的云端定时 + 本地 `git pull`。若要装，Fluent Reader 免费开源跨平台，但需你确认后再安装（避免擅自改系统环境）。

---

## 第四步：情报 → 创作闭环 ❌

**实测**：`git remote -v` 直接报「not a git repository」。当前文件只在本地磁盘，**没有远端仓库可供 pull**，因此「git pull 后当天简报自动出现」这条链路不成立。

**其他缺口**：
- 第 4 步描述里「Ctrl+点击下载 PDF 拖进 MinerU / NotebookLM」是**人工操作**，不是自动化闭环。规范里已记录：MinerU 精准模式才能保公式，NotebookLM 2026-07 已更名 Gemini Notebook。
- Gumroad 工程包制作涉及许可证门禁（3DGS 类非商业许可代码不可打包售卖），见 `pre-publish.md`。

---

## 最终判定

**本地机器具备的能力**：Python 环境 ✅、网络直连 arXiv ✅、雷达脚本 ✅、网页监测 ✅、内容管线全套验收 ✅。
**本地机器不具备的能力**：Git 仓库与 remote ❌、gh CLI ❌、RSS 阅读器 ❌、云端触发能力 ❌（本机无法替代 GitHub）。

**最短补齐路径**：初始化 Git + 推送到私有仓库 + 手动触发一次 Actions。这一步完成后，①②③④ 中的 ②④ 才能宣称生产就绪；③ 是可选增强。

> 不要在报告里把「文件写好了」写成「已验证」。判断是否生产就绪的唯一标准是**绿色对勾 + 回写文件 + 本地 pull 到内容**。
