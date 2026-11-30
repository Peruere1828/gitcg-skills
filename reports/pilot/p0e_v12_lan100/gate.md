# 入库门禁 — p0e_v12_lan100

- 库：`data/skills/dyn_v4`；基线 v6 → 候选 v12
- 种子：331, 332, 333, 334, 335, 336, 337, 338, 339, 340, 341, 342, 343, 344, 345, 346, 347, 348, 349, 350, 351, 352, 353, 354, 355, 356, 357, 358, 359, 360, 361, 362, 363, 364, 365, 366, 367, 368, 369, 370, 371, 372, 373, 374, 375, 376, 377, 378, 379, 380, 381, 382, 383, 384, 385, 386, 387, 388, 389, 390, 391, 392, 393, 394, 395, 396, 397, 398, 399, 400, 401, 402, 403, 404, 405, 406, 407, 408, 409, 410, 411, 412, 413, 414, 415, 416, 417, 418, 419, 420, 421, 422, 423, 424, 425, 426, 427, 428, 429, 430（1 关，100/100 对有效）
- 规则：`docs/EVAL_PROTOCOL.md` §4 —— 按关配对，`CI_low > 0` 才采纳；网格必须完整。
- **结论：拒绝**（only 1 stage(s); the t interval needs >= 2; CI_low=-inf is not > 0）

## 版本差异

- 新增 0 条，改写 2 条，删除 0 条
  - 改写 `7_lan`（description, conditions）
  - 改写 `skill_lan`（description, conditions）

## 三星率门禁

| 关 | n | v6 | v12 | Δ |
|---|---|---|---|---|
| lan | 100 | 0.760 | 0.820 | +0.060 |
| **均值** | 100 | | | **+0.060** |

95% CI [-inf, +inf]，采纳条件 `CI_low > 0` → 不满足；两臂丢弃 0 个非共享对。

## 回合门禁（仅诊断，不单独否决）

仅两侧都三星的 68/100 对可比；Δ(rounds_b − rounds_a) = -0.3088，CI [None, None]。无条件均值 A=4.72 B=4.35。

## 运行

| 臂 | 组 | 库 | loadout | 行数 | 日志 |
|---|---|---|---|---|---|
| a | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0e_v12_lan100/libs/v6` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0e_v12_lan100/loadouts/a` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/p0e_v12_lan100/rows/a.jsonl (100 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0e_v12_lan100/logs/a.log` |
| b | dynamic | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0e_v12_lan100/libs/v12` | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0e_v12_lan100/loadouts/b` | /home/ubuntuaaa/projects/gitcg-skills/data/gate/p0e_v12_lan100/rows/b.jsonl (100 rows) | `/home/ubuntuaaa/projects/gitcg-skills/data/gate/p0e_v12_lan100/logs/b.log` |

## 复现

```sh
python -m scripts.skill_gate --library data/skills/dyn_v4 \
    --base-version 6 --candidate-version 12 \
    --seeds 331,332,333,334,335,336,337,338,339,340,341,342,343,344,345,346,347,348,349,350,351,352,353,354,355,356,357,358,359,360,361,362,363,364,365,366,367,368,369,370,371,372,373,374,375,376,377,378,379,380,381,382,383,384,385,386,387,388,389,390,391,392,393,394,395,396,397,398,399,400,401,402,403,404,405,406,407,408,409,410,411,412,413,414,415,416,417,418,419,420,421,422,423,424,425,426,427,428,429,430 --workers 2
```

