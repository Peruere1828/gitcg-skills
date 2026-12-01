# 008 — Qoder 小规模自进化包：一轮有害、一轮未确认

- status: open（2026-12-03 实测；真实库未动，`current=6`）
- 证据：`data/qoder/evolution/`（训练行、copy library v12、package gate 报告；gitignored）；
  报告 [`../reports/qoder_evolution_smoke_20261203.md`](../reports/qoder_evolution_smoke_20261203.md)。
- 口径：Qoder `DeepSeek-Flash`，对局 `effort=none`、抽取 `effort=high`、8 workers；
  训练 seeds 11–15（R1）/16–20（R2），评测 seeds 21–40（R1/R2 20 seeds）、41–80（R2 40 seeds）。

## 现象

两轮都把 `data/skills/dyn_v4` 复制到 `data/qoder/evolution/lib*`，只对 `blanche`/`chefmao`
抽取并做逐包精确 McNemar：

| 轮 | 关 | 训练 3★ | 评测 seeds | base | candidate | Δ | 单侧 p | 结论 |
|---|---|---|---|---|---|---|---|---|
| R1 | blanche | 1/5 | 21–40（20） | 6/20 | 7/20 | +0.05 | 0.500 | 拒绝 |
| R1 | chefmao | 2/5 | 21–40（20） | 7/20 | 1/20 | **−0.30** | 0.996 | 拒绝（方向为负） |
| R2 | blanche | 2/5 | 41–60（20） | 5/20 | 6/20 | +0.05 | 0.500 | 拒绝 |
| R2 | chefmao | 1/5 | 41–60（20） | 1/20 | 5/20 | **+0.20** | 0.109 | 拒绝 |
| R2 | chefmao | 1/5 | 41–80（40） | 7/40 | 12/40 | **+0.125** | 0.113 | 拒绝 |

R2 chefmao 的 +20pp 在扩到 40 seeds 后缩到 +12.5pp；d10=3、d01=8，
近似 95% CI ≈ [−0.03, +0.28]，仍跨 0。

## 为什么失败

- 训练块只有 5 seeds/关，抽取看到的是「这一小撮失败」，候选很容易过拟合具体 seed 的线路。
- Qoder 没有 `temperature`，同一 seed 的决策会变；20 seeds 的 +20pp 既可能是噪声，
  也可能是小样本选择偏差（与 `failures/007` 同型）。
- 每关只做 20–40 seeds 的精确检验；+12.5pp 在 40 seeds 下 p≈0.11，确认不了。
- Qoder 抽取的候选文本偏长（R2 chefmao 322/369 字符），且同关出现重复 `skill_id`
  （代码自动改名 `_2`）；这些会让注入 prompt 拥挤，但不改变「效应不显著」的结论。

## 影响

- 两轮 0 个包被采纳；真实 `data/skills/dyn_v4` 的 `library.json`、`admission.json`、
  `history/*` 哈希逐一未变，`current=6`；`reports/loadouts` 也没有改动。
- 实验只写 `data/qoder/evolution/` 与 `data/gate/`（gitignored）。
- 不能把 R2 chefmao 的 +12.5pp 写成结论；它只是「值得用更大样本重开」的信号。

## 2026-12-03 v2 修复

Qoder 管线已改成两阶段（explore → propose）+ schema 校验：
`tools/qoder/schema.mjs` 拒绝重复 `skill_id`、>300 字符、跨关/跨层 `replaces`、
错误 stage pin、无 trace/decision 子串的 evidence quote；`tools/qoder/test-schema.mjs`
8/8。v2 smoke（timmie 2 局）validation ok，explore+propose 约 90 s / 5.4 credits。

结构化抽取路径也已接同一套 Python 校验（`skillloop/proposal.py`）：
重复 `skill_id` 直接拒绝（不再自动改名 `_2`）、>300 字符整条拒绝、非法/跨关
`replaces` 清空并记 `bad_replaces`（无重试循环时保留候选文本）；
`tests/test_skill_extract.py` 新增 322/369 字符、重复 id、跨关/跨层 replaces 的 fixture。
真实 Qoder 小抽取（timmie 2 局）2 条候选、0 rejected、0 errors、4.09 credits；name 24/30 字符、desc 198/146 字符、replaces 均为同关 stage_specific。
本失败条目的**小样本效应**部分仍 open（R2 chefmao +12.5pp/40 seeds p=0.113）。

## 重开条件

1. 训练块 ≥20 seeds/关，评测包 ≥100 seeds（两臂 200 局），预注册并做 Holm；
2. 候选只允许同关、同层 `replaces`；`skill_id` 唯一、description ≤300 字符；
3. 先修正抽取 prompt 的重复 id / 长度约束，并用同一批 rows 做 A/B 比较候选文本；
4. 任何接受都必须走 `package_gate`/`skill_gate` 的配对证据；Qoder 自评不算。
