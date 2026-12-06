# S2C-3D 拆解 · 一鱼多吃分发物料

> **paper_uid**：`2026-siggraph-sparse-to-complete-XXXXXXXX`（生成后由 `dshpaper flywheel uid` 回填，所有平台数据按此主键写回飞轮）
>
> 统一 UTM：`?utm_source=<platform>&utm_medium=social&utm_campaign=s2c2026`
> 落地页：`https://zhh88.github.io/dsh-paper/papers/sparse-to-complete`
> 长文标题：只给 4 张随手拍的照片，怎么把整个房间补全：S2C-3D 的「边拍边补」
>
> **变现限制（先看这条）**：论文 arXiv 页面用的是 arXiv 默认非独占分发许可，不是 CC 系列，**商业打包未获授权**。`dshpaper distribute` 会因 `gate_2_spdx_license` 拒绝为它生成付费物料。本文件只写**免费引流**版本；要卖，得先换一篇许可证允许商用的论文。

## X / GitHub

**英文短推（配 fig2 信息增益图）**

> 4 unposed phone photos → a complete room. S2C-3D (SIGGRAPH 2026) does it in three moves:
> • finetune a diffusion model *on this room* (LoRA, 3000 steps) to kill the domain gap
> • plan a camera path by information gain — gain < φ=0.1 and it stops
> • inject cross-view consistency as an energy gradient, **no training**
>
> Killed any one of them: −1.8 to −2.2 dB.
> Breakdown + zero-dep planner demo → [link]

**中文版**

> 随手拍 4 张照片，让算法把整间房补全——这篇 SIGGRAPH 2026 把「还差哪面墙」变成了可计算的量。
> 增益 = 这台相机新看见多少表面采样点，低于 10% 就不再往轨迹里加相机。
> 我把它那套轨迹规划用纯标准库跑了一遍：只在输入视角间插值覆盖 35.1%，按增益规划覆盖 79.5%。
> 官方代码 MIT 已开源，但我没碰它的模型——扩散那部分标准库做不出来，就不假装做出来了。
> 长文 + 自绘图 → [link]

**GitHub README 首段（如果单独发布复现仓库）**

> Zero-dependency mechanism reproduction of the camera-trajectory planner in S2C-3D (SIGGRAPH 2026).
> Reproduces §3.4 only: frustum–sample intersection, Eq.8 information gain, Eq.9 pose distance, Eq.10 interpolation.
> Does **not** reproduce the diffusion repair or the consistency-guided sampling — no GPU, no weights, no claims.

## 知乎

**标题（三选一，推荐第三个）**

1. 稀疏视角 3D 重建：S2C-3D 如何用 4 张照片补全整间房
2. 从 4 张照片到完整场景：SIGGRAPH 2026 的 S2C-3D 拆解
3. 房间只拍了 4 面墙里的 2 面，剩下的是什么？——S2C-3D 拆解

**导语（结论前置）**

> 这篇论文真正的贡献不是「补得好看」，而是**把「还差哪」变成了一个可以算的数**。
> 它的相机轨迹规划是纯几何的、可复现的；而扩散微调那部分是工程重活。
> 我把前者用纯标准库跑了一遍，覆盖率从 15.1%（纯输入）→ 35.1%（只在输入间插值）→ 79.5%（按信息增益规划）。
> 这个 35.1 vs 79.5 的差，就是论文 Fig.9 那张对比图的数字版。

**正文骨架**

1. 三个痛点（视角不一致 / 域差 / 只做插值）——**用论文原话的三个挑战，不要自己编第四条**
2. 三阶段流水线（配 fig1）
3. 信息增益怎么算（配 fig2，把 Eq.8 讲成人话：**只数第一次被看到的点**）
4. 一致性引导为什么能免训练（Eq.11–14，重点讲「深度反投影把多视图约束变成可微标量」）
5. 消融数字（配 fig3，强调掩码比噪声更重要这个反直觉结论）
6. 三条限制：室内封闭场景、凹形房间会崩、贪心不是最优

**结尾钩子**：把「拍摄引导」这个想法抛出去——增益公式天生适合做成手机端的「再拍两张」提示。论文没做，但这是读者能自己接手的活。

## 小红书

**图 1（封面）**：左边 4 张随手拍照片缩略，右边完整房间高斯渲染（用自绘示意图，不要用论文原图）
**文案**：

> 只拍了 4 张照片，算法把整间房补全了 🏠
>
> SIGGRAPH 2026 这篇做了三件事：
> ① 专门为「你这间房」微调一个补图模型
> ② 算出「还差哪面墙」，再决定相机往哪走
> ③ 让补出来的图互不打架，还不用重新训练
>
> 最妙的是第 ②：增益低于 10% 就停手，不追求越拍越多 📷
>
> #三维重建 #SIGGRAPH #计算机视觉 #科研拆解

**图 2–4**：fig2 信息增益示意 / fig3 消融柱状图 / 复现输出截图（覆盖率三行数字）
**注意**：小红书正文不能放外链，链接统一放评论区置顶。

## B站

**标题**：4 张照片补全整间房？SIGGRAPH 2026 S2C-3D 拆解 + 纯 Python 复现

**脚本大纲**

| 时间 | 内容 | 画面 |
|---|---|---|
| 0–15s | 钩子：手机拍 4 张，VR 里能走一圈 | 实拍对比 + 重建结果 |
| 15–60s | 三个痛点，逐个配失败案例 | fig1 上半 + 论文定性图的**重绘版** |
| 60–150s | 信息增益：只数第一次被看到的点 | fig2，逐点变色动画 |
| 150–240s | Eq.9/Eq.10：为什么连最近两台 | 相机轨迹动画 |
| 240–330s | 一致性引导 Eq.14：深度反投影 → 能量梯度 | 三张图叠合示意 |
| 330–400s | 跑复现：15.1% → 35.1% → 79.5% | 终端实跑 |
| 400–450s | 三条限制 + 拍摄引导这个想法 | fig3 + 结语 |

**简介文案**

> 论文：Sparse-to-Complete: From Sparse Image Captures to Complete 3D Scenes（SIGGRAPH 2026）
> DOI: 10.1145/3799902.3811099 · arXiv:2605.05664
> 官方代码（MIT）：github.com/yyyoungs/S2C-3D
> 我的机制复现（纯标准库，只做轨迹规划）：[link]?utm_source=bilibili&utm_medium=video&utm_campaign=s2c2026
> 说明：复现的是轨迹规划机制，不是论文模型；扩散部分未复现，视频里不会声称跑出了论文画质。

## 回流与合规

- 四个平台的点击都用带 `utm_source` 的链接，站点侧按 `paper_uid` 归集。
- **不得**把论文原图、Table 截图直接放进任何平台——版权归 ACM/作者。所有图示均为 `assets/` 下自绘。
- **不得**在物料里写「复现了论文效果」「达到 20.36 dB」这类话。本地只跑了几何覆盖率，画质数字全是引用。
- 商业打包（付费合集 / 付费课程 / Gumroad 上架）本条**不适用**：许可证未授权。要变现请换 CC BY 或 MIT 内容许可的论文。
