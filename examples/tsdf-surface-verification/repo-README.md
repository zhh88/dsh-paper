# TSDF Surface Verification in Stereo SLAM — 核心机制最小复现

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/)

> **这是机制示意，不是论文系统**。本仓库用纯标准库把论文的核心几何机制跑出来给人看，
> 不产出论文里的地图，也不宣称复现论文精度。论文有官方代码（arXiv ancillary
> `stereo_slam_geometry_v2_code.zip`），本仓库与它无关、不是它的副本。

## 一键运行

```bash
python repro_minimal.py
python -m unittest discover -s tests -v   # 17 项
# 视觉门禁双跑：
python repro_minimal.py --artifacts /tmp/run1
python repro_minimal.py --artifacts /tmp/run2
```

零第三方依赖，Python 3.10+，断网可跑。

## 复现了什么

| 模块 | 对应论文 | 代码位置 |
|---|---|---|
| 投影式 TSDF 融合 + 截断 | 式 4 | `tsdf_contribution` / `fuse` |
| zero-crossing 插值定位 | §3.5 | `crossing_position` |
| 修正法线模板（单侧/双侧 + α 插值 + 边弦兜底） | 式 7 | `derivative_1d` / `crossing_normal` |
| 可见性投票 + 保留规则 | 式 5 / 6 | `visibility_votes` / `crossing_retained` |
| first-hit 指标 C / Aτ / P10 | 式 9 | `first_hit_metrics` |
| 保守圆盘投影边界 + Cauchy–Schwarz | 式 8 | `projection_margin` / `cauchy_schwarz_holds` |

## 评测口径（指标不是普适承诺）

论文的评测协议：参考深度在 [0.55, 7.8] m；主终点 A5 阈值 5 cm；
覆盖 C 计入所有有限命中，缺失预测进分母但不进分子；早到命中 P10 指
`ẑ < z_ref − 0.10 m`。**P10 下降可能来自 coverage 丢失**，必须三个指标一起看。

前端/场景前提：被动双目 + StereoSGBM 或预训练 S2M2/HITNet；位姿来自
SIFT/EPnP + 图优化或外部估计；解析场景在 CPU 上跑。结果不代表任意硬件、
任意场景下的表现——增益幅度随场景与前端而变。

本 L0 复现的断言是**数学不变量**（例如倾斜仿射场法线 = (1,1,1)/√3、
单侧差分跨度为 v、保留规则各分支），不是论文实测数字。

## 素材

`assets/fig1-false-surface.svg` / `fig2-normal-stencil.svg` / `fig3-voting-gate.svg`
均为本仓库原创自绘，亮/暗双版，可自由使用。**未使用论文原图**。

## 论文与许可

- 论文：arXiv:2612.11133，DOI 10.48550/arXiv.2612.11133，**预印本、非最终版**。
- 论文许可：CC BY 4.0。官方代码见论文 ancillary 文件。
- 本复现代码：随主仓库许可。
