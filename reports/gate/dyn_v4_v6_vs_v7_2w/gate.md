# 入库门禁 — dyn_v4_v6_vs_v7_2w

- 库：`/home/ubuntuaaa/projects/gitcg-skills/data/skills/dyn_v4`；基线 v6 → 候选 v7
- 种子：11, 12（16 关，32/32 对有效）
- 规则：`docs/EVAL_PROTOCOL.md` §4 —— 按关配对，`CI_low > 0` 才采纳；网格必须完整。
- **结论：无效运行（不计入门禁）**（CI_low=+0.0000 is not > 0; no model usage in either arm (0 tokens): the LLM was never reached, so the comparison is not evidence; 1488 LLM client error(s): decisions fell back to the expert, so the arm is not the gated policy）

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
| blanche | 2 | 0.000 | 0.000 | +0.000 |
| buyun | 2 | 0.500 | 0.500 | +0.000 |
| chefmao | 2 | 1.000 | 1.000 | +0.000 |
| ellin | 2 | 0.000 | 0.000 | +0.000 |
| irontonguetian | 2 | 1.000 | 1.000 | +0.000 |
| jifang | 2 | 1.000 | 1.000 | +0.000 |
| lan | 2 | 1.000 | 1.000 | +0.000 |
| liusu | 2 | 1.000 | 1.000 | +0.000 |
| marjorie | 2 | 0.500 | 0.500 | +0.000 |
| patton | 2 | 0.500 | 0.500 | +0.000 |
| shitou | 2 | 0.500 | 0.500 | +0.000 |
| swan | 2 | 1.000 | 1.000 | +0.000 |
| timaeus | 2 | 0.000 | 0.000 | +0.000 |
| timmie | 2 | 1.000 | 1.000 | +0.000 |
| uncletian | 2 | 0.500 | 0.500 | +0.000 |
| wagner | 2 | 0.500 | 0.500 | +0.000 |
| **均值** | 32 | | | **+0.000** |

95% CI [+0.0000, +0.0000]，采纳条件 `CI_low > 0` → 不满足；两臂丢弃 0 个非共享对。

## 回合门禁（仅诊断，不单独否决）

仅两侧都三星的 20/32 对可比；Δ(rounds_b − rounds_a) = 0.0，CI [0.0, 0.0]。无条件均值 A=4.625 B=4.625。

## 运行

| 臂 | 组 | 库 | loadout | 行数 | 日志 |
|---|---|---|---|---|---|
| a | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v7_2w/libs/v6` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v7_2w/loadouts/a` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v7_2w/rows/a.jsonl (32 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v7_2w/logs/a.log` |
| b | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v7_2w/libs/v7` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v7_2w/loadouts/b` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v7_2w/rows/b.jsonl (32 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/dyn_v4_v6_vs_v7_2w/logs/b.log` |

## 复现

```sh
python -m scripts.skill_gate --library /home/ubuntuaaa/projects/gitcg-skills/data/skills/dyn_v4 \
    --base-version 6 --candidate-version 7 \
    --seeds 11,12 --workers 2
```

