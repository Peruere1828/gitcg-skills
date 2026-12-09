# 自进化对七圣召唤（PvE）是正还是负？——四臂技能库消融

- 日期：2026-12-09
- **状态：Qoder 四臂运行中；本文件的“先验证据/设计/迭代轮次”已定稿，第 4 节结果待填。**
- 模型：Qoder `DeepSeek-Flash`，对局 `effort=none`，8 workers，`temperature_control=false`
- 关卡：16 关；seeds 201–212（12 seeds/关，fresh，未用于任何训练/验证）
- 臂：`llm_empty`（无库）、`dynamic`（dyn_v4 v6：3 条学习 stage_specific + 2 条 strategy）、
  `placebo`（同 id/条件/文本总预算，但 stage_specific 的 name+description 跨关交换）、
  `static`（static_v1 v3：5 条手写 strategy）
- 统计：按 (stage, seed) 配对；pooled 精确 McNemar + 按关 Δ 的 t(15) CI；
  另报平均星、目标完成率、Wilson 区间。Qoder 无 temperature，同 seed 不锁轨迹，
  因此同时报非配对两比例检验。

## 1. 问题

自进化（从对局失败中抽取技能 → 入库门禁 → 下一轮）在七圣召唤 PvE 上是否带来可复现的
三星率提升？如果为正，收益来自哪一层、哪些关、哪些目标；如果为负，负在候选生成、
门禁功效还是技能文本本身的副作用？

## 2. 先验证据：DeepSeek v13（2026-11-26，n=160）

16 关 × seeds 1–10，同 `code_hash=ca9c483165b8`，只有库/loadout 不同；
主指标是 `three_star`（达成全部目标；`swan` 只有 2 个目标，2 星即达标）。

| 臂 | 3★ | 率 |
|---|---:|---:|
| `llm_empty`（无库） | 103/160 | 64.4% |
| `static`（5 条手写策略） | 90/160 | 56.3% |
| `dynamic` v6（3 学习 + 2 策略） | 120/160 | 75.0% |

- empty→dynamic：+10.6pp，d10=9/d01=26，单侧 p=0.0030，分关 t-CI [+1.6pp, +19.6pp]；
- static→dynamic：+18.8pp，p<1e-5，分关 t-CI [+6.0pp, +31.5pp]；
- empty→static：−8.1pp（手写策略更差），单侧 p=0.996，分关 t-CI [−19.2pp, +2.9pp]。

按 dynamic 是否注入 stage_specific 拆分（剂量-反应）：

| 子集 | 关数 | empty | dynamic | Δ | 单侧 p |
|---|---:|---:|---:|---:|---:|
| 有 stage_specific | 12 | 65/120 | 83/120 | **+15.0pp** | 0.0015 |
| 无 stage_specific | 4 | 38/40 | 37/40 | −2.5pp | 1.0 |

没有学习技能的 4 关（`ellin`/`jifang`/`patton`/`swan`）没有任何变化；收益只出现在
有学习技能的关。

目标级机制（n=160）：

| 目标 | empty | static | dynamic |
|---|---:|---:|---:|
| `defeated_less_than` | 56% | 40% | **70%** |
| `win_within_rounds` | 79% | 73% | **86%** |
| `win` | 86% | 82% | **91%** |
| `play_equipment_card` | 75% | 75% | **90%** |
| `use_elemental_burst` | 97% | 97% | **100%** |
| `play_event_cards` | 100% | 100% | 90% |

定性例子（同 seed 配对，v13）：
- `timmie` seed 1：empty 4 回合胜但死 1 人（2★）；dynamic 5 回合胜、零阵亡（3★）。
- `buyun` seed 1：empty 8 回合负（1★）；dynamic 4 回合胜（3★），引用冰盾/结晶策略。
- `chefmao` seed 1：empty 5 回合胜但死 2 人（2★）；dynamic 3 回合胜、只死 1 人（3★）。
- `wagner` seed 6：empty 3 回合胜但装备目标失败（2★）；dynamic 4 回合胜、装备达成（3★）。

→ 先验结论：**学习到的关卡特化文本有正效应，手写通用策略无/负效应；收益集中在
`defeated_less_than` 与 `win_within_rounds`。**

## 3. Qoder 迭代自进化轮次（2026-12-03）

所有候选都走 `scripts.package_gate`（chefmao，固定 seeds），单侧 α=0.025：

| 包 | 训练 | 验证 | base → candidate | Δ | p(单侧) | 判定 |
|---|---|---:|---|---:|---:|---|
| 小规模 R1 | 5 | 40 | — | +5pp | 0.50 | 拒绝 |
| 小规模 R2 | 5 | 40→100 | 13/100→14/100 | +1pp | 0.50 | 拒绝 |
| 对比式候选 | 5 | 40 | 3/40→5/40 | +5pp | 0.344 | 拒绝 |
| 140 局语料 | 10 | 40 | 3/40→7/40 | +10pp | 0.109 | 拒绝 |
| 10-trace v5 | 10 | 50 | 6/50→9/50 | +6pp | 0.291 | 拒绝 |
| fixed20/50 R1 | 20 | 50 | 7/50→10/50 | +6pp | 0.291 | 拒绝 |
| fixed20/50 R2 | 20 | 50 | 7/50→7/50 | 0 | 0.613 | 拒绝 |
| fixed20/50 R3 | 20 | 50 | 7/50→7/50 | 0 | 0.613 | 拒绝 |
| history R1 | 20 | 50 | 7/50→8/50 | +2pp | 0.50 | 拒绝 |
| history R2 | 20 | 50 | 7/50→12/50 | +10pp | 0.180 | 拒绝 |
| history R3 | 20 | 50 | 7/50→5/50 | −4pp | 0.806 | 拒绝 |

