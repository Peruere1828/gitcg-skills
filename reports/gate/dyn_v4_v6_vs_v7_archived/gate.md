# 入库门禁 — dyn_v4_v6_vs_v7_archived

- 库：`data/skills/dyn_v4`；基线 v6 → 候选 v7
- 种子：6, 7, 8, 9, 10（16 关，80/80 对有效）
- 规则：`docs/EVAL_PROTOCOL.md` §4 —— 按关配对，`CI_low > 0` 才采纳；网格必须完整。
- **结论：拒绝**（CI_low=-0.1902 is not > 0）

## 版本差异

- 新增 2 条，改写 12 条，删除 0 条
  - 改写 `1_timaeus`（description, conditions）
  - 改写 `2_timmie`（description, conditions）
  - 改写 `8_6_chefmao`（description, conditions）
  - 改写 `r1_blanche`（description, conditions）
  - 改写 `r1_r2_timmie`（description, conditions）
  - 改写 `skill_blanche`（description, conditions）
  - 改写 `skill_chefmao`（description, conditions）
  - 改写 `skill_shitou`（description）
  - 改写 `skill_timaeus`（description, conditions）
  - 改写 `skill_uncletian`（description, conditions）
  - 改写 `skill_uncletian_2`（description, conditions）
  - 改写 `skill_wagner_2`（description, conditions）
  - 新增 `4_wagner`
  - 新增 `r2_shitou`

## 三星率门禁

| 关 | n | v6 | v7 | Δ |
|---|---|---|---|---|
| timmie | 5 | 0.600 | 0.200 | -0.400 |
| uncletian | 5 | 1.000 | 0.600 | -0.400 |
| wagner | 5 | 1.000 | 0.600 | -0.400 |
| blanche | 5 | 0.400 | 0.200 | -0.200 |
| chefmao | 5 | 0.400 | 0.200 | -0.200 |
| liusu | 5 | 1.000 | 0.800 | -0.200 |
| buyun | 5 | 0.800 | 0.800 | +0.000 |
| irontonguetian | 5 | 0.800 | 0.800 | +0.000 |
| jifang | 5 | 0.800 | 0.800 | +0.000 |
| marjorie | 5 | 0.600 | 0.600 | +0.000 |
| patton | 5 | 1.000 | 1.000 | +0.000 |
| shitou | 5 | 0.600 | 0.600 | +0.000 |
| swan | 5 | 0.800 | 0.800 | +0.000 |
| timaeus | 5 | 0.600 | 0.600 | +0.000 |
| ellin | 5 | 0.800 | 1.000 | +0.200 |
| lan | 5 | 0.400 | 0.600 | +0.200 |
| **均值** | 80 | | | **-0.087** |

95% CI [-0.1902, +0.0152]，采纳条件 `CI_low > 0` → 不满足；两臂丢弃 0 个非共享对。

## 回合门禁（仅诊断，不单独否决）

仅两侧都三星的 46/80 对可比；Δ(rounds_b − rounds_a) = -0.0448，CI [-0.2282, 0.1387]。无条件均值 A=4.3625 B=4.4。

## 运行

| 臂 | 组 | 库 | loadout | 行数 | 日志 |
|---|---|---|---|---|---|
| a | dynamic | `archived` | `None` | data/runs/v13_dynamic_v6_s6_10.jsonl (80 rows) | `None` |
| b | dynamic | `archived` | `None` | data/runs/v13_dynamic_v7_s6_10.jsonl (80 rows) | `None` |

## 复现

```sh
python -m scripts.skill_gate --library data/skills/dyn_v4 \
    --base-version 6 --candidate-version 7 \
    --seeds 6,7,8,9,10 --workers 2
```

候选被拒绝，`library.json` 已回滚到 v6；v7 仍保留在 `history/`。

