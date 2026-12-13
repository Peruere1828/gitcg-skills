# 自进化对七圣召唤（PvE）是正还是负？——三臂库消融 + 内容/推理消融

- 日期：2026-12-09
- **状态：主实验完成（192 对、placebo 96 对、effort=low 8 对）。
  2026-12-10 三项诊断 + held-out 复制：学习内容是**小正效应**（原 +16.7pp，
  held-out 复制 +8.3pp、p=0.056，合并 +11.7pp CI [+4.0,+18.4]）、
  流程/交付负面、prompt 不是瓶颈；见
  [`ablation/diagnostics_20261210.md`](./ablation/diagnostics_20261210.md)、
  [`ablation/replication_20261210.md`](./ablation/replication_20261210.md) 与本文 §7–8。**
- 模型：Qoder `DeepSeek-Flash`，对局 `effort=none`，8 workers，`temperature_control=false`
- 关卡：16 关；seeds 201–212（12 seeds/关，fresh，未用于任何训练/验证）
- 臂：`llm_empty`（无库）、`dynamic`（dyn_v4 v6：3 条学习 stage_specific + 2 条 strategy）、
  `placebo`（同 id/条件/文本总预算，但 stage_specific 的 name+description 跨关交换）；
  `static`（static_v1 v3）本次未重跑，只用 DeepSeek v13 的历史证据（§2），
  因为本次重点是学习层；`scripts/run_ablation.sh` 仍保留 static 臂可复现。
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

## 4. Qoder 结果（2026-12-09）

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

### 4.2 `dynamic`（dyn_v4 v6，学习技能）vs `llm_empty`，n=192 配对

| 臂 | 3★ | 率 | Wilson 95% | 平均星 | 目标完成 | win | `defeated_less_than` | 回合 | credits |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| `llm_empty` | 118/192 | 61.5% | 54.4–68.1% | 2.359 | 80.6% | 163 | 42/60 | 4.59 | 213.2 |
| `dynamic` | 121/192 | 63.0% | 56.0–69.5% | 2.375 | 81.2% | 160 | 41/60 | 4.55 | 178.7 |

- 配对 Δ = **+1.6pp**；d10=25 / d01=28；精确 McNemar 单侧 **p=0.392**、双侧 **p=0.784**；
  分关 t-CI **[−9.7pp, +12.8pp]**；非配对两比例 p=0.752。
- 平均星 Δ=+0.016、目标完成 Δ=+0.006；无任何指标达到显著。
- `dynamic` 行共引用 **308 次 stage_specific + 540 次 strategy**（192 局），
  说明技能文本确实被模型引用；引用不等于收益。
- 与 DeepSeek v13 的 +10.6pp（p=0.003）**方向相同、幅度归零**。

按是否注入 stage_specific 拆分：

| 子集 | 关数 | n | empty | dynamic | Δ | 单侧 p |
|---|---:|---:|---:|---:|---:|---:|
| 有 stage_specific | 12 | 144 | 73/144 | 74/144 | **+0.7pp** | 1.0 |
| 无 stage_specific | 4 | 48 | 45/48 | 47/48 | +4.2pp | 0.31 |

DeepSeek 上“有技能关 +15pp / 无技能关 −2.5pp”的剂量-反应在 Qoder 上**消失**：
有技能关只有 +0.7pp，反而无技能关 +4.2pp（不显著）。

逐关（按 Δ 排序）：

| 关 | n | empty | dynamic | Δ | 平均星 |
|---|---:|---:|---:|---:|---|
| marjorie | 12 | 11 | 6 | **−5** | 2.92→2.25 |
| chefmao | 12 | 5 | 2 | **−3** | 2.00→1.83 |
| timaeus | 12 | 3 | 1 | −2 | 2.08→1.50 |
| wagner | 12 | 11 | 9 | −2 | 2.92→2.75 |
| irontonguetian | 12 | 8 | 7 | −1 | 2.58→2.42 |
| blanche / jifang / patton | 12 | — | — | 0 | — |
| buyun / ellin / shitou / swan / uncletian | 12 | — | — | +1 | — |
| lan | 12 | 5 | 7 | +2 | 1.75→2.17 |
| liusu | 12 | 9 | 12 | +3 | 2.67→3.00 |
| timmie | 12 | 3 | 9 | **+6** | 2.25→2.75 |

