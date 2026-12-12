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

## 2026-12-10 细化: 学习内容正面，流程/交付负面

三项诊断（`reports/ablation/diagnostics_20261210.md`）：

1. **Prompt 不是瓶颈**：25 题规则卷，`GAME_RULES_V2` 在/不在 system、`none`/`low`
   均 **25/25**；模型理解规则。
2. **5 槽 loadout 的 strategy 层压制了学习内容**：同 96 对，`empty` 44/96、
   `top5` 46/96、`top1` 52/96、**`ss_only`（只留 stage_specific）60/96**；
   `empty→ss_only` **+16.7pp（d10=13/d01=29，p=0.0098）**，
   `top5→ss_only` **+14.6pp（p=0.0144）**。top5 的 `marjorie −4` 在 ss_only
   只剩 −1；伤害来自那 2 条通用 strategy。top3 逐关翻转（blanche 0/8、buyun 8/8），
   说明选哪几条也重要。
3. **50-seed 门禁功效不足**：timmie 的 2 条 stage_specific 消融，ablated 10/50 vs
   full 14/50（**+8.0pp**，d10=7/d01=11，p=0.240，拒绝）。门禁不是结构性失明，
   但对 +8pp 太小；11 包 0 采纳里有一部分是真实小效应检不出。

**精确化后的结论**：多轮迭代 + 50-seed 整包门禁的**流程是负面的**；学习到的
stage_specific 内容本身是**正面的**（+16.7pp，p=0.0098），只是被 5 槽里的通用
strategy 和 50-seed 门禁掩埋。重开条件：按 provider/关卡分别建库、只注入
stage_specific（或逐条验证 strategy）、每臂 ≥100–250 seeds 的逐技能门禁。

## 2026-12-10 晚：held-out 复制把 +16.7pp 降到 +8.3pp

上午的“学习内容正面”依赖单块 96 对（+16.7pp，p=0.0098）。在 seeds 209–220、
与空库同窗口的 144 对上复制（`reports/ablation/replication_20261210.md`）：

- `ss_only` 76/144（52.8%）vs 空库 64/144（44.4%）：**+8.3pp，d10=18/d01=30，
  单侧 p=0.056**；按 α=0.025 不显著；关聚类 95% CI [+2.1,+14.6]pp。
- 两块合并：不一致对 65.6% 归 ss_only，折合 **+11.7pp（95% CI [+4.0,+18.4]）**。
- 原效应的关聚类 CI 是 [−2.1,+35.4]pp——池化 p=0.0098 把 96 局当独立样本，
  高估了显著性。
- **逐关归因不复现**：timmie +75pp→+8pp、lan +62.5→+8.3、timaeus +37.5→0，
  12 关相关 r=0.26。“某关的技能特别值钱”撤回。
- 同臂同键跨日漂移：29/48→24/48（p=0.40），所以原结果不是“换了一天”造成的，
  更像 n=96 的向上波动 + 多重比较。

同一窗口重跑 5 槽 `top5`（2–3 条 stage_specific + 2 条 strategy）：
73/144 vs 空库 64/144，**+6.2pp（p=0.157）**；`top5 → ss_only` **+2.1pp（p=0.380）**。
上午“去掉 strategy 多 +14.6pp”也不复现——层差异同样是噪声。

同窗口 placebo（同 id/条件/长度、跨关换文本）两块合计 240 对：正确文本
125/240 vs placebo 105/240（**+8.3pp，双侧 p=0.047，关聚类 CI [−2.5,+20.8]pp**）；
分块 A +15.6pp（96 对）、B +3.5pp（144 对）；placebo 与空库不可区分
（40/96→36/96，p=0.63）——**增益来自内容本身，幅度 ~+8pp**。

**修订**：负结果的结构是——**技能库整体有约 +5–8pp 的弥散小正效应（三种交付
同区间）、且内容特异（vs placebo +8.3pp，240 对），但达不到“显著 +16.7pp”，
不可逐关归因，也不是层消融能分辨的；50-seed 逐包门禁对这个小效应的功效只有
0.1–0.2（精确 McNemar），所以 0/11 采纳既不证明内容无用，也不证明门禁有效。**
流程/交付负面的结论不变。

## 2026-12-12：按关卡精选相对随机抽没有增益

12 关 × seeds 241–252，144 对/臂，同一窗口（`reports/ablation/selection_20261212.md`）：

| 臂 | 选法 | 3★ |
|---|---|---:|
| 空库 | 不注入 | 62/144（43.1%） |
| `curated` | 计划器按关卡选 2–3 条 | 83/144（57.6%） |
| `random3_a` | 全库随机 3 条 | 84/144（58.3%） |
| `random3_b` | 全库随机 3 条（另一抽） | 77/144（53.5%） |
| `all40` | 全库 40 条 | 78/144（54.2%） |

- 选法之间：curated vs 三个替代臂合并 **−2.3pp（432 对，p=0.47）**；
  两次随机抽彼此 **−4.9pp（p=0.44）**。随机抽与精选只重合 3/30 个槽位。
- 有技能 vs 空库：**+10…+15pp**（p≤0.058），四种选法都一样。
- 全库 40 条（文本量 13×）没有比 3 条更好，也没有更差。

**结论**：自进化流程里“按关卡精选/逐包门禁选型”这一层没有可测价值——
在同一批连贯技能文本里，选哪几条、选多少条都不改变结果；
价值来自“有一组连贯的战术文本”这件事本身。
