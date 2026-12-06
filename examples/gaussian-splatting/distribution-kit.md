# 分发物料：3D Gaussian Splatting（SIGGRAPH 2023）

## 首发长文

- URL：`【知识库 url】/papers/3d-gaussian-splatting-siggraph2023`
- UTM：`?utm_source=knowledge&utm_medium=site&utm_campaign=3dgs-siggraph2023`

## 1. X / GitHub 英文短推（D0）

```
3DGS in one intuition: instead of marching rays through a neural fog, splat a
bag of anisotropic colored gaussians and alpha-blend them. Σ = R S Sᵀ Rᵀ.

Paper: 3D Gaussian Splatting (SIGGRAPH 2023), Kerbl et al.
Minimal stdlib repro of covariance + projection + blending (ASCII output):
【repo url】

@bernhardkerbl @gkopy -- thanks for the code.
```

配图：各向同性圆 vs 各向异性椭圆的 ASCII 对比截图，标注「my reproduction」。

## 2. 知乎 / 掘金 / CSDN 长文（D1）

- 标题：`SIGGRAPH 2023 3D Gaussian Splatting：为什么撒一把果冻比神经雾快`
- 文首：`首发于【你的代号】知识库：<url>`
- 文末：保留 GitHub + Colab + Newsletter 订阅提示。
- 长尾关键词：3DGS 原理、各向异性协方差、alpha 混合、NeRF 对比。

## 3. 小红书 / 即刻 图文卡片（D2）

- 标题：`顶刊黑科技：不用神经网络，撒一把彩色果冻就能实时 3D 渲染`
- 卡片 1：神经雾射线采样 vs 果冻泼溅的痛点对比。
- 卡片 2：各向异性椭圆示意图（自绘，标注来源）。
- 卡片 3：ASCII 复现截图（圆 vs 椭圆）。
- 卡片 4：一句话结论——「Σ = R S Sᵀ Rᵀ，1080p ≥30 FPS 的前提是论文硬件与场景」。
- 卡片 5：内测邀请。
- 评论区置顶：`完整代码与测试版 App 在知识库，见主页链接`。

## 4. B站 / YouTube 视频（D3–D5）

- 标题：`4 分钟讲透 3D Gaussian Splatting：从神经雾到彩色果冻`
- 简介：
  ```
  这期讲清 3DGS 为什么快：显式高斯 + 可微光栅化，绕开昂贵的射线采样。
  复现（纯标准库）：<url>
  完整推导：<url>
  ```
- 置顶评论：两个链接 + UTM。
- 结构：论文 Demo（标注来源）→ 类比拆解 → ASCII 复现实机录屏。

## 红线自检

- [x] 引用 1080p ≥30 FPS 时带硬件与场景前提
- [x] 论文原图未挪用（本样例图均自绘/自生成）
- [x] ASCII 图标注 my reproduction
- [x] 引流带 UTM
- [x] 未暴露真实身份