→ **净效应 +1.6pp 是“timmie +6、liusu +3、lan +2”与“marjorie −5、chefmao −3、
timaeus −2、wagner −2”相抵的结果**；同一库在不同 provider 上连符号都不稳定。

### 4.3 `placebo` 内容消融（12 个有 stage_specific 的关 × seeds 201–208，96 局）

placebo 保留全部 skill id、conditions、layer 和总文本预算，只把 stage_specific 的
`skill_name`+`description` 跨关交换（`scripts/build_placebo_library.py`）。

同一批 96 个 `(stage, seed)` 上的三臂：

| 臂 | 3★ | 率 | Wilson 95% | 平均星 | 目标完成 |
|---|---:|---:|---|---:|---:|
| `llm_empty` | 44/96 | 45.8% | 36.2–55.7% | 2.208 | 73.6% |
| `dynamic`（正确文本） | 46/96 | 47.9% | 38.2–57.8% | 2.208 | 73.6% |
| `placebo`（错配文本） | 43/96 | 44.8% | 35.2–54.7% | 2.062 | 68.8% |

配对：

| 比较 | n | A→B | Δ | d10 | d01 | p(单侧) | p(双侧) | 平均星Δ | 目标完成Δ |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| empty → placebo | 96 | 44→43 | −1.0pp | 15 | 14 | 0.644 | 1.0 | −0.146 | −4.9pp |
| dynamic → placebo | 96 | 46→43 | −3.1pp | 20 | 17 | 0.744 | 0.743 | −0.146 | −4.9pp |

- 最初 18 局的 placebo 差是 −15.8pp（empty）/−27.8pp（dynamic）；扩到 96 局后
  缩小到 −1.0pp/−3.1pp，3★ 差异不显著。**小样本的“内容有效”信号同样是噪声。**
- 平均星与目标完成上，错配文本比正确文本低约 0.15 星 / 4.9pp；方向一致但幅度小，
  不足以让正确文本超过空库（三臂 3★ 在 44.8–47.9% 之间，Wilson 区间全部重叠）。
- 结论：**文本不是完全惰性（错配略差），但正确学习文本也没有把 Qoder 拉出空库水平。**
  这排除了“只是多了一段 prompt”的解释，同时否定了“正确内容有净正效应”。

### 4.4 `effort=low` 天花板对照（chefmao）

`effort=low` 把决策预算从 64 提到 12288 tokens；同一 `dyn_v4` v6 库在
seeds 41–90 上已是 47/50（用户 2026-12-02 结果）。本次跑**无库**的同一关：

| 臂 | seeds | 3★ | 平均回合 | win | `win_within` | `defeated<` | credits/局 |
|---|---|---:|---:|---:|---:|---:|---:|
| `llm_empty`，low | 201–208（8 局） | **8/8 = 100%** | 3.88 | 8/8 | 8/8 | 8/8 | 23.6 |
| `dynamic` v6，low | 201–208（8 局，同 seeds） | **8/8 = 100%** | 3.62 | 8/8 | 8/8 | 8/8 | 19.5 |
| `dynamic` v6，low | 41–90（50 局，历史） | 47/50 = 94% | 3.62 | 50/50 | 50/50 | 47/50 | 23.0 |

- 同 seeds 配对：**empty 8/8 vs dynamic 8/8，d10=0 / d01=0**；两者都全三星，
  平均回合 3.88 vs 3.62（差 0.26 回合，n=8 不足以判定快慢）。
- 无库的 low 已经在 chefmao 上 8/8；用户带库的 low 是 47/50。两者都在天花板，
  且**无库并不更差**。8 局 `dynamic` 的 `defeated_less_than` 也是 8/8。
- 结论：**chefmao 的 47/50 主要是 `effort=low` 的推理预算带来的，不是技能库。**
  强推理下继续自进化没有 headroom；技能库的边际价值为零。

