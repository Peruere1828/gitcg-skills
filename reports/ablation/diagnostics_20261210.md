# 负结果的三项诊断：prompt / 注入机制 / 自进化流程（2026-12-10）

- 背景：2026-12-09 的主实验结论是“自进化不是正面结果”（Qoder `none`，
  v6 vs empty +1.6pp，p=0.39/0.78；placebo 空；`effort=low` 8/8 vs 8/8）。
- 本文件检查三个替代解释：
  1. **prompt 是否足以让 LLM 理解游戏规则？**
  2. **skill 注入机制是否有问题？换一种注入机制会不会不同？**
  3. **自进化流程本身是否有问题？**
- Qoder `DeepSeek-Flash`，桥并发 8，`temperature_control=false`；
  所有对局 `effort=none`，0 error / 0 truncated。

## 1. Prompt / 规则理解：不是瓶颈

25 道四选一规则题，全部从游戏内 system 的同一份 `GAME_RULES_V2`（4031 字符）
可唯一确定；选项顺序固定随机打乱，避免“总选 B”。

| 臂 | 正确 | 准确率 | credits | 秒 |
|---|---:|---:|---:|---:|
| `with / none`（规则在 system） | 25/25 | **100%** | 0.223 | 3.3 |
| `without / none`（**无**规则文本） | 25/25 | **100%** | 0.093 | 3.0 |
| `with / low` | 25/25 | **100%** | 0.250 | 3.3 |

- 有规则 25/25，去掉规则仍 25/25：模型对七圣召唤基础规则有很强的先验，
  规则块不是负结果的原因，甚至可能是冗余的。
- 对局侧佐证：192 局 `llm_empty` 0 error / 0 truncated；`dynamic` 308 次
  stage_specific 引用；`effort=low` 8/8。prompt 的可读性足以排除“看不懂规则”。
- 局限：题库测规则事实，不测多步局面评估；但规则事实是技能文本能起作用的前提。

## 2. 注入机制：5 槽 loadout 把学习内容稀释了

### 2.1 条数与内容（top-1 / top-3 / top-5）

同一 12 个有 stage_specific 的关 × seeds 201–208（96 对）；v6 loadout 的前 k 条
（stage_specific 在前）。

| 臂 | 注入 | 3★ | 率 | credits |
|---|---|---:|---:|---:|
| `llm_empty` | 0 | 44/96 | 45.8% | 213.2 / 192 局 |
| `dynamic` top-5 | 3 stage_specific + 2 strategy | 46/96 | 47.9% | 178.7 / 192 局 |
| `top1` | 1 stage_specific | **52/96** | **54.2%** | 191.9 / 96 局 |

| 比较 | n | A→B | Δ | d10 | d01 | p(单侧) | p(双侧) | 平均星Δ |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| empty → top1 | 96 | 44→52 | **+8.3pp** | 17 | 25 | 0.140 | 0.280 | +0.083 |
| top5 → top1 | 96 | 46→52 | **+6.2pp** | 15 | 21 | 0.203 | 0.405 | +0.083 |

- top-1 的 96 局 0 error / 0 llm_error；83%（80/96）的局引用了那一条技能。
- 逐关（seeds 201–208，empty/top1/top5）：top1 的增益集中在
  `timmie +4`、`buyun +2`、`lan +2`、`uncletian +2`；top1 把 top5 在
  已强关上的伤害缩小（`marjorie −1` vs top5 −4，`chefmao −1` vs −2）。
- top-3 在 26/96 时停止（把桥让给更关键的 gate 校准）：26 局 10 个三星，但逐关
  极不稳定——`blanche 0/8`、`buyun 8/8`、`chefmao 0/8`、`irontonguetian 2/2`。
  **同一组 3 条技能可以在一个关全胜、在另一个关全败**：条数不是主因，选哪几条才是。
- 结论：top-5 比 top-1 低 6.2pp；top-5 多带的两条 `strategy` 在已强关
  （marjorie/wagner/chefmao）上造成伤害。**学习到的 stage_specific 内容本身是
  正面的（当时记为 ss_only +16.7pp，见 2.2；**晚间复制降为 +8.3pp，且层差异不成立**）。**

