# Nexus 核心机制 L0 复现

> **全局主键**：`2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54`
> 证据、门禁、运行与分发指标统一记录在 `paper-manifest.json`，并写入 `data/flywheel.db`。
>
> **诚实的边界**：本文对应的论文 *Nexus: Native Mesh Generation with Diffusion*（SIGGRAPH 2026 / TOG, DOI 10.1145/3811344, arXiv:2607.13563）**没有官方开源代码仓库**。
> 本仓库不是官方实现的改写，也不训练任何模型。它用纯标准库把论文的两个核心机制做成可运行、可核对的数学示意：
> 1. 八叉树粗到细顶点生成；
> 2. Spacetime Interval 一阶判边 / 二阶判面（边优先三元闭环）。
>
> 它**不能**生成论文展示那种网格，也**不代表**论文训练模型的生成质量。

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/your-handle/your-repo/blob/main/nexus_l0.ipynb)
> badge 为规范占位；本 L0 零依赖脚本纯标准库，本地直接跑即可，Colab notebook 尚未发布，发布前请替换或删除该 badge。

## 快速开始

```bash
python repro_minimal.py
python -m unittest discover -s tests -v
```

零依赖：Python 3.10+ 标准库即可，无需 `pip install`，无需 GPU。

## 预期输出要点

- 八叉树每层占用格子数单调递增（粗到细）；
- 一阶区间：空间距更小的 `u-w` 因时间分量大而被判为**无边**，对照 `u-v` 有边；
- 二阶区间 + 边优先：K4 构造检出 6 边 4 面，时间分量过大的假点 `x` 被剔除；
- 7 项单元测试全过。

## 论文公式对照

| 论文式 | 含义 | 本仓库实现 |
|---|---|---|
| (1) `p(ℳ\|𝒞)=p(𝒱\|𝒞)·p(ℱ\|𝒱,𝒞)` | 顶点/拓扑解耦 | 结构说明（`paper.md`） |
| (2) `p(𝒱\|𝒞)=∏_d p(𝐎_d\|𝐎_{d−1},𝒞)` | 八叉树逐层分解 | `coarse_to_fine()` |
| (3) `d(u,v)=‖s_u−s_v‖²−‖t_u−t_v‖²` | 一阶时空区间判边 | `spacetime_1st()` |
| (4) `‖z_uw‖²‖z_vw‖²−⟨z_uw,z_vw⟩²` | 面积平方 | `squared_area_sq()` |
| (5) `d(u,v,w)=A²_s−A²_t` | 二阶时空区间判面 | `spacetime_2nd()` |

## 数据来源与授权

- 论文原文：arXiv:2607.13563，CC BY 4.0；ACM DL DOI 10.1145/3811344（ACM 开放获取）。
- 论文定量结果：Table 3（Objaverse / Toys4K 的 HD/CD）、Table 9（拓扑消融）、§5 Limitations。引用条件见 `paper.md`。
- `assets/*.svg` 为**本仓库原创自绘**，未使用论文原图；可自由使用。
- 本仓库代码为独立实现，未复制任何官方代码（官方代码不存在）。

## 评测指标口径

- HD（Hausdorff Distance）：最大表面偏差，越低越好；CD（Chamfer Distance）：平均重建误差，越低越好。
- 论文在 50,000 个均匀采样点上计算，网格归一化到 `[-1,1]`。
- 本 L0 脚本不计算 HD/CD——那是训练模型才能产生的输出，机制示意不冒用。

## 已知边界

- L0 是机制示意，不是可训练模型；没有 DiT、flow matching、拓扑 VAE 的实现。
- 论文训练配置为 32× A100 × 400K steps、约 2B 参数；本仓库不涉及训练。
- 嵌入向量在 L0 中是手工构造的拓扑潜变量，其「空间分量」不是网格物理坐标。