## 5. 归因与消融（2026-12-09）

> 2026-12-10 的注入层消融把结论精确化为“学习内容正面、流程/交付负面”，见 §7。

### 5.1 主结论（2026-12-09）：整库净效应不显著

| 检验 | 结果 | 判定 |
|---|---|---|
| `dynamic` vs `empty`（none，n=192） | +1.6pp，McNemar p=0.392/0.784，CI [−9.7,+12.8] | 无正效应 |
| 有 stage_specific 的 12 关（n=144） | +0.7pp，p=1.0 | 无剂量-反应 |
| `placebo` vs `empty`（n=96） | −1.0pp，p=1.0；平均星 −0.15 | 错配文本略差 |
| `placebo` vs `dynamic`（n=96） | −3.1pp，p=0.743；平均星 −0.15 | 内容至多弱效应 |
| `effort=low` empty vs dynamic（8 对） | 8/8 vs 8/8，d10=0/d01=0 | 无 headroom |
| 11 个 Qoder 迭代包 | 0 采纳；最佳 +10pp→100 seeds +1pp | 迭代无产出 |
| DeepSeek v13（n=160） | +10.6pp，p=0.003；有技能关 +15pp | provider-specific |

1. **已入库的 v6 在 Qoder `effort=none` 上没有可测收益**：+1.6pp，p=0.39/0.78，
   95% CI [−9.7, +12.8]；有学习技能的 12 关只有 +0.7pp（p=1.0）。
   DeepSeek 上的 +10.6pp / 有技能关 +15pp **不能跨 provider 复现**。
2. **迭代自进化没有产出**：11 个 Qoder 包 0 采纳；DeepSeek 4 轮 campaign 也 0 采纳；
   最佳 +10pp（50 seeds）在 100 seeds 上回落到 +1pp。
3. **净效应是正负相抵**：`timmie +6`、`liusu +3`、`lan +2` 被 `marjorie −5`、
   `chefmao −3`、`timaeus −2`、`wagner −2` 抵消。同一份技能文本在 DeepSeek 上
   帮 `chefmao`（+3），在 Qoder 上害 `chefmao`（−3）。
4. **手写 strategy 层无正证据**：DeepSeek 上 static 比 empty 低 8.1pp；
   Qoder static 本次未重跑（历史证据已足够；预期不优于 empty）。
5. **强推理下没有 headroom**：同一 v6 库在 chefmao `effort=low` 已 47/50；
   更直接的是，**无库**的 `effort=low` 在 chefmao seeds 201–208 上 8/8 全三星
   （平均 3.88 回合，0 错误）。47/50 主要是推理预算，不是技能库。自进化要继续加分，
   只能瞄准少数仍有空间的关，而不是整库改写。

### 5.2 为什么会这样（与消融对应）

- **Provider × 技能文本的交互**：Qoder empty 已经 61.5%，且目标画像不同
  （`defeated_less_than` 70% vs DeepSeek 56%，`win_within_rounds` 70% vs 79%）。
  Qoder 行里 stage_specific 被引用 308 次、strategy 540 次——文本确实进入决策。
  内容消融显示错配文本比正确文本低 3.1pp 3★ / 0.15 星，说明文本**不是完全惰性**；
  但正确文本对空库只有 +2.1pp（96 局，不显著），**“被引用”和“略优于错文本”
  都不等于“净正效应”**。
- **候选生成是整包长文本原地改写**：160–661 字符，与旧文本 bigram 重叠 0.05–0.21；
  没有逐条证据，替换会丢掉旧文本的有效分支（v7 的 −8.75pp 是实证）。
- **门禁功效不足**：50 seeds 对 +10pp 的功效约 0.2；最佳候选扩到 100 seeds 后
  信号消失。拒绝本身不是“有害”，但也不能证明“有效”。
- **Qoder 无 temperature**：同 seed 3★ 翻转约 25%，seed 配对只对齐洗牌；
  小样本配对检验的有效性进一步下降。
- **天花板**：强推理（low）下 47/50，技能库的边际价值被模型自身能力覆盖。

### 5.3 什么条件下自进化可能转正

