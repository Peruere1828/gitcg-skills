# 005 — dynamic 第二轮原地改写把第一轮收益改没了

- status: open（2026-11-25 实测；2026-11-29 由 `scripts/skill_gate.py` 正式判为拒绝并回滚到 v6；仍缺逐技能门禁）
- 证据：`data/runs/v13_dynamic_v6_s6_10.jsonl`（v6，72.5%）vs
  `data/runs/v13_dynamic_v7_s6_10.jsonl`（v7，63.75%），同 stage/seed 配对，n=80。
  v7 相对 v6：12 负 5 胜，净 −7（p=0.14）；v7 与 `llm_empty` 打平（净 +1，p=1.00）。
  详细表见 [`../reports/dynamic_v13_rounds.md`](../reports/dynamic_v13_rounds.md)。

## 现象

| 轮 | 库 | 三星率（6–10） |
|---|---|---|
| round 1 | v6：10 strategy + 30 stage_specific | **72.50%** |
| round 2 | v7：10 strategy + 32 stage_specific | 63.75% |

v6 相对 `static` 是 22 胜 4 负（p=0.0005）；v7 掉回 16 胜 5 负（p=0.027），
掉的正是 v6 涨起来的关：`uncletian 5→3`、`timmie 3→1`、`wagner 5→3`、
`blanche 2→1`、`chefmao 2→1`。

## 为什么失败

- 第二轮抽取的输入是 v6 在 seeds 1–5 的 80 局，而 v6 在那块已经 76.25%，
  失败样本更少、更偏（多数是边缘局），写出来的建议针对性下降。
- 抽取对已有 `stage_specific` 做**原地改写**（12 条）并新增 2 条，没有逐条证据：
  改写直接覆盖第一轮经过样本外验证有效的文本。
- 只有「整库版本文本」没有「逐技能门禁」，所以一条坏改写和一打好改写无法区分；
  最终净效应是 −7 局。
- 与 `004`（手写策略越多越差）同源：**内容更新没有配对证据支撑**。

## 影响面

- `data/skills/dyn_v4` 的 `library.json` 已回滚到 **v6**（`admission.json` 的 `current=6`）；
  v7 保留在 `history/v7.json`，作为负样本。
- 门禁结论见 [`../../reports/gate/dyn_v4_v6_vs_v7_archived/gate.md`](../../reports/gate/dyn_v4_v6_vs_v7_archived/gate.md)：
  n=80 配对，Δ=−0.0875，95% CI [−0.190, +0.015]，`CI_low < 0` → 拒绝。
- 任何引用「dynamic 两轮进化」的结论必须说明第二轮退化，不能只报 v6。

## 重开条件 / 下一步

1. 逐技能门禁：每条候选（新增或改写）在评测块上做配对 A/B，`Δ` 的 CI 下界 > 0 才写入；
   改写必须与「保留旧文本」对照。
2. 训练块扩到 seeds 1–10、评测 11–20，避免第二轮「没有新失败可学」。
3. 在同一批候选上比较「新增」与「改写」两种策略，确认哪种更稳。
