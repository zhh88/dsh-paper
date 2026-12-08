# 分发物料 — TSDF Surface Verification in Stereo SLAM

> 四个平台各写一版，所有外链带 `utm_source` / `utm_campaign`。
> 主链接：`https://zhh88.github.io/dsh-paper/papers/tsdf-surface-verification/`

## X / GitHub

**钩子**：机器人建图里有一堵「不存在的墙」——TSDF 把被遮挡的深处观测也融进来了。一篇 2026 新论文加了一道可见性投票，把两个真实场地的 5cm 内首次命中率从 9.80% 抬到 29.16%、3.47% 抬到 13.56%。

配套：三张自绘图解 + 纯标准库零依赖复现（融合 / 法线修正 / 投票 / 评分）。

`https://zhh88.github.io/dsh-paper/papers/tsdf-surface-verification/?utm_source=x&utm_campaign=tsdf-sv&utm_medium=social`

GitHub README 同款正文见 `repo-README.md`，issue/讨论区引用带 `utm_source=github`。

## 知乎

**标题**：机器人为什么会在空地上「看到」墙？拆一篇 2026 TSDF 可见性验证论文

**导语（结论前置）**：固定相机位姿下，给 TSDF 的零交叉加一道支持感知的自由空间门禁，能把 5cm 内的首次命中准确率提高十几个百分点——代价是覆盖率和早到命中的权衡，而且增益随场景和前端变化很大。这篇拆解把每个数字的来龙去脉、输入条件和论文自述的局限都摆出来，并附一份零依赖的几何机制复现。

正文见 `paper.md` 四段结构（30 秒看懂 / 原理图解 / 代码复现 / 工程落地）。

`https://zhh88.github.io/dsh-paper/papers/tsdf-surface-verification/?utm_source=zhihu&utm_campaign=tsdf-sv`

## 小红书

三行内说完：

1. 机器人建图会把「被挡住的深处」误记成墙 → 空地也敢走反而不敢走。
2. 新办法：提取表面候选后，投影回每个相机视图投票，证据不够就删掉。真实场地 5cm 命中 9.8%→29.2%。
3. 配三张手绘图解 + 一份零依赖 Python 复现，代码直接跑。

配图：`assets/fig1-false-surface.svg`（转成图片）。
链接：`https://zhh88.github.io/dsh-paper/papers/tsdf-surface-verification/?utm_source=xiaohongshu&utm_campaign=tsdf-sv`

## B站

**视频脚本大纲**（约 3 分钟）：

- 0–15s 钩子：一段机器人在空地前急刹的想象画面 → 「它看到的是一堵不存在的墙」。
- 15–60s 原理：TSDF 是什么、零交叉怎么定表面、假表面怎么来的（图 1）。
- 60–120s 核心：修正法线模板（图 2）、可见性投票与保留规则（图 3）。
- 120–165s 代码：`python repro_minimal.py` 现场跑，五个机制逐个打印。
- 165–180s 边界：增益随前端变、预印本非最终版、覆盖与精度的权衡。

简介链接：`https://zhh88.github.io/dsh-paper/papers/tsdf-surface-verification/?utm_source=bilibili&utm_campaign=tsdf-sv`