- 按 provider 分别建库、分别验证；不要把 DeepSeek 的库直接迁移到 Qoder。
- 逐技能、增量门禁（`CI_low > 0`），每臂 ≥100–250 seeds，预注册 + Holm；
  不做整包长文本改写。
- 只对仍有 headroom 的关进化（本次 Qoder 上 `timmie`/`liusu`/`lan`/`shitou`/
  `uncletian`/`buyun` 仍有空间；`marjorie`/`wagner`/`jifang`/`patton` 已近饱和）。
- 把 `effort=low` 当强基线：自进化的目标应是“用 `none` 达到 `low` 的分数”，
  而不是在 `low` 已经 47/50 时继续加技能。

## 6. 成本与复现

```sh
cd ~/projects/gitcg-skills
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
bash scripts/run_ablation.sh          # 16 关 x seeds 201-212: empty, dynamic, placebo; static 未跑
"$PY" -m scripts.analyze_ablation \
  --arm llm_empty=data/runs/ablation2/llm_empty.jsonl \
  --arm dynamic=data/runs/ablation2/dynamic.jsonl \
  --arm placebo=data/runs/ablation2/placebo.jsonl \
  --pairs llm_empty:dynamic,llm_empty:placebo,dynamic:placebo \
  --split-reference dynamic \
  --library dyn=data/skills/dyn_v4/library.json \
  --json reports/ablation/qoder_library_ablation.json \
  --md reports/ablation/qoder_library_ablation.md

# chefmao effort=low, same 8 seeds (201-208), empty vs dynamic:
"$PY" -m skillloop.run --group llm_empty --stages chefmao --seeds 201,202,203,204,205,206,207,208 \
  --workers 8 --stage-rules --stage-decks configs/stage_decks.json \
  --model DeepSeek-Flash --reasoning low --out data/runs/ablation_low/llm_empty.jsonl
"$PY" -m skillloop.run --group dynamic --stages chefmao --seeds 201,202,203,204,205,206,207,208 \
  --workers 8 --stage-rules --stage-decks configs/stage_decks.json \
  --library data/skills/dyn_v4 --loadout reports/loadouts/v4 \
  --model DeepSeek-Flash --reasoning low --out data/runs/ablation_low/dynamic_201_208.jsonl
"$PY" -m scripts.analyze_ablation \
  --arm llm_empty=data/runs/ablation_low/llm_empty.jsonl \
  --arm dynamic=data/runs/ablation_low/dynamic_201_208.jsonl \
  --pairs llm_empty:dynamic --library dyn=data/skills/dyn_v4/library.json \
  --json reports/ablation/qoder_low.json --md reports/ablation/qoder_low.md
```

- 成本（Qoder `effort=none`）：`llm_empty` 213.2 credits / 192 局 = **1.11/局**；
  `dynamic` 178.7 / 192 = **0.93/局**；`placebo` 96.6 / 96 = **1.01/局**；
  三臂合计 **488.5 credits**。实际 wall time：empty 1.4 h、dynamic 1.5 h、placebo 0.85 h。
- 低 effort 臂：`llm_empty` 189.1 / 8 = **23.6/局**，`dynamic` 155.7 / 8 = **19.5/局**；
  单局 27–39 min（与 2026-12-02 的 23.0/局、1445 s 中位数一致）。
- **本次 Qoder 三臂 + placebo + low 合计 833.3 credits**（none 三臂 488.5 + low 344.8）。
- **credits 不是本次的绑定约束**：三臂只花 ~490 credits；真正的约束是 Qoder 的
  单请求延迟（~9 s）和每局 20–30 次调用。要把 +5pp 的效应检到 80% 功效，
  需要 ~600–800 局/臂，wall time 约 6–8 h，而不是 credits。
- 生成物 `data/skills/dyn_v6_placebo/` 由 `scripts/build_placebo_library.py` 重建，已 gitignore。

## 7. 2026-12-10 诊断更新：学习内容正面，流程/交付负面

> **本节的正效应幅度已被 §8 的 held-out 复制修正**：+16.7pp → held-out +8.3pp
> （p=0.056），逐关归因撤回；方向保留，幅度减半。

