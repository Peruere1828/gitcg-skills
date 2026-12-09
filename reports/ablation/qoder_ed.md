# 四臂技能库消融

## 汇总

| 臂 | n | 3★ | 3★率 | Wilson 95% | 平均星 | 目标完成 | 胜 | 阵亡< | 回合 | credits | 引用 stage/strategy |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---|
| llm_empty | 192 | 118 | 0.615 | [0.544, 0.680] | 2.359 | 0.806 | 163 | 42 | 4.59 | 213.2 | 0/0 |
| dynamic | 192 | 121 | 0.630 | [0.560, 0.695] | 2.375 | 0.812 | 160 | 41 | 4.55 | 178.7 | 308/540 |

## 配对检验

| 比较 | n | A→B | Δ | d10 | d01 | McNemar p(单侧) | McNemar p(双侧) | 非配对 Δ | 非配对 p(双侧) | 平均星Δ | 目标完成Δ | 分关 t-CI |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| llm_empty → dynamic | 192 | 118→121 | +0.016 | 25 | 28 | 0.3919 | 0.7838 | +0.016 | 0.7522 | +0.016 | +0.006 | [-0.097, +0.128] |

## 按是否注入 stage_specific 拆分（参照臂：dynamic）

- 有 stage_specific 的关卡（12）：blanche, buyun, chefmao, irontonguetian, lan, liusu, marjorie, shitou, timaeus, timmie, uncletian, wagner
- 无 stage_specific 的关卡（4）：ellin, jifang, patton, swan

| 比较 | 子集 | n | A→B | Δ | d10 | d01 | p(单侧) | p(双侧) |
|---|---|---:|---|---:|---:|---:|---:|---:|
| llm_empty → dynamic | with_stage_specific | 144 | 73→74 | +0.007 | 24 | 25 | 0.5 | 1 |
| llm_empty → dynamic | without_stage_specific | 48 | 45→47 | +0.042 | 1 | 3 | 0.3125 | 0.625 |
