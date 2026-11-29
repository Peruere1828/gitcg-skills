# 入库门禁 — dyn_v4_v6_vs_v9

- 库：`data/skills/dyn_v4`；基线 v6 → 候选 v9
- 种子：6, 7, 8, 9, 10（16 关，80/80 对有效）
- 规则：`docs/EVAL_PROTOCOL.md` §4 —— 按关配对，`CI_low > 0` 才采纳；网格必须完整。
- **结论：拒绝**（CI_low=-0.1774 is not > 0）

## 版本差异

- 新增 3 条，改写 21 条，删除 0 条
  - 改写 `1_marjorie`（description, conditions）
  - 改写 `1_timaeus`（description, conditions）
  - 改写 `2_timmie`（description, conditions）
  - 改写 `5_4_1_marjorie`（description, conditions）
  - 改写 `5_irontonguetian`（description）
  - 改写 `7_lan`（description）
  - 改写 `buyun_five_round_all_in_tempo_buyun`（description, conditions）
  - 改写 `buyun_geo_reaction_two_hits_buyun`（description, conditions）
  - 改写 `r1_blanche`（description, conditions）
  - 改写 `r1_r2_timmie`（description, conditions）
  - 改写 `skill_blanche`（description, conditions）
  - 改写 `skill_chefmao`（description, conditions）
  - 改写 `skill_irontonguetian`（description, conditions）
  - 改写 `skill_liusu`（description, conditions）
  - 改写 `skill_liusu_2`（description, conditions）
  - 改写 `skill_shitou`（description）
  - 改写 `skill_shitou_2`（description, conditions）
  - 改写 `skill_timaeus`（description）
  - 改写 `skill_uncletian`（description, conditions）
  - 改写 `skill_uncletian_2`（description, conditions）
  - 改写 `skill_wagner_2`（description, conditions）
  - 新增 `2_wagner`
  - 新增 `3_lan`
  - 新增 `chefmao_pick_collei_after_keqing_down_chefmao`

## 三星率门禁

| 关 | n | v6 | v9 | Δ |
|---|---|---|---|---|
| shitou | 5 | 0.800 | 0.400 | -0.400 |
| timaeus | 5 | 1.000 | 0.600 | -0.400 |
| timmie | 5 | 0.400 | 0.000 | -0.400 |
| blanche | 5 | 0.400 | 0.200 | -0.200 |
| ellin | 5 | 0.800 | 0.600 | -0.200 |
| chefmao | 5 | 0.400 | 0.400 | +0.000 |
| irontonguetian | 5 | 0.800 | 0.800 | +0.000 |
| jifang | 5 | 0.800 | 0.800 | +0.000 |
| lan | 5 | 0.600 | 0.600 | +0.000 |
| liusu | 5 | 1.000 | 1.000 | +0.000 |
| marjorie | 5 | 0.800 | 0.800 | +0.000 |
| patton | 5 | 1.000 | 1.000 | +0.000 |
| swan | 5 | 0.800 | 0.800 | +0.000 |
| wagner | 5 | 0.600 | 0.600 | +0.000 |
| uncletian | 5 | 0.600 | 0.800 | +0.200 |
| buyun | 5 | 0.600 | 1.000 | +0.400 |
| **均值** | 80 | | | **-0.062** |

95% CI [-0.1774, +0.0524]，采纳条件 `CI_low > 0` → 不满足；两臂丢弃 0 个非共享对。

## 回合门禁（仅诊断，不单独否决）

仅两侧都三星的 47/80 对可比；Δ(rounds_b − rounds_a) = 0.0311，CI [-0.2048, 0.267]。无条件均值 A=4.2875 B=4.4。

## 运行

| 臂 | 组 | 库 | loadout | 行数 | 日志 |
|---|---|---|---|---|---|
| a | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v9/libs/v6` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v9/loadouts/a` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v9/rows/a.jsonl (80 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v9/logs/a.log` |
| b | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v9/libs/v9` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v9/loadouts/b` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v9/rows/b.jsonl (80 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v9/logs/b.log` |

## 复现

```sh
python -m scripts.skill_gate --library data/skills/dyn_v4 \
    --base-version 6 --candidate-version 9 \
    --seeds 6,7,8,9,10 --workers 2
```

候选被拒绝，`library.json` 已回滚到 v6；v9 仍保留在 `history/`。