- 最佳候选（history R2，+10pp）扩到 100 seeds 后回落到 +1pp；同一 40 seeds 重跑
  candidate 从 12/40 回到 7/40（11 个 seed 翻转）。Qoder 无 temperature，seed 不锁轨迹。
- 11 个 Qoder 包 0 采纳；DeepSeek 时代的 4 轮 campaign（v8–v11）也全部被门禁拒绝。
- 候选是**长文本原地改写**（160–661 字符，与旧文本 bigram 重叠仅 0.05–0.21），
  一次替换会丢掉旧文本里已经有效的打法；v7 的 12 条原地改写就是这样把 v6 的 +18pp 改没的。

→ 先验结论：**迭代自进化没有可复现的正效应；门禁拒绝是正确行为，问题在候选质量与
“整包改写、无逐条证据”。**

### 3.1 为什么迭代包失败（可检验的归因）

1. **功效不足**：chefmao 基线 3★≈14%，50 seeds/臂对 +10pp 的功效约 0.2，
   需要约 250 seeds/臂才有 0.45；50 seeds 只能可靠检出 ≥15pp。agent 实际能写出的
   候选效应在 +5–10pp，门禁几乎必然拒绝——拒绝不等于“有害”，但也不能证明“有效”。
2. **小样本正信号是噪声**：最佳候选（history R2，+10pp，p=0.18）在 100 seeds 上
   回落到 +1pp；同一 40 seeds 重跑 candidate 12/40→7/40（11 个 seed 翻转）。
   这直接排除了“再扩一点样本就会显著”的解释。
3. **候选是长文本原地改写**：160–661 字符，与旧文本的 bigram 重叠仅 0.05–0.21；
   一次替换会丢掉旧文本里已经有效的分支。v7 的 12 条原地改写把 v6 的样本外 +18pp
   改没（n=80，Δ=−8.75pp，CI [−19.0, +1.5]），是这一机制的实证。
4. **训练信号太窄**：固定 20 局训练、每轮只读 11–14 条 trace；agent 的诊断针对
   单个失败链（例如“第二死”），写出的规则在 50 seeds 上无法与噪声区分。
5. **Qoder 无 temperature**：同 seed 重跑 3★ 翻转约 25%，seed 配对只对齐洗牌、
   不对齐决策轨迹；这进一步降低了小样本配对检验的有效性。

这些原因指向同一个可操作结论：**要验证自进化，必须先有足够大的验证集，并且
候选应逐条、增量地过门禁；整包长文本改写 + 50 seeds 的组合无法给出正证据。**

## 4. Qoder 四臂结果（2026-12-09）

### 4.1 `llm_empty`（无库）基线，n=192

| 指标 | 值 |
|---|---:|
| 3★ | 118/192 = 61.5% |
| Wilson 95% | 54.4%–68.1% |
| 平均星 | 2.359 |
| win | 163/192 = 84.9% |
| `win_within_rounds` | 135/192 = 70.3% |
| `defeated_less_than` | 42/60 = 70.0% |
| `play_equipment_card` | 22/24 = 91.7% |
| 错误/截断/单步 LLM 错误 | 0 / 0 / 0 |
| credits | 213.2（1.11/局） |

逐关 3★：

| 关 | 3★ | 关 | 3★ |
|---|---:|---|---:|
| blanche | 4/12 | buyun | 4/12 |
| chefmao | 5/12 | ellin | 10/12 |
| irontonguetian | 8/12 | jifang | 12/12 |
| lan | 5/12 | liusu | 9/12 |
| marjorie | 11/12 | patton | 12/12 |
| shitou | 5/12 | swan | 11/12 |
| timaeus | 3/12 | timmie | 3/12 |
| uncletian | 5/12 | wagner | 11/12 |

与先验 DeepSeek empty 的目标画像不同：Qoder empty 的 `defeated_less_than` 已达 70%
（DeepSeek 56%），但 `win_within_rounds` 只有 70%（DeepSeek 79%）。因此如果学习技能
仍有效，Qoder 上的空间更可能在**速度**而不是保命。

### 4.2 `dynamic` / `placebo` / `static`（运行中，待填）

`dynamic` 于 18:51 启动；完成后依次跑 `placebo`、`static`。

## 5. 归因与消融（待填）

## 6. 成本与复现

```sh
cd ~/projects/gitcg-skills
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
bash scripts/run_ablation.sh          # 16 关 x seeds 201-212: empty, dynamic, placebo, static
"$PY" -m scripts.analyze_ablation \
  --arm llm_empty=data/runs/ablation2/llm_empty.jsonl \
  --arm dynamic=data/runs/ablation2/dynamic.jsonl \
  --arm placebo=data/runs/ablation2/placebo.jsonl \
  --arm static=data/runs/ablation2/static.jsonl \
  --pairs llm_empty:dynamic,dynamic:placebo,llm_empty:static,dynamic:static \
  --split-reference dynamic \
  --library dyn=data/skills/dyn_v4/library.json \
  --json reports/ablation/qoder_library_ablation.json \
  --md reports/ablation/qoder_library_ablation.md
bash scripts/run_ablation_low.sh      # chefmao seeds 201-220, effort=low: empty vs dynamic
```

- 成本（Qoder `effort=none`）：实测约 1.1–1.3 credits/局；四臂 192 局/臂约 900–1000 credits。
- 低 effort 臂：约 10–20 credits/局、~9 min/局（与 2026-12-02 的 1149.8 credits/50 局一致）。
- 生成物 `data/skills/dyn_v6_placebo/` 由 `scripts/build_placebo_library.py` 重建，已 gitignore。
