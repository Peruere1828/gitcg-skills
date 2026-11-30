# 逐包门禁 — lan

- 关：`lan`；seeds：20 个；两臂固定 loadout，只比较技能文本
- 单侧 α = 0.025；精确 McNemar（H1 候选更好）

| 臂 | 三星 | 比率 |
|---|---|---|
| base | 12 | 0.600 |
| candidate | 18 | 0.900 |

Δ = +0.3000；不一致对 d10=1（base 赢）、d01=7（候选赢）；
单侧 p = 0.0352，双侧 p = 0.0703；**不采纳**

## 复现

```sh
python -m scripts.package_gate --stage lan --seeds 241,242,243,244,245,246,247,248,249,250,251,252,253,254,255,256,257,258,259,260 --rows-a data/gate/p0a_val/rows/a.jsonl --rows-b data/gate/p0a_val/rows/b.jsonl --out reports/pilot --tag p0a_val_pkgreplay
```

