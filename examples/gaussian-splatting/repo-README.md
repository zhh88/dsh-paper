# 3D Gaussian Splatting：核心机制最小复现

> 面向 SIGGRAPH 2023 论文的机制演示，非论文 3D CUDA 实现替代。

- 论文：3D Gaussian Splatting for Real-Time Radiance Field Rendering, Kerbl et al., ACM TOG 42(4), SIGGRAPH 2023, [arXiv:2308.04079](https://arxiv.org/abs/2308.04079), [DOI 10.1145/3592433](https://doi.org/10.1145/3592433)
- 官方代码：https://github.com/graphdeco-inria/gaussian-splatting
- 硬核度：科普图解 ✅ / 公式推导 ✅ / 附复现代码 ✅
- 许可证：MIT（本复现仓库；论文原文版权归 ACM 与作者）

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](【colab url】)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## 跑起来（60 秒）

L0 零依赖：

    python repro_minimal.py

预期输出：两幅 ASCII 对比图（各向同性圆 vs 各向异性椭圆）+「全部断言通过」。

L1 依赖版：【待补充】

## 核心公式

Σ = R S Sᵀ Rᵀ；Σ' = J Σ Jᵀ；C = Σ T_i α_i c_i，T_i = Π(1−α_j)。

## 输入与场景前提

静态场景 + 已校准多视图（COLMAP 稀疏点初始化）。非动态场景、非机器人可碰撞几何。
本 L0 只演示协方差构造、投影与混合机制，不产出论文级画质指标。

## 指标与硬件前提

论文报告 1080p 下 ≥30 FPS，测试硬件含 RTX 2080；画质指标为 PSNR / SSIM / LPIPS。
这些数字**不代表**任意硬件或任意场景下的端到端吞吐。引用时必须带条件。

## 测试结果

    python -m unittest discover -s tests -v
    4 passed

## 实跑记录

由 `dshpaper check --topic` 生成，见 `_verification.md`。

## 引用

    @article{kerbl20233dgs,
      title={3D Gaussian Splatting for Real-Time Radiance Field Rendering},
      author={Kerbl, Bernhard and Kopanas, Georgios and Leimk{\"u}hler, Thomas and Drettakis, George},
      journal={ACM Transactions on Graphics}, volume={42}, number={4},
      year={2023}, doi={10.1145/3592433}
    }
