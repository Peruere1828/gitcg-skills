# 入库门禁 — dyn_v4_v6_vs_v8

- 库：`data/skills/dyn_v4`；基线 v6 → 候选 v8
- 种子：6, 7, 8, 9, 10（16 关，80/80 对有效）
- 规则：`docs/EVAL_PROTOCOL.md` §4 —— 按关配对，`CI_low > 0` 才采纳；网格必须完整。
- **结论：拒绝**（CI_low=-0.1384 is not > 0）

## 版本差异

- 新增 1 条，改写 17 条，删除 0 条
  - 改写 `1_marjorie`（description, conditions）
  - 改写 `1_timaeus`（description, conditions）
  - 改写 `2_timmie`（description, conditions）
  - 改写 `5_4_1_marjorie`（description, conditions）
  - 改写 `8_6_chefmao`（description, conditions）
  - 改写 `buyun_geo_reaction_two_hits_buyun`（description, conditions）
  - 改写 `r1_0_wagner`（description）
  - 改写 `r1_r2_timmie`（description）
  - 改写 `skill_blanche`（description, conditions）
  - 改写 `skill_blanche_2`（description, conditions）
  - 改写 `skill_chefmao`（description, conditions）
  - 改写 `skill_liusu`（description, conditions）
  - 改写 `skill_liusu_2`（description, conditions）
  - 改写 `skill_shitou`（description）
  - 改写 `skill_shitou_2`（description, conditions）
  - 改写 `skill_timaeus`（description, conditions）
  - 改写 `skill_wagner_2`（description, conditions）
  - 新增 `buyun_food_shield_before_cryo_burst_buyun_buyun`

## 三星率门禁

| 关 | n | v6 | v8 | Δ |
|---|---|---|---|---|
| chefmao | 5 | 0.400 | 0.000 | -0.400 |
| blanche | 5 | 0.600 | 0.400 | -0.200 |
| ellin | 5 | 0.800 | 0.600 | -0.200 |
| lan | 5 | 0.600 | 0.400 | -0.200 |
| swan | 5 | 0.800 | 0.600 | -0.200 |
| irontonguetian | 5 | 0.800 | 0.800 | +0.000 |
| jifang | 5 | 0.800 | 0.800 | +0.000 |
| liusu | 5 | 1.000 | 1.000 | +0.000 |
| marjorie | 5 | 0.600 | 0.600 | +0.000 |
| patton | 5 | 1.000 | 1.000 | +0.000 |
| shitou | 5 | 0.400 | 0.400 | +0.000 |
| timmie | 5 | 0.200 | 0.200 | +0.000 |
| uncletian | 5 | 0.800 | 0.800 | +0.000 |
| wagner | 5 | 0.600 | 0.600 | +0.000 |
| timaeus | 5 | 0.600 | 1.000 | +0.400 |
| buyun | 5 | 0.400 | 1.000 | +0.600 |
| **均值** | 80 | | | **-0.013** |

95% CI [-0.1384, +0.1134]，采纳条件 `CI_low > 0` → 不满足；两臂丢弃 0 个非共享对。

## 回合门禁（仅诊断，不单独否决）

仅两侧都三星的 41/80 对可比；Δ(rounds_b − rounds_a) = 0.1107，CI [-0.1859, 0.4073]。无条件均值 A=4.425 B=4.425。

## 运行

| 臂 | 组 | 库 | loadout | 行数 | 日志 |
|---|---|---|---|---|---|
| a | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v8/libs/v6` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v8/loadouts/a` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v8/rows/a.jsonl (80 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v8/logs/a.log` |
| b | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v8/libs/v8` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v8/loadouts/b` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v8/rows/b.jsonl (80 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v8/logs/b.log` |

## 复现

```sh
python -m scripts.skill_gate --library data/skills/dyn_v4 \
    --base-version 6 --candidate-version 8 \
    --seeds 6,7,8,9,10 --workers 2
```

候选被拒绝，`library.json` 已回滚到 v6；v8 仍保留在 `history/`。

