# 快速开始：从零到一篇过门禁的论文

前置：Python 3.10+。不需要 `pip install` 任何东西，不需要云 API key。

## 0. 拿到仓库并自检

```bash
git clone git@github.com:zhh88/dsh-paper.git
cd dsh-paper
python -m dshpaper --version
python -m unittest discover -s tests -v      # 期望 25 项全绿
```

## 1. 建库

```bash
python -m dshpaper init
# {"status": "ok", "db": ".../data/flywheel.db", "tables": [...]}
```

已有库时用 `--describe` 只看行数：

```bash
python -m dshpaper init --describe
```

## 2. 取候选论文（唯一需要联网的日常步骤）

```bash
# 工作日：arXiv 分类 RSS
python -m dshpaper radar --categories cs.GR,cs.RO,cs.CV \
  --keywords "gaussian,splatting,SLAM,embodied,physics,NeRF,RTK"

# 周末/假日：arXiv 官方 skipDays 会停更，加 API 回溯
python -m dshpaper radar --categories cs.GR,cs.RO,cs.CV \
  --keywords "gaussian,splatting,SLAM,embodied,physics,NeRF,RTK" \
  --api-days 5 --hf --min-upvotes 5

# 没有 RSS 的一手页面（Ke-Sen changelog 等）
python -m dshpaper watch --config config/watch_pages.json
```

产物落在 `inbox/<日期>.md` 与 `inbox/pages-<日期>.md`。
已见 ID 记在 `inbox/.seen.json`，重复运行不会重复推送。

选题三问（写进 `docs/sources.md`）：
1. 是不是顶会/顶刊正式版（`proceedings` > `accepted` > `preprint`）？
2. 论文原文能不能拿到（可验证的 DOI / arXiv / 官方 PDF）？
3. 有没有官方代码，或者能不能用标准库复现核心机制？

## 3. 建话题目录

```bash
cp -r examples/vio-fusion examples/my-topic
```

结构必须齐：

```
examples/my-topic/
├── paper.md               四段长文（用 templates/paper-deconstruction.md）
├── repro_minimal.py       纯标准库最小复现，必须支持 --artifacts
├── tests/test_core.py     unittest，可被 discover 到
├── repo-README.md         复现仓库 README（含 Colab badge）
├── distribution-kit.md    X / 知乎 / 小红书 / B站 四套物料
└── paper-manifest.json    主键 + 证据 + 评分 + 指标
```

## 4. 写最小复现

硬约束：**只许标准库 import**。允许的模块见 `dshpaper/gates.py` 的 `ALLOWED_IMPORTS`。

如果要出门禁产物（`--artifacts DIR`），必须遵守：

```python
parser.add_argument("--artifacts", default="")
...
if args.artifacts:
    out = Path(args.artifacts); out.mkdir(parents=True, exist_ok=True)
    (out / "figure.svg").write_text(svg, encoding="utf-8")
    (out / "figure.ppm").write_bytes(ppm_bytes)   # 800×600，P6
```

两条硬要求：
- 尺寸固定 `800×600`
- 同一输入两次运行必须**逐像素一致**（不写时间戳、不用 `random` 不设种子、不依赖字典序）

## 5. 写 manifest

```json
{
  "year": "2026",
  "venue": "siggraph",
  "slug": "my-topic",
  "title": "论文完整标题",
  "doi": "10.1145/xxxxxxx",
  "arxiv_id": "2607.13563",
  "source_stage": "proceedings",
  "license_spdx": "CC-BY-4.0",
  "paper_dir": "examples/my-topic",
  "paper_uid": "",
  "score": 0,
  "score_json": {},
  "evidence": [
    {
      "source_url": "https://arxiv.org/abs/2607.13563",
      "content_hash": "",
      "license_spdx": "CC-BY-4.0",
      "license_source": "arXiv abstract page: CC BY 4.0"
    }
  ],
  "runs": [],
  "gates": [],
  "metrics": [
    {"period": "2026-12", "platform": "x", "impressions": 0, "upvotes": 0,
     "stars": 0, "downloads": 0, "orders": 0, "note": "基线：发布前"}
  ]
}
```