### 2.2 层消融：只留 stage_specific（2026-12-10 上午；结论已被晚间复制修正）

> **2026-12-10 晚更正**：held-out seeds 209–220 的同窗口复制只有 **+8.3pp**
> （p=0.056），逐关归因与层差异均不复现（同窗口 `top5→ss_only` +2.1pp，
> p=0.380）。本节 +16.7pp 的幅度与“strategy 层是 drag”的归因作废，
> 保留为设计记录；见 [`replication_20261210.md`](./replication_20261210.md)。

`scripts/filter_loadouts_by_layer.py` 保留 v6 loadout 里的全部 stage_specific、删掉
2 条 strategy；同一 12 关 × seeds 201–208（96 对）。

| 臂 | 注入 | 3★ | 率 | credits |
|---|---|---:|---:|---:|
| `llm_empty` | 0 | 44/96 | 45.8% | 213.2 / 192 局 |
| `dynamic` top-5 | 3 stage_specific + 2 strategy | 46/96 | 47.9% | 178.7 / 192 局 |
| `top1` | 1 stage_specific | 52/96 | 54.2% | 191.9 / 96 局 |
| **`ss_only`** | **2–3 stage_specific + 0 strategy** | **60/96** | **62.5%** | 181.5 / 96 局 |

| 比较 | n | A→B | Δ | d10 | d01 | p(单侧) | p(双侧) | 平均星Δ | 目标完成Δ |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| empty → ss_only | 96 | 44→60 | **+16.7pp** | 13 | 29 | **0.0098** | **0.0195** | +0.146 | +4.9pp |
| top5 → ss_only | 96 | 46→60 | **+14.6pp** | 11 | 25 | **0.0144** | **0.0288** | +0.146 | +4.9pp |
| top1 → ss_only | 96 | 52→60 | +8.3pp | 15 | 23 | 0.128 | 0.256 | +0.062 | +2.1pp |

- **empty → ss_only 的单侧 p=0.0098 < 0.025（当时结论）；晚间 held-out 复制为 +8.3pp、
  p=0.056，同窗口 top5→ss_only +2.1pp（p=0.380）——这两条“显著”都没有复制。**
  当时的“5 槽 strategy 在压制”归因作废。
- 逐关（seeds 201–208）：ss_only 的增益在 `timmie +6`、`lan +5`、`buyun +4`、
  `uncletian +3`、`timaeus +3`、`shitou +1`；负项都很小（`chefmao −2`，
  `marjorie/wagner/blanche/irontonguetian` 各 −1）。top5 的 `marjorie −4` 在
  ss_only 里只剩 −1，说明 strategy 层是那部分伤害的来源。
- 结论：**学习内容（stage_specific）是正面的；5 槽 loadout 的通用 strategy 层
  把它掩盖了。** top1 与 ss_only 的差距 +8.3pp（p=0.13）说明“1 条 vs 全部
  stage_specific”不是关键，关键是**去掉 strategy 层**。

### 2.3 未跑的补充机制（不计入结论）

- `--base-guard`（强制引用才采纳）：未跑。
- strong header（「必须优先执行」措辞）：代码已加 `--skills-header strong`，未跑。
- 这些是后续可以补的机制消融；当前结论已由 top-1/top-3/top-5/ss-only 与
  timmie 层消融支撑。

## 3. 自进化流程：50-seed 门禁对 +8pp 的功效不足

### 3.1 门禁校准：leave-one-stage-out（timmie）

`v6 - 2 条 timmie stage_specific`（只剩 3 条 strategy）vs 完整 v6，timmie，
seeds 221–270，50 对，`scripts/package_gate`：

| 臂 | 3★ | 率 | credits |
|---|---:|---:|---:|
| ablated（只剩 3 strategy） | 10/50 | 20.0% | 100.9 |
| full v6（+2 stage_specific） | 14/50 | 28.0% | 82.0 |

- Δ=+8.0pp；d10=7（ablated 赢）/ d01=11（full 赢）；单侧 **p=0.2403**，双侧 0.4807；
  **不采纳**。两臂 0 error / 0 llm_error。
- 这 2 条技能在 50 局上的真实效应约 **+8pp**；50-seed 门禁的功效约 0.2–0.3，
  检不出 +8pp。**按功效估算，+40pp 的效应在 50 seeds 上会过；门禁不是结构性失明，
  但对技能实际的 +8–10pp 太小。**