三项检查（完整数据见 [`ablation/diagnostics_20261210.md`](./ablation/diagnostics_20261210.md)）：

1. **Prompt/规则不是瓶颈**：25 道规则题，`GAME_RULES_V2` 在 system 时 25/25；
   **去掉规则文本仍 25/25**；`effort=low` 也 25/25。模型理解游戏规则。
2. **5 槽 loadout 的 strategy 层压制了学习内容**：同一 96 对，
   - `empty` 44/96（45.8%）；
   - `top5`（3 stage_specific + 2 strategy）46/96（47.9%）；
   - `top1`（1 stage_specific）52/96（54.2%）；
   - **`ss_only`（2–3 stage_specific + 0 strategy）60/96（62.5%）**。
   - `empty → ss_only`：**+16.7pp，d10=13/d01=29，单侧 p=0.0098**（显著）；
     `top5 → ss_only`：**+14.6pp，p=0.0144**。
   - 逐关：`timmie +6`、`lan +5`、`buyun +4`、`uncletian +3`、`timaeus +3`；
     负项都很小（`chefmao −2`，其余 −1）。top5 的 `marjorie −4` 在 ss_only
     只剩 −1，伤害正来自 strategy 层。
3. **50-seed 门禁对 +8pp 功效不足**：timmie 的 2 条 stage_specific 消融，
   ablated 10/50 vs full 14/50（**+8.0pp**，d10=7/d01=11，p=0.240，**拒绝**）。
   门禁不是结构性失明，但对技能实际的 +8–10pp 太小；
   这也解释了 11 个迭代包 0 采纳中的一部分——候选即使真有 +8pp，50 seeds 也检不出。

**精确化后的判断**：

- **学习到的 stage_specific 内容本身是正面的**：只用 stage_specific 注入时
  60/96 vs empty 44/96（**+16.7pp，p=0.0098**），是全项目最强、唯一显著为正的
  技能效应。它不是负结果的原因。
- **5 槽 loadout 的 2 条通用 strategy 压制了它**：top5 只有 46/96（+1.6pp）；
  去掉 strategy 后 ss_only 60/96（+16.7pp）。top5 的 `marjorie −4` 在 ss_only
  里只剩 −1，伤害正来自 strategy 层。
- **迭代流程是负面的**：11 个包 0 采纳；50-seed 门禁对 timmie 的 +8pp 也检不出
  （p=0.24）；候选是长文本原地改写。
- **规则/prompt 不是原因**；模型 25/25，且无规则也 25/25。
- 因此，之前“自进化不是正面结果”要精确化为：**学习内容正面、流程与交付负面**。
  要让自进化转正：只注入 stage_specific、去掉通用 strategy（或逐条验证）；
  按 provider/关卡分别建库；每臂 ≥100–250 seeds 的逐技能门禁，而不是 50-seed 整包。

## 8. 2026-12-10 晚：held-out 复制

完整数据见 [`ablation/replication_20261210.md`](./ablation/replication_20261210.md)。

- 12 关 × seeds 209–220，与空库同窗口各 144 局：`ss_only` 76/144（52.8%）
  vs `empty` 64/144（44.4%），**+8.3pp，d10=18/d01=30，单侧 p=0.056**，
  关聚类 95% CI [+2.1,+14.6]pp。按项目 α=0.025 **未通过**。
- 两块合并（d10=31/d01=59）：不一致对 65.6% 归 ss_only，折合
  **+11.7pp（95% CI [+4.0,+18.4]）**。
- 原 +16.7pp 的关聚类 95% CI 是 [−2.1,+35.4]pp：池化 McNemar 高估了显著性。
- **逐关效应不复现**（r=0.26）：timmie +75pp→+8pp、lan +62.5→+8.3、
  timaeus +37.5→0、buyun +50→+8.3；新增 shitou +33、marjorie +17、
  uncletian +25。技能的收益是弥散的平均值，不是某几条技能。
- 同臂同键（seeds 209–212）跨日漂移 29/48→24/48（p=0.40），
  排除“跨日漂移造出 +16.7pp”。

