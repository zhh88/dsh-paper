# 贡献指南

这个仓库的默认读者是**未来的自己**。所以第一条规则不是"写得漂亮"，
而是"半年后还能照着跑通"。

## 1. 环境

```bash
python --version          # 需要 3.10+
python -m unittest discover -s tests -v
```

没有 `requirements.txt`，没有虚拟环境要求，不需要联网。
如果你发现某处非要 `pip install` 才能跑，那就是 bug，先报 issue。

## 2. 提交前必须跑的四条

```bash
python -m unittest discover -s tests -v                      # 25 项
python -m dshpaper check --topic examples/vio-fusion          # 23 项
python -m dshpaper check --topic examples/nexus-mesh-diffusion # 26 项
python -m dshpaper verify --manifest examples/nexus-mesh-diffusion/paper-manifest.json \
  --evidence-dir agent/state/evidence/2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54 \
  --artifacts-dir agent/state/artifacts/2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54 \
  --gate-report agent/state/gate_results/2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54.json
```

或者直接 `make all`。**四条全绿才算 complete**——"代码写完了"不算。

## 3. 加一个新样例

```bash
cp -r examples/vio-fusion examples/<slug>
```

修改清单：

| 文件 | 要改什么 |
|---|---|
| `paper.md` | frontmatter 的 `title` / `discipline` / `paper_uid`；正文四段 |
| `repro_minimal.py` | 换成新论文的机制复现，保持零依赖，支持 `--artifacts` |
| `tests/test_core.py` | 至少覆盖"核心机制的一个不变量" |
| `repo-README.md` | 复现说明 + Colab badge + 噪声/指标声明 |
| `distribution-kit.md` | 四个平台各一套，链接带 `utm_` |
| `paper-manifest.json` | 六个身份字段 + 证据 + `metrics` 基线 |

然后：

```bash
python -m dshpaper flywheel uid --manifest examples/<slug>/paper-manifest.json
# 把 paper_uid 填回 manifest
python -m dshpaper flywheel capture --manifest ... --evidence-dir agent/state/evidence/<uid>
python -m dshpaper verify --manifest ... --register
python -m dshpaper check --topic examples/<slug>
```

三个样例分别覆盖了 `registration` / `rendering` / `generative` 三种 discipline，
新样例应至少补齐其中一种的纪律要求，不要退化成"只有结构没有声明"。

## 4. 加一道门禁

顺序固定，不许反：

1. 写"必须被拦住"的用例（`tests/test_contract_gate.py`），先看它红
2. 在 `gates.py` 实现 `gate_xxx(...) -> GateResult`
3. 在 `verify.py` 的 `gates` 列表加 `gate_entry(...)`
4. 补"应该通过"的用例，看它绿
5. 在 `docs/gates.md` 补一节：判据、原因码、反例
6. `CHANGELOG.md` 记一行

**没有反向用例的门禁等于没有门禁。**

## 5. 改契约字段

见 `docs/contract.md` 第 7 节。要点：先加校验、再加字段、升 `SCHEMA_VERSION`。

## 6. 文案规则

- 规则类事实（费率、额度、发布日）必须带核实日期，例如"（2026-12 核实）"
- 不写"应该"、"大概"、"通常"——要么给命令，要么给原因码
- 包名严格区分：`fTetWild`（C++ 库）≠ `pytetwild`（Python 包）；
  `trimesh`（库）≠ `trimesh`（模块名大小写）
- 中文正文用全角标点，代码/路径/标识符用半角并加反引号

## 7. 提交信息

```
<type>: <一句话>

<body 说明为什么，而不是做了什么>
```

`type` 取 `feat` / `fix` / `docs` / `test` / `refactor` / `chore`。

示例：

```
fix: 门禁通过时不再把 INFO 追加进 reasons

passed = not reasons 在追加 INFO 之后计算，会把成功翻成失败。
先算 passed 再追加，并补一条回归测试。
```

## 8. 不要提交的东西

- `site/public/`（构建产物，`make site` 可重建）
- `agent/state/artifacts/`（视觉门禁产物，含 2.8MB PPM）
- 任何 `.venv` / `__pycache__`
- 任何 token / cookie / 私有 URL

**要提交**的例外：`agent/state/evidence/` 与 `agent/state/gate_results/`。
证据快照是离线复算门禁的前提，删了就只能在联网环境验证。

## 9. 署名

提交作者固定为仓库身份：

```bash
git config user.name "zhh"
git config user.email "huij51555@gmail.com"
```
