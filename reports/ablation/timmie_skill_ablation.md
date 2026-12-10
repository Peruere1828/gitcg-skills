# 逐包门禁 — timmie

- 关：`timmie`；seeds：50 个；两臂固定 loadout，只比较技能文本
- 单侧 α = 0.025；精确 McNemar（H1 候选更好）

| 臂 | 三星 | 比率 |
|---|---|---|
| base | 10 | 0.200 |
| candidate | 14 | 0.280 |

Δ = +0.0800；不一致对 d10=7（base 赢）、d01=11（候选赢）；
单侧 p = 0.2403，双侧 p = 0.4807；**不采纳**

## 复现

```sh
python -m scripts.package_gate --stage timmie --seeds 221,222,223,224,225,226,227,228,229,230,231,232,233,234,235,236,237,238,239,240,241,242,243,244,245,246,247,248,249,250,251,252,253,254,255,256,257,258,259,260,261,262,263,264,265,266,267,268,269,270 --base-lib data/skills/dyn_v6_no_timmie --candidate-lib data/skills/dyn_v4 --loadout reports/loadouts/v4 --workers 8 --out reports/pilot --tag timmie_skills
```

