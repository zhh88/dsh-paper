# VIO 多源融合：坐标对齐最小复现（演示样例）

> 演示样例，论文元数据均为占位符。本 README 展示复现仓库模板的正确填法。

- 论文：【待核实：标题】，【待核实：作者】，【待核实：venue year】，[arXiv:xxxx.xxxxx](【待核实】)
- 官方代码：【待核实：URL 或「无」】
- 硬核度：科普图解 ✅ / 公式推导 ✅ / 附复现代码 ✅
- 许可证：MIT

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](【colab url】)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## 跑起来（60 秒）

L0 零依赖：

    python repro_minimal.py

预期输出：两组对照（无噪声组残差 ≈ 1e-15；4cm 噪声组残差 ≈ 4cm），末尾「全部断言通过」。

L1 依赖版：【待补充，本样例仅演示 L0】

## 核心公式

$w = c \cdot z + d$。符号表：`z` 世界系、`w` 局部系、`c` 尺度×旋转、`d` 平移。

## 输入与噪声前提

控制点噪声：无噪声组 0cm；对照噪声组 4cm。所有精度数字仅在该条件下成立。
算法残差与控制点噪声分开报告，不混用。

## 参数恢复核验

合成真值由逆变换生成：`local → global = c⁻¹ · (local − d)`。
`GeoRef2D.apply(c, d)` 签名为 `(c, d)`，不是 `(M, t)`。

## 测试结果

    python -m unittest discover -s tests -v
    4 passed

## 实跑记录

由 `dshpaper check --topic` 生成，见 `_verification.md`。

## 引用

【待核实：BibTeX】
