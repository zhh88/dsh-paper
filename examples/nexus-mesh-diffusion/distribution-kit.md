# Nexus 拆解 · 一鱼多吃分发物料

> **paper_uid**：`2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54`（所有平台回流数据按此主键写回飞轮）
>
> 统一 UTM：`?utm_source=<platform>&utm_medium=social&utm_campaign=nexus2026`
> 落地页：`https://<你的域名>/papers/nexus-native-mesh-diffusion`
> 长文标题：把网格生成从「排队报数」改成「同时填空」：Nexus 如何用扩散模型直接吐出完整三角网格

## X / GitHub

**英文短推（配 fig1 GIF 或静态图）**

> Mesh generation used to be autoregressive: one token at a time, minute-level, and one wrong token ruins the rest.
>
> Nexus (SIGGRAPH 2026 / TOG) drops serialization entirely:
> • octree coarse-to-fine vertex diffusion
> • Spacetime Interval: ‖Δs‖² − ‖Δt‖² for edges, A²_s − A²_t for faces
>
> Full breakdown + zero-dep mechanism demo → [link]
>
> @ 作者账号（核对后再 @）

**中文版**

> 网格生成告别「排队报数」：Nexus 把顶点和拓扑拆开，两路扩散整体生成。
> 一阶时空区间判边、二阶判面，还支持非流形。
> 无官方代码，所以我只做了机制级零依赖复现——不含模型，不冒充。
> 长文 + 自绘图 → [link]

## 知乎 / 掘金 / CSDN

**标题备选**
1. SIGGRAPH 2026 论文拆解：为什么三角网格不该被「排队生成」？
2. 从 Minkowski 度量到网格拓扑：Nexus 的时空区间到底妙在哪？
3. 无官方代码怎么拆顶刊？以 Nexus 为例做一次诚实的机制复现

**导语（可直接用）**

> 大多数自回归网格生成方法把网格压成一串 token 逐个预测：序列随复杂度线性增长，分钟级生成，而且一个 token 错了后面全乱。Nexus 的思路是——网格本来就没有天然顺序，为什么要给它排序？
> 它把生成拆成顶点的八叉树粗到细扩散、以及逐顶点拓扑潜变量的扩散，并引入「时空区间」：用 `‖Δs‖² − ‖Δt‖²` 判边、用 `A²_s − A²_t` 判面。本文逐条推导公式，并用纯标准库把这两个机制跑出来。
> 先说清楚：这篇论文**没有官方开源代码**，本文复现的是机制，不是模型。

**正文结构**：直接取 `paper.md` 四段，保留 Table 3 / Table 9 与 Limitations，文末放 GitHub 与订阅入口。

## 小红书 / 即刻

**卡片 1（痛点）**
> 生成一个 3D 模型，为什么要「一个点一个点报数」？
> SIGGRAPH 2026 新论文说不排了。

**卡片 2（对比）**
> 左：自回归报数，错一个毁一串
> 右：八叉树填格子 + 拓扑贴名片，同时长出来
> （配 `assets/fig1-autoregressive-vs-diffusion.svg`）

**卡片 3（核心公式）**
> 判边：空间距离² − 时间距离² > 0
> 判面：空间面积² − 时间面积² > 0
> 时间的角色是「小说变量」，专门吸走拓扑畸变

**卡片 4（证据）**
> 换成欧氏距离，面 F1 从 0.99985 掉到 0.85948
> 换成球面余弦，掉到 0.65178
> （论文 Table 9，8k iterations）

**卡片 5（边界）**
> 512 分辨率仍要约 1 分钟
> 不预测法线，需额外朝向修正
> 官方没放代码——别信「一键复现」的宣传

**卡片 6（引流）**
> 完整公式推导 + 自绘矢量图 + 零依赖机制代码
> 见主页知识库，文末有 GitHub 链接

## B站 / YouTube 分镜（3 分钟）

| 时间轴 | 画面 | 口播 |
|---|---|---|
| 0:00–0:08 | fig1 左半动画：token 依次吐出，第 4 个标红 | 「这是 SIGGRAPH 2026 的一篇网格生成论文。它只改了一件事：不再让网格排队。」 |
| 0:08–0:30 | fig1 右半：八叉树逐层填格 | 「传统方法把网格压成一串 token 逐个预测，分钟级，一个错了后面全乱。但网格本来就没有天然顺序。」 |
| 0:30–1:20 | fig2 + paper 公式逐行高亮 | 「第一步，把顶点看成八叉树里的占用格子，从粗到细逐层生成，复杂的地方自动多给顶点。」 |
| 1:20–2:05 | fig3：空间/时间分量相减，u-w 被判无边 | 「第二步最妙：给每个顶点一个 Space 和一个 Time 向量。空间近不代表有边，时间分量负责把这种假邻居推开——这就是时空区间。」 |
| 2:05–2:30 | 终端跑 `repro_minimal.py`，展示 u-w 判定与 K4 六边四面 | 「官方没放代码，我就用纯标准库把机制跑了一遍。注意这是机制示意，不是训练好的模型。」 |
| 2:30–3:00 | Table 9 数字 + Limitations 逐条 | 「换成欧氏距离，面 F1 直接掉到 0.86。但它也不是万能：512 分辨率仍要一分钟，法线还得另做修正。完整推导在知识库，我们下期见。」 |

## 红线

- 不说「官方代码已复现」——官方根本没有代码。
- 不把 L0 机制示意宣传成「模型复现」。
- 不使用论文 teaser / Figure 1–4 原图；只用 `assets/` 自绘 SVG。
- Table 9 的 8k / 50k iterations 不混比。
- 所有 HD/CD 数字必须带 `[-1,1] 归一化 + 50,000 采样点` 条件。
