# 入库门禁 — p0a_eval

- 库：`data/skills/dyn_v4`；基线 v6 → 候选 v12
- 种子：261, 262, 263, 264, 265, 266, 267, 268, 269, 270, 271, 272, 273, 274, 275, 276, 277, 278, 279, 280（1 关，20/20 对有效）
- 规则：`docs/EVAL_PROTOCOL.md` §4 —— 按关配对，`CI_low > 0` 才采纳；网格必须完整。
- **结论：拒绝**（only 1 stage(s); the t interval needs >= 2; CI_low=-inf is not > 0）

## 版本差异

- 新增 0 条，改写 2 条，删除 0 条
  - 改写 `7_lan`（description, conditions）
  - 改写 `skill_lan`（description, conditions）

## 三星率门禁

| 关 | n | v6 | v12 | Δ |
|---|---|---|---|---|
| lan | 20 | 0.650 | 0.950 | +0.300 |
| **均值** | 20 | | | **+0.300** |

95% CI [-inf, +inf]，采纳条件 `CI_low > 0` → 不满足；两臂丢弃 0 个非共享对。

## 回合门禁（仅诊断，不单独否决）

仅两侧都三星的 13/20 对可比；Δ(rounds_b − rounds_a) = -0.3077，CI [None, None]。无条件均值 A=5.05 B=4.2。

## 运行

| 臂 | 组 | 库 | loadout | 行数 | 日志 |
|---|---|---|---|---|---|
| a | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_eval/libs/v6` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_eval/loadouts/a` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_eval/rows/a.jsonl (20 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_eval/logs/a.log` |
| b | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_eval/libs/v12` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_eval/loadouts/b` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_eval/rows/b.jsonl (20 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_eval/logs/b.log` |

## 复现

```sh
python -m scripts.skill_gate --library data/skills/dyn_v4 \
    --base-version 6 --candidate-version 12 \
    --seeds 261,262,263,264,265,266,267,268,269,270,271,272,273,274,275,276,277,278,279,280 --workers 2
```