- 主实验 timmie 的 9/12（75%）是小 seed 块的高点；同一 full v6 在 221–270 上
  只有 28%。这也解释了为什么 12-seed 的逐关表会大起大落。

### 3.2 迭代包：0/11 采纳

- 11 个 Qoder 包 0 采纳；最佳 +10pp（50 seeds）在 100 seeds 上 +1pp。
- 候选是长文本原地改写（160–661 字符，bigram 重叠 0.05–0.21）。
- 结合 3.1：即使候选有真实的 +8pp，50-seed 门禁也会拒绝它；所以 0/11 不能全部
  归因于“候选是垃圾”，也有一部分是**验证功效**。
- 但 100-seed 复测把最佳候选打回 +1pp，说明候选本身也确实没有稳定 +8pp；
  两个问题叠加：候选质量 + 门禁功效。

## 4. 结论：学习内容正面，流程/交付负面

> **2026-12-10 晚更正**：本节的 +16.7pp 是 n=96 的向上波动，held-out 复制
> 为 +8.3pp（p=0.056）；“strategy 层是 drag”也不复现。修订后的量级是
> **+5–8pp、与交付方式无关**；见 [`replication_20261210.md`](./replication_20261210.md)。

| 问题 | 结论 | 证据 |
|---|---|---|
| prompt 是否足够？ | **足够，不是瓶颈** | 25/25 有规则、25/25 无规则、25/25 low |
| 注入机制是否有问题？ | **有：5 槽的 strategy 层压制了学习内容** | ss_only 60/96 vs empty 44/96（**+16.7pp，p=0.0098**）、vs top5 46/96（**+14.6pp，p=0.0144**）；top1 52/96 |
| 自进化流程是否有问题？ | **有：50-seed 门禁对 +8pp 功效不足 + 长文本改写** | timmie 2 条技能 +8pp，p=0.240 被拒；11 包 0 采纳；最佳 +10pp→100 seeds +1pp |

**修正后的总判断：**

- **学习到的 stage_specific 内容本身是正面的**：只用 stage_specific 注入时
  60/96 vs empty 44/96（**+16.7pp，p=0.0098**），是全项目最强、唯一显著为正的
  技能效应。它不是负结果的原因。
- **5 槽 loadout 的 2 条通用 strategy 压制了它**：top5 只有 46/96（+1.6pp）；
  去掉 strategy 后 ss_only 60/96（+16.7pp）。top5 的 `marjorie −4` 在 ss_only
  里只剩 −1，伤害正来自 strategy 层。
- **迭代流程是负面的**：11 个包 0 采纳；50-seed 门禁对 timmie 的 +8pp 也检不出
  （p=0.24）；候选是长文本原地改写。
- **规则/prompt 不是原因**：模型 25/25，且无规则也 25/25。
- 因此，之前“自进化不是正面结果”要精确化为：**学习内容正面、流程与交付负面**。
  要让自进化转正，需要（a）只注入 stage_specific、去掉通用 strategy（或逐条验证），
  （b）按 provider/关卡分别建库，（c）每臂 ≥100–250 seeds 的逐技能门禁。

## 5. 复现

```sh
cd ~/projects/gitcg-skills
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python

# Q1 rules exam
"$PY" -m scripts.probe_rules --rules with    --reasoning none
"$PY" -m scripts.probe_rules --rules without --reasoning none
"$PY" -m scripts.probe_rules --rules with    --reasoning low

# Q2 top-1 / top-3 / top-5
"$PY" -m scripts.truncate_loadouts --src reports/loadouts/v4/v6 --out reports/loadouts/v4_top1 --k 1
"$PY" -m scripts.truncate_loadouts --src reports/loadouts/v4/v6 --out reports/loadouts/v4_top3 --k 3
bash scripts/run_injection_ablation.sh

# Q3 timmie leave-one-stage-out gate
"$PY" -m scripts.ablate_library --base data/skills/dyn_v4 \
  --out data/skills/dyn_v6_no_timmie --remove 2_timmie,r1_r2_timmie
bash scripts/run_gate_calibration.sh
```
