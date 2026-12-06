# 资产分级与保护现状

> 结论先放这里：**在 2026-12-06 之前，这个仓库的"保护"等于没有。**
> 全仓库只有一份 MIT，读者可以合法拿走长文、图解、定价思路去卖；
> `data/flywheel.db` 还被提交进了公开仓库。下面是对症处理后的状态。

## 1. 资产分级

| 级别 | 资产 | 位置 | 授权 / 处置 |
|---|---|---|---|
| **A. 引流资产（可公开）** | 流水线代码、门禁实现、rubric 引擎、CI | `dshpaper/**`、`tests/**`、`.github/**` | MIT（`LICENSE`）。公开是营销，不是损失 |
| **B. 内容资产（公开但禁商用）** | 长文、自绘图解、复现说明、分发物料、规范文档 | `site/content/**`、`examples/**`、`docs/**`、`templates/**` | CC BY-NC-SA 4.0（`LICENSE-CONTENT`） |
| **C. 经营数据（不公开）** | 飞轮数据库、草稿、上架物料、成本与收入 | `data/*.db`、`agent/drafts/**`、`dist/**`、`private/**` | 已从版本库移出 + `.gitignore` |
| **D. 第三方材料（不可转售）** | 证据快照（arXiv / 项目页 / 出版方页面） | `agent/state/evidence/**` | 仅为复算哈希而存在；版权归原权利人，本仓库不主张权利 |

判定标准就一条：**这段东西被别人拿走，伤害的是"可信度"还是"收入"？**
伤害可信度 → 公开；伤害收入 → 私有。

## 2. 这次改了什么

| 动作 | 说明 |
|---|---|
| 拆许可 | `LICENSE` 只授权代码；新增 `LICENSE-CONTENT`（CC BY-NC-SA 4.0）；`NOTICE` 给出逐目录清单 |
| 移出数据库 | `git rm --cached data/flywheel.db`，改由 `dshpaper init` + `verify --register` 重建，任何人可复算 |
| 忽略商业中间产物 | `.gitignore` 增加 `dist/`、`agent/drafts/`、`private/` |
| 明确第三方边界 | `NOTICE` 第 3 节：证据快照不得转售，版权归原权利人 |

拆许可的实际效果：fork 你的代码去接私活 —— 允许，这正是引流的目的；
把《Nexus 扩散网格》长文打包成付费课程 —— **不允许**，因为内容是 NC。

## 3. 仍然存在的漏洞（必须知道）

**历史抹不掉。** `data/flywheel.db` 曾被提交，`git log` 仍可取出。
改 `.gitignore` 只影响未来，不影响已经推上去的提交。

三个选项，按彻底程度排序：

### 选项 A：接受现状（成本最低）

数据库里只有 1 篇论文的元数据与门禁记录，没有买家信息、没有收入数据。
如果它的内容你不介意公开，什么都不用做。

### 选项 B：重写历史（推荐，若确认库内无敏感数据）

```bash
pip install git-filter-repo
cd /e/zh/apps/dsh/dsh-paper
git filter-repo --path data/flywheel.db --invert-paths
git remote add origin git@github.com:zhh88/dsh-paper.git   # filter-repo 会删掉 remote
git push --force-with-lease origin main
```

代价：所有 commit hash 变化；已有的 clone 需要重新拉。本仓库当前无协作者、无 fork，
代价接近零。**GitHub 的 commit 页面缓存可能残留一段时间**，彻底清除需联系 GitHub 支持。

### 选项 C：整体转私有 + 另起公开样板仓（最彻底）

如果 `docs/**` 里的经营思路也不想公开：

1. Settings → General → Danger Zone → Change visibility → Private
2. 新建一个只含 `dshpaper/` + 脱敏样例的公开仓库，作为引流门面

## 4. 硬红线（不满足就别推）

- 仓库里**不得**出现：API key、cookie、私钥、`.env`、真实收款账号、买家邮箱
- `agent/local-ollama.patch.yml` 只允许写 `apiKeyEnv: OLLAMA_API_KEY` 这类变量名，不写值
- 证据快照只放"能证明引用为真"的最小字节，不放论文 PDF 全文
- 收费内容与免费内容的分界，写进 `paper-manifest.json` 的 `license_spdx`；
  `LicenseRef-Inria-NonCommercial` 这类许可，`dshpaper distribute` 会直接拒绝生成商业物料

## 5. 自查命令

```bash
# 敏感串扫描（应当只剩变量名与文档说明）
git grep -n -iE "api[_-]?key|secret|passwd|sk-[a-z0-9]{16}" -- . ':!*.lock'

# 确认运行态文件已不在版本库
git ls-files | grep -E "data/.*\.db|dist/|agent/drafts" || echo "干净"

# 确认授权范围
head -8 LICENSE; head -5 LICENSE-CONTENT
```
