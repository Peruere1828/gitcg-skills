# 入库门禁 — p0a_val

- 库：`data/skills/dyn_v4`；基线 v6 → 候选 v12
- 种子：241, 242, 243, 244, 245, 246, 247, 248, 249, 250, 251, 252, 253, 254, 255, 256, 257, 258, 259, 260（1 关，20/20 对有效）
- 规则：`docs/EVAL_PROTOCOL.md` §4 —— 按关配对，`CI_low > 0` 才采纳；网格必须完整。
- **结论：拒绝**（only 1 stage(s); the t interval needs >= 2; CI_low=-inf is not > 0）

## 版本差异

- 新增 0 条，改写 2 条，删除 0 条
  - 改写 `7_lan`（description, conditions）
  - 改写 `skill_lan`（description, conditions）

## 三星率门禁

| 关 | n | v6 | v12 | Δ |
|---|---|---|---|---|
| lan | 20 | 0.600 | 0.900 | +0.300 |
| **均值** | 20 | | | **+0.300** |

95% CI [-inf, +inf]，采纳条件 `CI_low > 0` → 不满足；两臂丢弃 0 个非共享对。

## 回合门禁（仅诊断，不单独否决）

仅两侧都三星的 11/20 对可比；Δ(rounds_b − rounds_a) = -0.2727，CI [None, None]。无条件均值 A=5.1 B=4.4。

## 运行

| 臂 | 组 | 库 | loadout | 行数 | 日志 |
|---|---|---|---|---|---|
| a | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_val/libs/v6` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_val/loadouts/a` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_val/rows/a.jsonl (20 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_val/logs/a.log` |
| b | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_val/libs/v12` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_val/loadouts/b` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_val/rows/b.jsonl (20 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0a_val/logs/b.log` |

## 复现

```sh
python -m scripts.skill_gate --library data/skills/dyn_v4 \
    --base-version 6 --candidate-version 12 \
    --seeds 241,242,243,244,245,246,247,248,249,250,251,252,253,254,255,256,257,258,259,260 --workers 2
```

