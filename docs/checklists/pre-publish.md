# 发布前零错误检查清单

> 逐项勾选。任一项未通过，禁止发布。这份清单是为了防止「看起来对、实际错」的内容流出去。

## A. 事实与元数据

- [ ] 论文标题、作者、venue、年份与原文逐字核对
- [ ] arXiv ID / DOI 可打开且指向正确论文
- [ ] 官方代码仓库 URL 可打开；若无则明确写「无」
- [ ] 文中每个数字都能追溯到论文原文或自己的实跑输出
- [ ] 没有把论文的「实验条件」误写成「通用结论」

## A+. 情报来源与版本（新增门禁）

- [ ] 已生成 `paper_uid`（`YYYY-VENUE-slug-8hex`）并写入主稿、站点 HTML meta、`paper-manifest.json` 与 SQLite 飞轮；`dshpaper flywheel report` 可查
- [ ] frontmatter 已声明 `source_stage: preprint | accepted | proceedings`
- [ ] 选题可追溯到 `inbox/` 雷达简报，且已用一手源复核标题、作者、DOI
- [ ] 若仍处预印本阶段，文首已标注「预印本，非最终版」
- [ ] 所有数字来自最终版；预印本与最终版不一致处已逐条列出并采用最终版
- [ ] 数据源/额度表述与 `docs/sources.md` 的 2026-12 核实版本一致，超时已重查

## B. 包名、版本号、易混对象（高频错误区）

- [ ] 区分 `fTetWild`（C++ 库）与 `pytetwild`（Python 包），未混用
- [ ] 区分 `pytetwild` 与 `py tetwild` 等拼写变体
- [ ] 所有第三方库名拼写与 PyPI / 官方文档一致
- [ ] 所有版本号精确（`==`），已核实该版本存在
- [ ] 工具/算法名大小写正确（如 GeoRef、OCCT、GroundLink）
- [ ] 函数签名参数顺序与代码一致（如 `apply(c, d)` 不是 `apply(M, t)`）

## C. 公式与推导

- [ ] 页面没有外部 CDN 请求（浏览器 Network 只应有本站资源）
- [ ] 每个符号在符号表中有定义
- [ ] 逆变换/正变换方向正确，已用纸笔或代码验证
- [ ] 合成数据真值由逆变换生成，不存在参数恢复假阳性
- [ ] 矩阵乘法顺序、转置、求逆位置无误

## D. 精度与噪声（硬边界）

- [ ] 明确声明输入噪声水平（RTK ±1–2cm / 合成无噪声 / 其他）
- [ ] 区分「算法残差」与「控制点噪声」，未混为一谈
- [ ] 未在无 RTK 级控制点的情况下宣称 <5cm 残差
- [ ] ±4cm 噪声场景下已如实说明残差退化为噪声水平
- [ ] 任何精度比较都在相同噪声条件下进行

## E. 代码与实跑

- [ ] L0 零依赖最小复现 `python repro_minimal.py` 跑通
- [ ] L1 `pytest tests/ -q` 全部通过
- [ ] `_verification.md` 有干净环境实跑记录（命令 + 输出摘要）
- [ ] Colab notebook 可点开且可运行，权限为「任何人可查看」
- [ ] 所有 badge 点击可达，无死链
- [ ] LICENSE 文件存在且许可证声明一致

## F. 图片与授权

- [ ] 论文原图已标注来源与授权状态
- [ ] 自绘图确为自绘，未误标
- [ ] GIF 标注「my reproduction」
- [ ] `figures/README.md` 记录所有图片来源

## G. 分发与引流

- [ ] 长文首发 URL 稳定且可访问
- [ ] 四个平台物料齐全，形态符合平台习惯
- [ ] 所有引流链接 UTM 参数正确
- [ ] 英文短推已 @ 原作者
- [ ] Newsletter 订阅框话术统一
- [ ] 未触及分发 SOP 第 4 节红线

## H. 匿名与合规

- [ ] 匿名内容层未暴露真实身份、收款主体、Play Console 信息
- [ ] 代码仓库 commit 作者邮箱非真实身份邮箱
- [ ] 未使用可能泄露身份的头像/昵称变体
- [ ] 转载授权与许可证声明清晰
- [ ] 云端工具（Gemini Notebook / Colab / Copilot / MinerU 在线）账号与匿名代号隔离
- [ ] 未公开/涉密稿件未上传在线解析服务（走本地部署）
- [ ] 付费包不含第三方受限代码（见 `docs/toolchain.md` 第 0 节）；3DGS 类非商业许可代码未进 Pro 包
- [ ] 若 dsh 参与生成，`paper_uid`、`artifact_hash`、`evidence_snapshot` 已由门禁脚本校验，未采信模型文本描述
- [ ] 付费包素材 SPDX 非 `NOASSERTION`，且非 NC / research-only；自定义非商业许可按 `LicenseRef-*` 处理并阻断商业化打包
- [ ] 文中所有「免费额度」表述与 `docs/toolchain.md` 一致，未把付费功能写成免费：Excalidraw AI 10 次/天、PDF 导出需 Plus、Colab T4 不保证
- [ ] 若额度信息距核实日（2026-12）超过 3 个月，已重查

## I. 最终门禁

- [ ] `dshpaper check --topic examples/<topic>` 退出码 0
- [ ] `gates_log` 中针对本文的 `blocked` / `error` 已清零，或有书面豁免记录
- [ ] 全文通读一遍，无错别字与病句
- [ ] 让一个不了解该领域的人读第 1 段，确认能看懂

---

**签署**：检查人 ______  日期 ______  结论 □ 通过 □ 不通过（原因 ______）
