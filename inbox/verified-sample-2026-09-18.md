# 已核验一手条目示例 · 2026-09-18 · SIGGRAPH 2026

> 本文件证明「不下载论文也能拿到一手情报」。所有链接均于 2026-12-05 现场抓取并交叉核对。
> 抓取方式：HTTP GET 网页/API 文本（零依赖 Python 标准库），**未下载任何 PDF、视频、代码仓库或数据集**。

## 条目（changelog 最新批次第一条）

- **标题**：Nexus: Native Mesh Generation with Diffusion
- **全局主键**：`2026-siggraph-nexus-native-mesh-diffusion-3a4a7c54`
- **录用标记**：`SIG/TOG`（Ke-Sen Huang changelog 原样标注，即 SIGGRAPH 2026 技术论文 / ACM TOG）
- **正式 DOI**：https://doi.org/10.1145/3811344 — 已在 ACM DL 核实：标题一致，ACM 已转 Open Access，Basic Edition 可免费阅读正文
- **作者预印本**：https://arxiv.org/abs/2607.13563 — 已在 arXiv 核实：标题一致，2026-07-15 提交（v1），8 位作者（Hanxiao Wang, Ying-Tian Liu, Yuan-Chen Guo, Qi-Yuan Feng, Zi-Xin Zou, Ding Liang, Biao Zhang, Yan-Pei Cao），cs.CV；arXiv 页面 Related DOI 字段回指 `10.1145/3811344`
- **方向**：网格生成 / 扩散模型（八叉树稀疏体素顶点 + Spacetime Interval 拓扑嵌入）

## 同批次可直接复现的条目（changelog 相邻链接，点击核对后再用）

| 标题 | 标记 | 预印本 / 项目页 | 代码 |
|---|---|---|---|
| AniGen: Unified S³ Fields for Animatable 3D Asset Generation | SIG/TOG | https://yihua7.github.io/AniGen_web/ | https://github.com/VAST-AI-Research/AniGen |
| MeshFlow: Mesh Generation with Equivariant Flow Matching | SIG | https://qiisun.github.io/MeshFlow/ | https://github.com/qiisun/MeshFlow |

## 时间线（这正是「首发窗口」）

```
2026-07-15  arXiv 预印本公开          ← 最早可拆解（尚未标注录用）
2026-09-18  Ke-Sen changelog 收录     ← 一手雷达：录用 + PDF + 项目页 + 代码链接齐备
SIGGRAPH 2026 会议期 / ACM DL 正式出版  ← 定稿版，写稿以此为准
```

注意：**arXiv 当天新论文 ≠ 顶刊录用**。今日雷达抓到的 `2612.06280`（IPE: Inverse Physics Engine for Video）等是预印本，changelog 里的 SIG/TOG 条目才是已录用顶刊。

## 下载边界（回答「要不要下载」）

| 阶段 | 需要下载到本地吗 | 说明 |
|---|---|---|
| 发现 / 筛选 / 建情报简报 | **不需要** | 只读网页 HTML 与 API 元数据；本地只多几个小文本文件 |
| 判断值不值得拆 | **不需要** | changelog 已给出 DOI / 预印本 / 视频 / 代码 / 数据五类链接，点开即可判断 |
| 写长文 / 推导公式 | **按需** | ACM OA 后可合法免费下载正式 PDF；或先用 arXiv PDF（无机构权限门槛） |
| 代码复现 | **需要时才 clone** | 只对决定复现的论文 clone 仓库；许可证先查，非商业许可不可进付费包 |

## 现场命令（零依赖，无需 pip install / conda 环境）

```bash
# 1) 一手源网页文本（不落 PDF）
python -c "import sys; sys.path.insert(0,'tools'); from watch_pages import fetch; r=fetch('https://kesen.realtimerendering.com/sig2026-changelog.html'); print(len(r['text']), 'chars'); print(r['last_modified'])"

# 2) 已验证条目 + 完整链接清单
python -c "import sys,re,html; sys.path.insert(0,'tools'); from watch_pages import fetch; t=fetch('https://kesen.realtimerendering.com/sig2026-changelog.html')['text']; i=t.find('Nexus: Native Mesh Generation'); seg=t[i-800:i+2200]; print(re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',seg)))[:500]); print(*dict.fromkeys(re.findall(r'href=[\"\x27]([^\"\x27]+)',seg)), sep='\n')"

# 3) 运行整套雷达（可选 HF 源失败自动降级）
dshpaper radar --categories cs.GR,cs.RO,cs.CV --keywords "gaussian,splatting,SLAM,embodied,physics,NeRF,RTK" --api-days 5 --hf
```
