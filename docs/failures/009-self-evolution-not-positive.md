# 009 — 自进化作为一般结论不是正面结果

- status: negative（2026-12-09）
- 证据：`reports/self_evolution_verdict_20261209.md`；Qoder `effort=none`，
  16 关 × seeds 201–212（192 局/臂），`llm_empty` vs `dynamic` v6；主指标 `three_star`。
- 先验：DeepSeek v13（seeds 1–10，n=160）`dynamic` v6 比 `llm_empty` 高 +10.6pp
  （p=0.0030），有 stage_specific 的 12 关 +15.0pp（p=0.0015）。

## 现象

| provider | `llm_empty` | `dynamic` v6 | Δ | p | 有 stage_specific 的关 |
|---|---:|---:|---:|---:|---:|
| DeepSeek v13 | 103/160 | 120/160 | +10.6pp | 0.0030 | +15.0pp |
| Qoder 2026-12-09 | 118/192 | 121/192 | **+1.6pp** | **0.392/0.784** | **+0.7pp**（p=1.0） |
| Qoder placebo 96 对 | 44/96 | 46/96 | +2.1pp | 0.74（vs placebo） | 错配文本 43/96 |
| Qoder `effort=low` 8 对 | 8/8 | 8/8 | 0 | — | 无 headroom |

- Qoder 分关正负相抵：`timmie +6`、`liusu +3`、`lan +2` vs `marjorie −5`、
  `chefmao −3`、`timaeus −2`、`wagner −2`。
- Qoder 行引用 stage_specific 308 次、strategy 540 次：文本被读，但没有边际收益。
- 11 个 Qoder 自进化包 0 采纳；最佳 +10pp（50 seeds）在 100 seeds 上 +1pp，
  同一 40 seeds 重跑 candidate 12/40→7/40。

## 为什么失败

1. **provider × 文本交互**：DeepSeek 上的收益不迁移到 Qoder；Qoder 的空库已经
   61.5%，目标画像不同（保命 70% vs 56%，速度 70% vs 79%）。
2. **候选质量**：长文本原地改写（160–661 字符，与旧文本重叠 0.05–0.21），
   没有逐条证据；替换会丢掉旧文本的有效分支（v7 −8.75pp 是实证）。
3. **门禁功效**：50 seeds 对 +10pp 的功效约 0.2；最佳候选扩到 100 seeds 后信号消失。
4. **Qoder 无 temperature**：同 seed 3★ 翻转约 25%；seed 配对不锁轨迹。
5. **天花板**：同一 v6 库在 chefmao `effort=low` 已 47/50，强推理下没有 headroom。

## 影响面

- 不能再用“DeepSeek 上 +10.6pp / 有技能关 +15pp”作为自进化有效的证据；
  它只在 DeepSeek 上成立。
- `data/skills/dyn_v4` 保持 `current=6`；没有任何候选被采纳；真实库未变。
- 任何跨 provider 的库迁移/比较都必须重新验证；Qoder run 只能与 Qoder 配对。

## 重开条件

1. **按 provider 分别建库、分别验证**，不把 DeepSeek 的库直接迁移到 Qoder。
2. **逐技能增量门禁**：每条候选单独配对，`CI_low > 0` 才写入；每臂 ≥100–250 seeds，
   预注册 + Holm；不再整包长文本改写。
3. 只对仍有 headroom 的关进化（Qoder 上 `timmie`/`liusu`/`lan`/`shitou`/
   `uncletian`/`buyun` 仍有空间）；已近饱和的 `marjorie`/`wagner`/`jifang`/`patton`
   不做整库改写。
4. 或者把目标改成“用 `effort=none` 逼近 `effort=low` 的分数”，并单独核算成本。