**定量功效**（单侧 α=0.025，实测不一致率 0.38）：50 seeds 对 +8/+11pp 的功效
0.09/0.19，96 seeds 0.18/0.38，144 0.27/0.56，240 0.44/0.80。
逐包门禁需要 ≥240 seeds 才能稳定检出这个量级。

同窗口重跑 5 槽 `top5`：73/144 vs 空库 64/144，**+6.2pp（p=0.157）**；
`top5 → ss_only` **+2.1pp（p=0.380）**。层差异同样不复现——
“5 槽 strategy 层是 drag”撤回。

同窗口 placebo（同 id/条件/长度、跨关换文本）两块合计 240 对：正确文本
125/240 vs placebo 105/240，**+8.3pp（d10=56/d01=36，双侧 p=0.047，关聚类
CI [−2.5,+20.8]pp）**；分块 A +15.6pp（96 对）、B +3.5pp（144 对）；placebo
与空库不可区分（40/96→36/96，p=0.63）。**增益是内容特异的，幅度 ~+8pp**。

**最终判断**：技能库整体有约 **+5–8pp 的弥散小正效应**（top5 / top1 / ss_only
三种交付同区间）；“+16.7pp 显著为正”“逐关归因”“strategy 层是 drag”均撤回。自进化作为“多轮迭代 + 5 槽整包 +
50-seed 逐包门禁”的流程仍是负面的——负在交付（strategy 层）与验证设计
（单关 50 seeds 对弥散小效应没有功效），不是负在“技能完全无用”。

## 9. 2026-12-12：选技能的方式

12 关 × seeds 241–252，144 对/臂，同一窗口（`ablation/selection_20261212.md`）：

| 臂 | 3★ | vs 空库 |
|---|---:|---:|
| 空库 | 62/144 | — |
| 精选（按关卡 2–3 条） | 83/144 | +14.6pp |
| 随机 3 条（a） | 84/144 | +15.3pp |
| 随机 3 条（b） | 77/144 | +10.4pp |
| 全库 40 条 | 78/144 | +11.1pp |

选法之间没有可检出的差异（合并 −2.3pp，432 对，p=0.47；两次随机抽差 −4.9pp）。
**价值在“有连贯文本”，不在“选对技能”**：按关卡精选、随机抽、全库注入三者等价；
只有不注入时才回落到 43%。

## 10. 2026-12-13：思考预算是比技能更强的杠杆

12 关 × seeds 253–264，144 对/臂，同一 loadout（`ablation/thinking_20261213.md`）：

| 臂 | 3★ | vs plain | credits/局 |
|---|---:|---:|---:|
| `plain` | 81/144 | — | 0.91 |
| `round_plan`（不思考，只写每轮 note） | 85/144 | +2.8pp（ns） | 0.97 |
| `plan_low`（每轮一次 low 思考） | 121/144 | +27.8pp | 3.35 |
| `low`（全程思考） | 141/144 | +41.7pp | 32.18 |

思考本身（不是计划格式）贡献 +28…+42pp；技能库的全部效应在 +5…+15pp。
因此本报告的技能结论适用于 `effort=none` 的逐决策设定；一旦给每轮一次思考，
技能的作用需要重新测量。

## 11. 2026-12-13：技能是思考的替代品

同一批键去掉技能库（`ablation/interaction_20261213.md`）：

| 思考档 | 有技能 | 无技能 | 技能效应 |
|---|---:|---:|---:|
| `none` | 57.6% | 43.1% | +14.6pp（p=0.0065） |
| 每轮一次 `low` | 84.0% | 79.2% | +4.9pp（p=0.32） |
| 全程 `low` | 95.8% | 95.8% | 0.0pp（d10=d01=0） |

技能库的价值随思考预算单调消失：它替模型省下“自己想到这些战术”的成本。
全程思考时模型已经覆盖了这些战术，技能为 0，而且无技能反而更贵
（40.52 vs 32.18 credits/局）。因此本报告的技能结论都限定在 `effort=none`；
部署顺序是**先加每轮思考，再加技能**。
