# 复现仓库规范

> 每篇顶刊拆解对应一个独立 GitHub 仓库。规范目标是：读者点进 Colab 能在 60 秒内跑出效果，审计者能逐行核对参数。

## 1. 复现三层阶梯（按顺序建，不许跳级）

| 层级 | 名称 | 依赖 | 作用 | 必备 |
|------|------|------|------|------|
| L0 | 零依赖最小复现 | 纯 Python 标准库 | 算法骨架的参考基石，也是 C++ 硬指标的对拍基准 | 必须 |
| L1 | 依赖版复现 | numpy / scipy / trimesh 等 | 贴近论文实验设置，出图出数 | 必须 |
| L2 | 工程/引擎移植 | C++ / OCCT / UE 5.6 等 | 产品化验证，对接 App | 按需 |

**铁律**：L0 跑不通，禁止写 L1；L1 测试不过，禁止写 L2。每一层都要有端到端实跑记录。

## 2. 仓库目录结构

```text
<repo>/
├── README.md                 # 见第 3 节模板
├── LICENSE                   # MIT 或 Apache-2.0，必须存在
├── repro_minimal.py          # L0：纯标准库，可直接 python 运行
├── repro_full.py             # L1：依赖版
├── requirements.txt          # 精确锁定版本，如 numpy==2.1.3
├── environment.yml           # conda 环境（可选，但推荐）
├── colab.ipynb               # Colab 一键运行入口
├── tests/
│   └── test_core.py          # 关键不变量测试
├── _verification.md          # 端到端实跑记录（命令 + 输出摘要）
├── data/
│   └── README.md             # 数据出处、许可、预处理步骤
└── figures/
    └── README.md             # 图片来源与授权说明
```

## 3. README.md 模板

```markdown
# <论文短名>：最小复现

> <一句话说明这篇复现做了什么、能跑出什么效果>

- 论文：<标题>，<作者>，<venue year>，[arXiv:xxxx.xxxxx](url)
- 官方代码：<url 或「无」>
- 硬核度：科普图解 / 公式推导 / 附复现代码（勾选）
- 许可证：<MIT / Apache-2.0>

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](<colab notebook url>)
[![Open in Spaces](https://img.shields.io/badge/%F0%9F%A4%97%20Hugging%20Face-Spaces-blue)](<space url>)

## 跑起来（60 秒）

L0 零依赖：
    python repro_minimal.py
    预期输出：<关键输出>

L1 依赖版：
    pip install -r requirements.txt
    python repro_full.py

## 核心公式

<KaTeX 公式 + 符号表>

## 输入与噪声前提

本复现的输入噪声条件为 <...>。所有精度数字仅在该条件下成立。
算法残差 <数字> 与控制点噪声 <数字> 分开报告，不混用。

## 参数恢复核验

合成真值由逆变换生成：<公式>。apply 签名为 (c, d)。

## 测试结果

    pytest tests/ -q
    <通过数> passed

## 实跑记录

见 [_verification.md](./_verification.md)。包含环境、命令、输出摘要、失败重试记录。

## 引用

    @article{...}
```

## 4. Badge 规范（必须真实可点）

- **Colab**：`[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](<notebook url>)`
- **Hugging Face Spaces**：`[![Open in Spaces](https://img.shields.io/badge/%F0%9F%A4%97%20Hugging%20Face-Spaces-blue)](<space url>)`
- **许可证**：`[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)`
- 发布前逐个点击验证，禁止留死链。Colab notebook 必须设置为「任何人可查看」。

## 5. 环境锁定要求

- `requirements.txt` 必须精确版本（`==`），不得用 `>=`。
- 记录 Python 版本与操作系统到 `_verification.md`。
- L0 不得 import 任何第三方库；`verify_pipeline.py` 会检查这一条。

## 6. 验收门禁

- [ ] L0 纯标准库，`python repro_minimal.py` 跑通
- [ ] L1 `pytest tests/ -q` 全部通过
- [ ] `_verification.md` 有干净环境实跑记录
- [ ] 所有 badge 点击可达
- [ ] LICENSE 存在
- [ ] 噪声前提与残差分开声明