`paper_uid` 先留空，下一步自动算：

```bash
python -m dshpaper flywheel uid --manifest examples/my-topic/paper-manifest.json
```

把输出的 `paper_uid` 填回 manifest（`uid` 命令会校验声明值与计算值是否一致）。

## 6. 抓证据快照

```bash
PUID=$(python -c "import json;print(json.load(open('examples/my-topic/paper-manifest.json'))['paper_uid'])")

python -m dshpaper flywheel capture \
  --manifest examples/my-topic/paper-manifest.json \
  --evidence-dir "agent/state/evidence/$PUID"
```

`capture` 会：下载原始字节 → 写 `evidence_0.bin` → 回填 `content_hash` / `http_status` /
`etag` / `last_modified` / `fetched_at`。

拿到 403 的页面（部分出版商）**不要伪造快照**。删掉那条证据，或换成可访问的一手源。

## 7. 跑门禁

```bash
python -m dshpaper verify \
  --manifest examples/my-topic/paper-manifest.json \
  --evidence-dir "agent/state/evidence/$PUID" \
  --artifacts-dir "agent/state/artifacts/$PUID" \
  --gate-report "agent/state/gate_results/$PUID.json" \
  --register
```

退出码语义：

| 码 | 含义 |
|---|---|
| 0 | 四门禁全过 |
| 2 | manifest 里的 `paper_uid` 与计算值不一致 |
| 4 | 有门禁 block |
| 5 | 写库时发现证据/运行记录缺字段（部分写入） |

被 block 时看 `gate_results/<uid>.json` 里的 `reasons`，逐条对应 `docs/gates.md` 的原因码。

## 8. 结构验收

```bash
python -m dshpaper check --topic examples/my-topic
```

这一步检查的是文档契约，不是算法：四段结构、纪律关键词、零依赖 import、Colab badge、
分发物料四平台、UTM 参数。全绿后会生成 `_verification.md`（实跑记录）。

## 9. 出站

```bash
python -m dshpaper site build --site-root site --base-url "https://zhh88.github.io/dsh-paper"
python -m dshpaper site verify --site-root site   # 项数随论文数增长
```

把 `examples/my-topic/paper.md` 导入站点：

```bash
python -m dshpaper site import \
  --src examples/my-topic/paper.md \
  --assets examples/my-topic/assets \
  --site-root site \
  --slug my-topic \
  --description "一句话摘要" \
  --tags "顶刊拆解,网格生成"
```

## 10. 发布前

逐项过 `docs/checklists/pre-publish.md`。三个红线：

1. 所有论文元数据（标题/作者/DOI/版本）已用一手源复核
2. 包名/版本号逐一核对（`fTetWild` ≠ `pytetwild`）
3. 精度结论必须声明输入噪声水平

## 常见失败与处理

| 症状 | 原因 | 处理 |
|---|---|---|
| `PAPER_UID_MISMATCH` | 改了 title/doi 但没重算主键 | 重跑 `flywheel uid` 并填回 |
| `EVIDENCE_SNAPSHOT_MISSING` | 没跑 `capture`，或目录传错 | 检查 `--evidence-dir` 是否等于 `agent/state/evidence/<uid>` |
| `THIRD_PARTY_IMPORT: numpy` | 最小复现引了第三方 | 改写成标准库，或换成 `repro_deps.py` 另存（门禁只查 `repro_minimal.py`） |
| `NON_DETERMINISTIC_PPM` | 输出里有时间戳/随机数 | 固定种子，去掉 `datetime.now()` 之类的字段 |
| `BLANK_OR_FLAT_IMAGE` | 输出纯色 | 检查绘图逻辑，std 必须 > 5.0 |
| `COMMERCIAL_BLOCKED_BY_LICENSE` | 资产是非商业许可 | 免费科普可发，付费包必须剔除该资产 |
