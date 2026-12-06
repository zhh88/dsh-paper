# Sparse-to-Complete — 轨迹规划机制最小复现

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/)

> 对应论文：**Sparse-to-Complete: From Sparse Image Captures to Complete 3D Scenes**
> Yiyang Shen, Yin Yang, Kun Zhou, Tianjia Shao — SIGGRAPH 2026 Conference Papers
> DOI [10.1145/3799902.3811099](https://doi.org/10.1145/3799902.3811099) · [arXiv:2605.05664](https://arxiv.org/abs/2605.05664) · [项目页](https://gapszju.github.io/S2C-3D/)

论文**官方代码已开源**：[`yyyoungs/S2C-3D`](https://github.com/yyyoungs/S2C-3D)（MIT，含 `Pi3` 子模块与 CUDA 光栅化扩展，不含预训练权重）。

**本仓库不是官方代码的改写，也不是它的替代**。官方实现要 GPU、要编译 CUDA、要 3000 步微调；本仓库只用标准库复现论文里**唯一可以脱离扩散模型独立验证**的那一部分——**§3.4 的相机轨迹规划**。其余部分（场景专用扩散微调、一致性引导采样）无法用标准库诚实复现，本仓库不做任何相关声称。

## 一键运行

```bash
python repro_minimal.py                          # 纯标准库，秒级
python repro_minimal.py --artifacts /tmp/out     # 额外输出确定性 SVG + PPM
python -m unittest discover -s tests             # 16 项断言
```

前两条命令不需要 `pip install` 任何东西，也不需要 GPU、不需要联网。

## 评测口径

本仓库**不复现论文的渲染质量，因此不产生 PSNR / SSIM / LPIPS**。它只报告**几何覆盖率**这一项可由纯几何确定的量：

| 量 | 定义 | 本仓库的取值 |
|---|---|---|
| 表面采样点 | 6×4×2.6 m 房间六个面上按 0.4 m 间距采样 | 730 点 |
| 覆盖率 | 至少被一台相机视锥看见的采样点占比 | 见下方输出 |
| 信息增益 | 某相机新看见的采样点数（Eq.8） | 每步 > 73 点才收下 |
| 位姿距离 | 平移欧氏距离 + 旋转夹角（Eq.9） | 用于选最近的 2 台插入 |

参考输出（输入 4 台相机、视场 55°×40°、有效深度 0.15–4.0 m）：

```
覆盖率（输入）        = 110/730 = 15.1%
覆盖率（输入间插值）  = 256/730 = 35.1%
覆盖率（规划+插值）   = 580/730 = 79.5%
```

**论文侧的数字**（仅作引用，本仓库未复现）来自 Table 1，条件是 Replica 4/5/6 视角、ScanNet++ 6/7/8 视角、硬件 RTX 4090：Replica 6-view 完整模型 `20.360 / 0.721 / 0.281`（PSNR / SSIM / LPIPS），ScanNet++ 6-view `17.779`、8-view `18.777`（PSNR）。这些**不代表**任意硬件、任意视角数、任意场景下的表现，也**不代表**本仓库跑出了相同画质。

## 复现了哪些机制 / 哪些没有

| 论文部件 | 本仓库 | 说明 |
|---|---|---|
| §3.2 π³ 前馈几何初始化 | ❌ | 需要模型权重 |
| §3.3 场景专用扩散微调（LoRA） | ❌ | 需要训练，不可能用标准库做 |
| §3.4 信息增益 + 贪心轨迹规划 | ✅ | 视锥-采样点求交、Eq.8 增益、Eq.9 位姿距离、Eq.10 插值 |
| §3.5 免训练一致性引导采样 | ❌ | 需要冻结的扩散模型 |

**已知简化**（都是会让结果偏离论文的地方，写在这里而不是藏着）：

1. 论文的 φ=0.1 作用在「插入的整条子轨迹」上；本实现作用在**单台候选相机**上。判据同源，作用对象不同。
2. **不做遮挡判定**，只判视锥、深度区间与张角。覆盖率绝对值因此偏高；「规划 > 插值」的相对结论不依赖遮挡。
3. 论文用 N′ 个球面采样点**近似交集面积**；本实现直接数「点是否落在视锥内」，不做面积积分。
4. 候选相机是固定栅格（4×3×2 位置 × 8 偏航 × 2 俯仰 = 192 个候选），论文是在 OBB 内**随机采样**。

## 目录

```
sparse-to-complete/
├── paper.md              长文拆解（四段 + 发布前自检）
├── repo-README.md        本文件
├── repro_minimal.py      L0 机制复现（纯标准库）
├── tests/test_core.py    16 项断言
├── assets/               三张自绘 SVG（fig1 流水线 / fig2 信息增益 / fig3 消融）
└── distribution-kit.md   四平台分发物料
```

## 许可

- 本仓库代码：MIT
- 本仓库文字与自绘图表：CC BY-NC-SA 4.0（见仓库根 `LICENSE-CONTENT`）
- 论文文字与图表：版权归原作者与 ACM；arXiv 页面为 arXiv 默认非独占分发许可（`nonexclusive-distrib/1.0`），**商业打包未获授权**
