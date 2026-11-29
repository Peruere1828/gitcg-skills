# 入库门禁 — dyn_v4_v6_vs_v11

- 库：`data/skills/dyn_v4`；基线 v6 → 候选 v11
- 种子：6, 7, 8, 9, 10（16 关，80/80 对有效）
- 规则：`docs/EVAL_PROTOCOL.md` §4 —— 按关配对，`CI_low > 0` 才采纳；网格必须完整。
- **结论：拒绝**（CI_low=-0.1405 is not > 0）

## 版本差异

- 新增 0 条，改写 8 条，删除 0 条
  - 改写 `1_marjorie`（description, conditions）
  - 改写 `1_timaeus`（description, conditions）
  - 改写 `5_4_1_marjorie`（description, conditions）
  - 改写 `buyun_cryo_shield_geo_strip_and_burst_buyun`（description）
  - 改写 `buyun_geo_reaction_two_hits_buyun`（description, conditions）
  - 改写 `skill_chefmao`（description, conditions）
  - 改写 `skill_chefmao_2`（description, conditions）
  - 改写 `skill_timaeus`（description, conditions）

## 三星率门禁

| 关 | n | v6 | v11 | Δ |
|---|---|---|---|---|
| marjorie | 5 | 0.800 | 0.000 | -0.800 |
| shitou | 5 | 0.600 | 0.200 | -0.400 |
| buyun | 5 | 0.800 | 0.600 | -0.200 |
| irontonguetian | 5 | 0.800 | 0.800 | +0.000 |
| liusu | 5 | 0.800 | 0.800 | +0.000 |
| patton | 5 | 1.000 | 1.000 | +0.000 |
| timaeus | 5 | 0.800 | 0.800 | +0.000 |
| uncletian | 5 | 0.800 | 0.800 | +0.000 |
| wagner | 5 | 0.600 | 0.600 | +0.000 |
| blanche | 5 | 0.600 | 0.800 | +0.200 |
| chefmao | 5 | 0.200 | 0.400 | +0.200 |
| ellin | 5 | 0.800 | 1.000 | +0.200 |
| jifang | 5 | 0.800 | 1.000 | +0.200 |
| swan | 5 | 0.800 | 1.000 | +0.200 |
| timmie | 5 | 0.200 | 0.400 | +0.200 |
| lan | 5 | 0.200 | 0.600 | +0.400 |
| **均值** | 80 | | | **+0.013** |

95% CI [-0.1405, +0.1655]，采纳条件 `CI_low > 0` → 不满足；两臂丢弃 0 个非共享对。

## 回合门禁（仅诊断，不单独否决）

仅两侧都三星的 42/80 对可比；Δ(rounds_b − rounds_a) = 0.1369，CI [-0.131, 0.4048]。无条件均值 A=4.3875 B=4.4625。

## 运行

| 臂 | 组 | 库 | loadout | 行数 | 日志 |
|---|---|---|---|---|---|
| a | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v11/libs/v6` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v11/loadouts/a` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v11/rows/a.jsonl (80 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v11/logs/a.log` |
| b | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v11/libs/v11` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v11/loadouts/b` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v11/rows/b.jsonl (80 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v11/logs/b.log` |

## 复现

```sh
python -m scripts.skill_gate --library data/skills/dyn_v4 \
    --base-version 6 --candidate-version 11 \
    --seeds 6,7,8,9,10 --workers 2
```

候选被拒绝，`library.json` 已回滚到 v6；v11 仍保留在 `history/`。

