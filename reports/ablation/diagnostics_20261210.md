# 负结果的三项诊断：prompt / 注入机制 / 自进化流程（2026-12-10）

- 背景：2026-12-09 的结论是“自进化不是正面结果”（Qoder `none`，v6 vs empty
  +1.6pp，p=0.39/0.78；placebo 空；`effort=low` 8/8 vs 8/8）。
- 本文件检查三个替代解释：
  1. **prompt 是否足以让 LLM 理解游戏规则？**
  2. **skill 注入机制是否有问题？换一种注入机制会不会不同？**
  3. **自进化流程本身是否有问题？**
- 所有 Qoder 调用：`DeepSeek-Flash`，桥并发 8，`temperature_control=false`。

## 1. Prompt / 规则理解：不是瓶颈

25 道四选一规则题，全部从游戏内 system 的同一份 `GAME_RULES_V2`（4031 字符）
可唯一确定；选项顺序固定随机打乱。三个臂各 1 次调用：

| 臂 | 正确 | 准确率 | credits | 秒 |
|---|---:|---:|---:|---:|
| `with / none`（规则在 system） | 25/25 | **100%** | 0.223 | 3.3 |
| `without / none`（**无**规则文本） | 25/25 | **100%** | 0.093 | 3.0 |
| `with / low` | 25/25 | **100%** | 0.250 | 3.3 |

- 有规则 25/25，去掉规则仍 25/25：模型对七圣召唤基础规则有很强的先验，
  规则块不是负结果的原因，甚至可能是冗余的。
- 对局侧佐证：192 局 `llm_empty` 0 error / 0 truncated；`dynamic` 308 次
  stage_specific 引用；`effort=low` 8/8。prompt 的可读性足以排除“看不懂规则”。
- 局限：题库测规则事实，不测多步局面评估；但规则事实是技能文本能起作用的前提，
  这个前提成立。

## 2. 注入机制：待填

### 2.1 技能条数（top-1 / top-3 / top-5）

同一 12 个有 stage_specific 的关 × seeds 201–208（96 对）；v6 loadout 的前 k 条
（stage_specific 在前）。

**top-1（只注入 1 条 stage_specific）已完成：**

| 比较 | n | A→B | Δ | d10 | d01 | p(单侧) | p(双侧) | 平均星Δ | 目标完成Δ | 分关 t-CI |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| empty → top1 | 96 | 44→52 | **+8.3pp** | 17 | 25 | 0.140 | 0.280 | +0.083 | +2.8pp | [−5.3,+22.0]pp |
| top5 → top1 | 96 | 46→52 | **+6.2pp** | 15 | 21 | 0.203 | 0.405 | +0.083 | +2.8pp | [−5.7,+18.2]pp |

- top-1 的 96 局 0 error / 0 llm_error；83%（80/96）的局引用了那一条技能。
- 逐关（seeds 201–208，empty/top1/top5）：top1 的增益集中在
  `timmie +4`、`buyun +2`、`lan +2`、`uncletian +2`；top1 把 top5 在
  已强关上的伤害缩小（`marjorie −1` vs top5 −4，`chefmao −1` vs −2）。
  这说明 top5 的问题更像是**多带了两条通用 strategy**，而不是“5 条太长”。
- top-1 对 empty 的 +8.3pp 仍未过 0.05；方向与“更少但更准”的注入机制一致，
  需要新 seed 块复现（seeds 213–220，运行中）。
- top-3 在 26/96 时停止（把桥让给 top-1 复现）：26 局 10 个三星，但逐关极不稳定——
  `blanche 0/8`、`buyun 8/8`、`chefmao 0/8`、`irontonguetian 2/2`。**同一组 3 条技能
  可以在一个关全胜、在另一个关全败**，说明“条数”不是主因，**选哪几条**才是主因。
  因此 top-3 只能作为“剂量不单调”的旁证，不进入主统计。
- 机制小结：top-1 的 +8.3pp 与 top-5 的 +1.6pp 的差异，更像 top-5 多带的两条
  `strategy` 在已强关（marjorie/wagner/chefmao）上造成了伤害；top-3 的逐关翻转
  进一步说明 loadout 的**内容选择**比条数重要。

### 2.2 层消融：只留 stage_specific（去掉 2 条 strategy）

`scripts/filter_loadouts_by_layer.py` 保留 v6 loadout 里的全部 stage_specific、删掉
strategy；同一 12 关 × seeds 201–208。运行中（排在 gate 校准之后）。

- 设计是 2×2：strategy（有/无）× stage_specific 条数（1 条 = top1 / 全部 = ss-only），
  再加上 top5（有 strategy + 全部 stage_specific）和 empty。
- 如果 ss-only > top5 且 ≈ top1，drag 来自 strategy 层，而不是学习内容；
  如果 ss-only > top1，多条学习技能也有增益；如果 ss-only < top1，部分 stage_specific
  本身有害。

### 2.3 强制引用（`--base-guard`）

模型选的动作只有在引用了注入技能时才被采纳，否则回退 expert。运行中。

### 2.4 优先级措辞（strong header）

默认 header 是「可参考的技能（优先级低于关卡目标）」；strong header 改为
「本关关键打法（必须优先执行，除非与关卡目标直接冲突）」。同一批技能/种子。运行中。

## 3. 自进化流程：待填

### 3.1 门禁校准：leave-one-stage-out（timmie）

`v6 - 2 条 timmie stage_specific`（只剩 3 条 strategy）vs 完整 v6，timmie，
seeds 221–270，50 对，package gate。运行中。

- 如果完整 v6 > ablated（`CI_low > 0`）：这 2 条学习技能有可测价值，50-seed 门禁
  对“整关技能组”不是结构性失明 → 迭代包失败更可能是**候选质量**，不是门禁功效。
- 如果完整 v6 ≈ ablated：主实验 timmie 的 +6 不是这 2 条技能造成的（或 12 seeds 是噪声）；
  门禁没有失明，但“学习技能有正效应”的证据更弱。
- 如果完整 v6 < ablated：这 2 条技能有害；主实验 timmie +6 是噪声。

### 3.2 候选质量 / 功效（已知证据）

- 11 个 Qoder 包 0 采纳；最佳 +10pp 在 100 seeds 上 +1pp。
- 候选是长文本原地改写（160–661 字符，bigram 重叠 0.05–0.21）。
- 50 seeds 对 +10pp 的功效约 0.2；Qoder 无 temperature，同 seed 3★ 翻转约 25%。

## 4. 结论：待填

## 5. 复现

（见各小节的 `scripts/` 入口。）
