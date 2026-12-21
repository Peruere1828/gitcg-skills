# hy4 配对分析（参考臂：`plain`）

| 臂 | n | 3★ | 3★率 | Wilson 95% | 平均星 | 回合 | cost总($) | $/局 | 秒/局 | llm秒/局 | llm调用/局 | plan调用/局 | llm错误 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| plain | 72 | 43 | 0.597 | [0.482, 0.703] | 2.333 | 4.60 | 0.3779 | 0.0052 | 62.6 | 61.1 | 22.6 | 0.00 | 0 |
| round_plan | 72 | 52 | 0.722 | [0.610, 0.812] | 2.500 | 4.49 | 0.4526 | 0.0063 | 69.5 | 68.1 | 21.7 | 0.00 | 0 |
| plan_low | 72 | 54 | 0.750 | [0.639, 0.836] | 2.611 | 4.29 | 1.0340 | 0.0144 | 242.2 | 69.8 | 22.2 | 5.24 | 0 |
| plan_low_empty | 72 | 38 | 0.528 | [0.414, 0.639] | 2.361 | 4.61 | 1.0358 | 0.0144 | 255.7 | 69.7 | 22.5 | 5.58 | 0 |
| empty | 72 | 39 | 0.542 | [0.427, 0.652] | 2.278 | 4.64 | 0.4175 | 0.0058 | 63.0 | 61.5 | 22.3 | 0.00 | 0 |

## 数据清洗

| 臂 | 原始行 | error | truncated | 无效合计 | 非共同键剔除 | 配对后 n |
|---|---:|---:|---:|---:|---:|---:|
| plain | 144 | 0 | 0 | 0 | 72 | 72 |
| round_plan | 144 | 0 | 0 | 0 | 72 | 72 |
| plan_low | 72 | 0 | 0 | 0 | 0 | 72 |
| plan_low_empty | 72 | 0 | 0 | 0 | 0 | 72 |
| empty | 144 | 0 | 0 | 0 | 72 | 72 |

## 模型与 provider

- `plain`: model=hy4-flash; provider=opencode_go
- `round_plan`: model=hy4-flash; provider=opencode_go
- `plan_low`: model=hy4-flash; provider=opencode_go
- `plan_low_empty`: model=hy4-flash; provider=opencode_go
- `empty`: model=hy4-flash; provider=opencode_go

## 配对比较

A→B：Δ 与 stage-cluster 95% CI 为 B−A；d10 = A 胜 B 负；d01 = B 胜 A 负；p(单侧) 检验 H1: B > A。

| A→B | n | A胜 | B胜 | Δ | d10 | d01 | p(单侧) | p(双侧) | stage-cluster 95% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| plain→round_plan | 72 | 43 | 52 | +12.5pp | 2 | 11 | 0.0112 | 0.0225 | [+4.2, +22.2]pp |
| plain→plan_low | 72 | 43 | 54 | +15.3pp | 4 | 15 | 0.0096 | 0.0192 | [+2.8, +30.6]pp |
| round_plan→plan_low | 72 | 52 | 54 | +2.8pp | 5 | 7 | 0.3872 | 0.7744 | [-4.2, +11.1]pp |
| plan_low→plan_low_empty | 72 | 54 | 38 | -22.2pp | 22 | 6 | 0.9995 | 0.0037 | [-37.5, -9.7]pp |
| plain→empty | 72 | 43 | 39 | -5.6pp | 12 | 8 | 0.8684 | 0.5034 | [-18.1, +8.3]pp |
| empty→plan_low_empty | 72 | 39 | 38 | -1.4pp | 11 | 10 | 0.6682 | 1.0000 | [-15.3, +12.5]pp |

## 逐关 3★ 数

| 关 | n | plain | round_plan | plan_low | plan_low_empty | empty |
|---|---|---|---|---|---|---|
| chefmao | 6 | 1 | 1 | 2 | 1 | 0 |
| timaeus | 6 | 1 | 4 | 6 | 1 | 4 |
| blanche | 6 | 2 | 3 | 2 | 2 | 0 |
| wagner | 6 | 2 | 2 | 2 | 3 | 1 |
| marjorie | 6 | 3 | 4 | 5 | 3 | 2 |
| timmie | 6 | 3 | 3 | 3 | 3 | 3 |
| liusu | 6 | 4 | 6 | 6 | 5 | 6 |
| irontonguetian | 6 | 5 | 6 | 6 | 5 | 6 |
| lan | 6 | 5 | 6 | 6 | 5 | 4 |
| shitou | 6 | 5 | 6 | 5 | 3 | 4 |
| buyun | 6 | 6 | 6 | 6 | 3 | 5 |
| uncletian | 6 | 6 | 5 | 5 | 4 | 4 |

总计：5 臂，360 局，cost=$3.3178，time=49896.4s（llm 23773.6s），llm_calls=8011，plan_calls=779，llm_errors=0。
