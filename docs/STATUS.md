# STATUS — 当前状态（2026-11-24）

> 只写「现在有效」的事实；历史结果见 [`../reports/`](../reports/)，负结果见 [`failures/`](./failures/)。
> 任务与验收见 [`../PLAN.md`](../PLAN.md)，统计口径见 [`EVAL_PROTOCOL.md`](./EVAL_PROTOCOL.md)。

## 1. 仓库与环境

| 项 | 状态 |
|---|---|
| 仓库 | `~/projects/gitcg-skills`，从上游 `genshin-GITCG@98b4dfa` 快照（2026-10-28） |
| 环境层 | `envs/ reps/ npc/ coach/ agents/ eval/ common/ web/ configs/ engine-overlay/` 原样快照 |
| conda env | `gitcg-skill`（Python 3.12，`gitcg==0.21.0`，numpy，pytest；**无 torch**） |
| 算力 | 本机 6C/12T；实验限 6–8 worker，`OMP_NUM_THREADS=1` |
| LLM | OpenAI 兼容端点，模型 `deepseek-v4.1-flash`；`temperature=0`，对局 `reasoning_effort=none`；**2026-11-29 key 已更换并验证**（`probe_llm` 3/3，0 错误） |

## 2. 引擎与血量

- 引擎已重链并装入 `gitcg-skill`，overlay + NPC 变体生效，版本记入 `configs/engine.lock`。
- **官方角色卡** 2301/2202 跟随引擎内置卡池（`configs/engine.lock`：最新卡池，2301=11）。
- **NPC 变体** 9301/9202 承载 13/12 难度血量；血量规则「≤6→6，其余 +2」，
  审计快照 `configs/npc/hp_table.json`（19 类敌人 / 16 关）。
- 网页调试严格对齐 `skillloop.run`：关卡 TaskSpec、未过滤库、era/expert base、cap16、
  原顺序、`stage_decks`/loadout/`card_version`/`stage_rules`/NPC policy；人类执 NPC，
  `/ai-decisions` 监控 AI 引用。入口 `bash scripts/serve_web_demo.sh`。
- NPC 座位按游戏内规则置 `alwaysOmni`（`game.set_attr`，每轮初始 8 万能；NPC policy 不重掷，重掷策略不打破该规则）。

## 3. 评测口径

- **16 关**；每关牌组固定于 `configs/stage_decks.json`（era 牌组）。
- **按关配对**比较；建议 **50 seeds/关**（先 3–5 seeds 冒烟）。
- 主指标：**三星率**；次指标：逐目标达成、LLM calls/局、token/局。
- 只在同 `stage / deck / card_version / stage_rules / loadout` 下比较。
- 卡池 = 引擎内置（`configs/engine.lock`），不 pin 旧版本。启用关卡特殊规则 `--stage-rules`。
- 每局记录 `stage/seed/deck/group/library_version/model/prompt_version/system_hash`；
  原始 JSONL 落 `data/`，聚合摘要进 `reports/`。成本门禁见 `EVAL_PROTOCOL.md §6`。

## 4. 四组（新口径）

| 组 | 策略 | 技能库 | loadout | 说明 |
|---|---|---|---|---|
| `scripted` | 固定脚本，无 LLM | — | — | 免费基线（expert/era base） |
| `llm_empty` | LLM + **仅游戏规则** | 无（规则在 system） | — | 不加载技能库 |
| `static` | LLM + 规则 + 静态 skill | `data/skills/static_v1`（10 strategy，v3） | `reports/loadouts/v2`（可选） | 规则 + 静态经验 |
| `dynamic` | LLM + 规则 + 动态 skill | `data/skills/dyn_v4`（10 strategy + 30 stage_specific，**v6**；v7 被入库门禁拒绝） | `reports/loadouts/v4`（随库重建） | 规则 + 进化经验；版本以 `data/skills/dyn_v4/admission.json` 的 `current` 为准 |

规则（含 target/objective 判定文本）不在技能库里，唯一来源是 system 的 `GAME_RULES_V2`；
`static_v1` / `dyn_v4` 都不含 `rule` 层。

`contestant` 仅作参照，不在四组内。

`static` 的 loadout 只含 strategy 层（每关 1–3 条）：规划器不再产出 rule/`规则_目标_*` pin，
运行时即使遇到也会丢弃；`reports/loadouts/{v2,v4}` 里仍带旧 rule pin 的是**历史文件**（未重新生成）。
`static` 与 `llm_empty` 的差异只剩 `static_v1` 里的 10 条策略。

- loadout 不含 rule pin；逐局行 `injected_skills` 才是**实际注入**，`pinned_skills` 只是请求集。

### 4.1 当前基线（2026-11-25）

**当前基线（`v13`，队伍元素重掷 + 无 rule 层 + 对局历史），seeds 1–5**：

| 组 | 三星 | 三星率 | 平均星 | 成本 |
|---|---|---|---|---|
| `scripted` | 51/80 | 63.75% | 2.263 | $0 |
| `llm_empty`（无库） | 53/80 | **66.25%** | 2.487 | $0.373 |
| `static`（每关 5 条策略） | 50/80 | **62.50%** | 2.362 | $0.318 |

重掷改为「只留万能 + 我方角色元素」后（`skillloop/reroll.py`），两组都提升了约 11pp：
`llm_empty` vs `v12` 配对 +12/−3（p=0.035），`static` +14/−2（p=0.004）。
`static` 仍略低于 `llm_empty`（净 −3，p=0.55，不显著）。见
[`failures/strategy-pins-hurt.md`](./failures/strategy-pins-hurt.md)。

**旧重掷（`v12`，全弃）**，仅作对照：

| 组 | 三星 | 三星率 | 成本 |
|---|---|---|---|
| `llm_empty` | 44/80 | 55.00% | $0.370 |
| `static` | 38/80 | 47.50% | $0.398 |

**旧 prompt（v10，`rules_v1`、无历史）seeds 1–5**，仅作对照：

| 组 | 三星 | 三星率 | 成本 |
|---|---|---|---|
| `llm_empty` | 45/80 | 56.25% | $0.389 |
| `static` | 47/80 | 58.75% | $0.306 |

**评测块 seeds 6–10**（`v13` 口径；动态组样本外评测）：

| 组 | 三星 | 三星率 | 成本 |
|---|---|---|---|
| `scripted` | 41/80 | 51.25% | $0 |
| `static` | 40/80 | 50.00% | $0.317 |
| `llm_empty` | 50/80 | 62.50% | $0.334 |
| `dynamic` r1（v6） | 58/80 | **72.50%** | $0.316 |
| `dynamic` r2（v7） | 51/80 | 63.75% | $0.312 |

第一轮对 static 22 胜 4 负（p=0.0005）；第二轮原地改写后掉回 llm_empty 水平
（对 v6 5 胜 12 负），见 [`failures/dynamic-round2-regression.md`](./failures/dynamic-round2-regression.md)
与 [`../reports/dynamic_v13_rounds.md`](../reports/dynamic_v13_rounds.md)。

**入库门禁（2026-11-29）**：`scripts/skill_gate.py`（实现 `skillloop/admission.py`）是库版本
唯一的准入路径——两臂从 `history/` 物化、各自重规划 loadout、顺序执行（同时在飞 LLM 请求 ≤2），
网格完整且 `CI_low > 0` 才写进 `data/skills/dyn_v4/admission.json`。v6→v7 用归档 n=80 复算：
Δ=−0.0875，95% CI [−0.190, +0.015] → **拒绝**，`library.json` 已回滚到 v6（`current=6`）；
CI 跑 `--verify` 从 ledger 重算每条结论。无模型用量/有 client error 的轮次记为 `invalid`
（失败见 [`failures/006`](./failures/gate-zero-cost-run.md)）。
**2026-12-01 试点（lan，1 关，$2.94）**：链路（训练→抽取→验证→评测→回滚/verify）全部可用；
候选 v12 在 20 seeds 上两次 +0.30，100 seeds 上只有 +0.06（p=0.14，未确认）；
v10 的 lan 包 100 seeds 上 −0.13（有害）、chefmao +0.04（无效）。
**Phase 1 暂不启动**。见 [`../reports/pilot_20261130.md`](../reports/pilot_20261130.md) 与
[`failures/007`](./failures/small-sample-targeted-candidate.md)。

**自进化 campaign（2026-11-29，4 轮，$4.09）**：训练块每轮更新（11–15、16–20、21–25、26–30），
评测块固定 6–10。4 个候选全部被门禁拒绝：v8 −0.0125、v9 −0.0625、v10 **+0.0625**
（CI [−0.022, +0.147]）、v11 +0.0125；`current` 仍为 **v6**。
靶向抽取（只对训练块 3★<60% 的关卡写候选）把 18 条混改缩到 8 条，v10 净 +5 局但仍未过线。
见 [`../reports/evolution_campaign_20261129.md`](../reports/evolution_campaign_20261129.md)。

换 key 后的独立实跑（seeds 11–12，2 workers，真实模型，两臂 `llm_errors=0`，$0.27）：
Δ=−0.0625，95% CI [−0.154, +0.029]，32/32 对——方向与 n=80 一致，见
[`../reports/gate/dyn_v4_v6_vs_v7_seed11_12/gate.md`](../reports/gate/dyn_v4_v6_vs_v7_seed11_12/gate.md)。

**旧重掷下的评测块**（`v11`，仅历史对照）：

| 组 | 三星 | 三星率 | 成本 |
|---|---|---|---|
| `scripted` | 41/80 | 51.25% | $0 |
| `llm_empty` | 36/80 | 45.00% | $0.303 |
| `static` | 41/80 | 51.25% | $0.294 |
| `dynamic` r1（v3） | 39/80 | 48.75% | $0.297 |
| `dynamic` r2（v4） | 39/80 | 48.75% | $0.300 |

两块难度差异很大（scripted 63.75% → 51.25%），**跨块不可比，只做组内配对**。
动态两轮都没有可测收益：r2 vs static 净 −2（p=0.81）、r2 vs r1 净 0（p=1.00）；
r1 在训练块 +4 局、评测块 −2 局（样本内乐观）。
完整口径、逐关表、验证证据（样本逐字节、泄漏审计）与成本见
[`../reports/prompt_overhaul_20261125.md`](../reports/prompt_overhaul_20261125.md)；
动态两轮见 [`../reports/dynamic_rounds_20261125.md`](../reports/dynamic_rounds_20261125.md)。
原始数据 `data/runs/v10_*` / `v11_*` / `v12_*` / `v13_*`（未入库，勿删）。
**重掷策略一变，所有旧对局作废**：`v13` 之前的结果都不能与新策略混用。
**早于本基线的一切胜率/门控结论作废**，包括 NPC 随机掷骰时期的全部 replay 与报告。

### 4.2 Qoder provider（2026-12-03）

| 项 | 状态 |
|---|---|
| 接入 | `tools/qoder/bridge.mjs`：Agent SDK daemon，OpenAI 兼容，只绑 `127.0.0.1:8791`；`tools/qoder/cli-bridge.mjs` 是官方 CLI 兜底（8792） |
| **三项诊断 + held-out 复制（2026-12-10）** | ① 规则题 25/25（`GAME_RULES_V2` 在/不在 system、`none`/`low`）→ **prompt 不是瓶颈**；② 原 96 对：`empty` 44/96、`top5` 46/96、`top1` 52/96、`ss_only` 60/96（+16.7pp，p=0.0098）；但 **seeds 209–220、同窗口 144 对上只有 +8.3pp**（`ss_only` 76/144 vs `empty` 64/144，p=0.056，关聚类 95% CI [+2.1,+14.6]pp），两块合并点估计 **+11.7pp（CI [+4.0,+18.4]）**；**逐关归因不复现**（r=0.26，timmie +75pp→+8pp，lan +62.5→+8.3）→ 撤回“某关的技能特别值钱”；同臂同键跨日漂移 29/48→24/48（p=0.40）；同窗口 `top5` 73/144（+6.2pp，p=0.157）、`top5→ss_only` +2.1pp（p=0.380）→ **层差异是噪声，撤回“5 槽 strategy 是 drag”**；同窗口 placebo（同 id/条件/长度、跨关换文本）两块合计 **240 对：`ss_only` 125/240 vs placebo 105/240 → +8.3pp（d10=56/d01=36，双侧 p=0.047，关聚类 CI [−2.5,+20.8]pp）**；分块 A +15.6pp（96 对，p=0.017）、B +3.5pp（144 对，p=0.60）；placebo vs 空库 40/96→36/96（p=0.63）→ **内容特异、幅度 ~+8pp**；③ timmie 2 条 stage_specific 消融 +8.0pp、p=0.240 → 精确 McNemar 功效：50 seeds 对 +8–12pp 只有 0.1–0.2，240 seeds 才 0.8。结论：**技能库整体有小正效应（vs 空库 +8.3pp；vs placebo +8.3pp（240 对）且 placebo≈空库 → 内容特异）；层差异与逐关归因是噪声；流程/交付负面**；见 [`../reports/ablation/replication_20261210.md`](../reports/ablation/replication_20261210.md) |
| **技能 × 思考（2026-12-13）** | 同一批 (关, 种子) 去掉技能库：`none` +14.6pp（57.6% vs 43.1%，p=0.0065）→ 每轮一次 `low` 思考 **+4.9pp**（121/144 vs 114/144，p=0.32）→ 全程 `low` **0.0pp**（69/72 vs 69/72，d10=d01=0）。全程思考下 12 关里 10 关双方满分。无技能更贵（plan_low 6.90 vs 3.35；low 40.52 vs 32.18 credits/局）。**技能与思考是替代关系；先买思考再买技能**。见 [`../reports/ablation/interaction_20261213.md`](../reports/ablation/interaction_20261213.md) |
| **混合思考（2026-12-13）** | 12 关 × seeds 253–264，144 对/臂，同一 loadout：`plain` 81/144（56.2%）、`round_plan`（每轮写 note、不思考）85/144（59.0%，+2.8pp，p=0.65）、**`plan_low`（每轮一次 low 思考、路线进 user prompt）121/144（84.0%，+27.8pp，p=2.3e−8）**、`low`（全程思考）141/144（97.9%，+41.7pp）。成本 0.91 / 0.97 / 3.35 / 32.18 credits/局，445 / 450 / 617 / 1271 秒/局。**思考本身是主动因素，写计划文本不是**；每轮想一次拿到 2/3 收益、约 1/10 的额外成本。见 [`../reports/ablation/thinking_20261213.md`](../reports/ablation/thinking_20261213.md) |
| **选技能方式（2026-12-12）** | Qoder `none`，12 关 × seeds 241–252，144 对/臂，同一窗口：`empty` 62/144（43.1%）、`curated` 83/144（57.6%，+14.6pp）、`random3_a` 84/144（58.3%，+15.3pp）、`random3_b` 77/144（53.5%，+10.4pp）、`all40` 78/144（54.2%，+11.1pp）。**选法之间无差异**：curated→random3_a +0.7pp（p=1.0）、→random3_b −4.2pp（p=0.48）、→all40 −3.5pp（p=0.58），合并 −2.3pp（432 对，p=0.47）；两次随机抽本身差 −4.9pp（p=0.44）。**有没有文本才重要**：4 个有技能臂全部 +10…+15pp。随机抽与精选只重合 3/30 槽、文本预算相同；见 [`../reports/ablation/selection_20261212.md`](../reports/ablation/selection_20261212.md) |
| **库消融（三臂 + placebo，2026-12-09）** | Qoder `none`，16 关 × seeds 201–212：`llm_empty` 118/192（61.5%）vs `dynamic` v6 121/192（63.0%），Δ=+1.6pp，精确 McNemar p=0.392/0.784，分关 t-CI [−9.7pp,+12.8pp]；有 stage_specific 的 12 关只有 +0.7pp（73→74，p=1.0）。DeepSeek v13 的 +10.6pp / 有技能关 +15pp **不跨 provider 复现**；分关 timmie +6、liusu +3、lan +2 vs marjorie −5、chefmao −3、timaeus −2、wagner −2。**placebo（96 对）**：empty 44/96 vs dynamic 46/96 vs placebo 43/96，3★ 差 −1.0/−3.1pp（p≥0.74），平均星 2.208/2.208/2.062；**effort=low（8 对）**：empty 8/8 vs dynamic 8/8（d10=d01=0），无 headroom。→ 自进化作为一般结论**不是正面结果**；见 [`../reports/self_evolution_verdict_20261209.md`](../reports/self_evolution_verdict_20261209.md) |
| 对局 | `effort=none`，桥并发 8；timmie seeds 11–12，`--workers 8`：38 calls、0 errors、30.9 s、5.977 credits、3★ 1/2 |
| 吞吐 | 同配置 seeds 1–13（13 局）：244 calls、1 次解析回落、5/13 3★、80.4 s、30.2 credits；**同一 seed 的 3★ 会变**（无 temperature） |
| 抽取 | 同一 bridge，`effort=high`；timmie 1 call → 2 candidates，4.10 credits |
| 自进化分析 | `scripts/qoder_evolve.py` + `tools/qoder/evolve.mjs`：16 turns / 232 s / 11.99 credits；强制实验 `gitcg_run` 真实 `npc.eval` exit 0（2.75 s） |
| 小规模自进化 | 2 关（blanche/chefmao）× 5 seeds × 2 轮：R1 blanche +0.05（p=0.5）、chefmao −0.30（p=0.996，方向为负）；R2 blanche +0.05、chefmao +0.20→40 seeds +0.125（p=0.113）；**100 seeds 确认 13/100 vs 14/100（Δ+1pp，p=0.5，拒绝）**，同 40 seeds 重跑 candidate 12/40→7/40（11 个 seed 翻转）→ 旧信号为噪声；**0 采纳**；真实库/ledger 未变（见 [`failures/008`](./failures/008-qoder-small-evolution-package.md)） |
| Prompt v2 | 两阶段：explore（raw tools + diagnosis）→ propose（只写候选）；`write_diagnosis`/`write_proposal` 由 zod+语义校验拦截重复 id、>300 字符、跨关 replaces、无证据 quote。v2 smoke：explore 54.4 s/3.00 credits，propose 37.8 s/2.43 credits，validation ok（旧单阶段 232 s/12.0） |
| Prompt 上下文 | 两阶段都注入 `GAME_RULES_V2`（4031 字符）、`deck_facts`（角色/元素/卡牌计数）、`special_rules_text`、关卡特化、per-stage 统计/case 索引、库内技能正文；phase 2 不再只拿 diagnosis。dry-run 两阶段均含 `【游戏准备】`/`菲谢尔(雷)`/`卯师傅`/`skill_chefmao` |
| 对比式候选 | agent 在 chefmao seeds 16–20 读 0★ seed 19 + 3★ seed 20，写 `winning_line`；1 条 223 字符候选替换 `skill_chefmao`。40 seeds（41–80）base 3/40 vs 5/40，Δ+5pp，d10=2/d01=4，p=0.3438，未采纳；wins 28/28、deaths< 3→5（legacy 是 78→73、13→14） |
| 10 局采样 | 合并 `r1_train`+`r2_train` 的 chefmao（seeds 11–20，10 局，3★ 3/10）；explore 预算提到 4 read_row/4 read_trace/6 board，agent 读 11/13/19/15 四条 trace，写 2 条 186/152 字符候选（替换 `skill_chefmao`/`skill_chefmao_2`），validation ok；40-seed gate 未跑 |
| 140 局语料 | 10 条 traced（seeds 11–20）+ 130 条 outcome-only（smoke 1–10、r1 gate 21–40、100-seed base 41–140）；26/140 3★；预算 4/10/10/10、turns 24；agent 读 8 条 trace，写 2 条 200/191 字符候选（替换 `skill_chefmao`/`8_6_chefmao`）；40 seeds base 3/40 vs 7/40，Δ+10pp，d10=1/d01=5，p=0.1094，未采纳；3★ 3→7、wins 28→24、deaths< 3→7（140 语料含 41–140 的逐 seed 结局，v3 gate 又用 41–80 → outcome leakage，p 可能偏乐观；v5 clean 50-seed p=0.2905） |
| 10-trace v5 / 50 seeds | 10 traces（seeds 11–20）全部读（`write_diagnosis` 硬检查）；1 条 212 字符候选替换 `skill_chefmao`；50 seeds 91–140 base 6/50 vs 9/50，Δ+6pp，d10=5/d01=8，p=0.2905；α=0.025 和 α=0.05 均拒绝；3★ 6→9、wins 42→35、deaths< 6→9 |
| 固定 20 训练 / 50 验证 × 3 轮 | 固定训练 seeds 11–30（20 局 `--trace --trace-views`），固定验证 seeds 41–90（50 局）；R1 训练 3★ 3/20、C1 10/50（p=0.2905），R2 训练 1/20、C2 7/50（p=0.6128），R3 训练 2/20、C3 7/50（最终，p=0.6128）；每轮 agent 读 trace 11/20、11/20、14/20（> 一半），只收到上一轮 50-seed 聚合（无 per-seed outcome/trace）；三次 `context_window=400000`；α=0.025/0.05 均拒绝，未采纳 |
| skill 历史 + 长技能 × 3 轮 | 固定 20 训练 11–30、固定 50 验证 41–90、新 50 最终评测 91–140；agent 注入完整 skill 修改历史（含 rejected 全文）与上一轮聚合；候选上限 16000 字符 / 4096 估算 token，对局 prompt 不再截断。R1 C1 8/50（p=0.5）、R2 C2 12/50（p=0.1796）、R3 C3 5/50（p=0.8062），三轮均拒绝 → **skill 未更新**；最终 91–140 为 base v6 fresh 11/50（历史 base 行 6/50；Qoder 同 seed 翻转） |
| 抽取校验 | `skillloop/proposal.py` 与 Qoder 同规则：重复 `skill_id` 拒绝（不再 `_2`）、>300 字符拒绝、非法 replaces 清空并记 `bad_replaces`；真实 Qoder timmie 抽取 2 candidates / 0 rejected / 0 errors / 4.09 credits（name 24/30，desc 198/146，replaces 同关） |
| 原始数据工具 | `list_games`/`read_row`/`read_trace`/`board_at_step` + `scripts/qoder_inspect.py`；`skillloop.run --trace-views` 持久化 `decision_views`/`decision_meta`，旧行明确降级到 trace |
| 基线对照 | Qoder `llm_empty` 5/20、`static` 7/20（4 关 × seeds 11–15；0 errors；115/108 s；52.7/39.7 credits）；配对 Δ=+0.10，p=0.363，不显著 |
| 记账 | 行/meta：`provider=qoder_sdk`、`credits`、`temperature_control=false`；`admission` 接受 `credits>0` 作为模型用量 |
| 限制 | Qoder 无 `temperature`、tokens=0；**不能与 `deepseek-v4.1-flash` 历史配对**；`max_tokens` 不生效；同一 seed 重跑 3★ 会翻转（chefmao 41–80 重跑 10–11/40），seed 配对不控轨迹 |
| 密钥 | PAT 在 `.secrets/qoder_pat`（0600，gitignored），从 `/home/ubuntuaaa/projects/tmp/key.txt` 复制；npm 包只在 `tools/qoder/`，不进 global |

完整证据与复现命令见 [`../reports/qoder_integration_20261203.md`](../reports/qoder_integration_20261203.md)；
100-seed 扩样与同种子重跑见 [`../reports/qoder_large_sample_20261203.md`](../reports/qoder_large_sample_20261203.md)；
两阶段上下文修复与 40-seed 对比式候选见 [`../reports/qoder_agent_contrastive_20261203.md`](../reports/qoder_agent_contrastive_20261203.md)；
固定 20 训练 / 50 验证 × 3 轮见 [`../reports/qoder_fixed20_fixed50_3rounds_20261203.md`](../reports/qoder_fixed20_fixed50_3rounds_20261203.md)；
skill 历史 + 长技能 3 轮见 [`../reports/qoder_history_longskill_3rounds_20261203.md`](../reports/qoder_history_longskill_3rounds_20261203.md)。

### 4.3 OpenCode Go hy4-flash 复现（2026-12-21）

| 项 | 状态 |
|---|---|
| 配置 | 模型 `hy4-flash` / provider `opencode_go` / `temperature=0`（`temperature_control=true`）；12 个有 stage_specific 的关卡；主块 seeds 241–252，n=144/臂（0 error / 0 truncated）；`plan_low` seeds 241–246，n=72；`low` seeds 241–242，n=24（`low` 9.2%、`low_empty` 11.2% LLM 调用错误）；主实验 1632 局约 $12.68 |
| 产物 | 报告 [`../reports/hy4_replication_20261221.md`](../reports/hy4_replication_20261221.md)、聚合 `reports/hy4/`、驱动 `scripts/run_hy4_replication.sh`、汇总 `scripts/summarize_hy4.py` |
| 规则卷 | 含规则 25/25、with/low 25/25、不含规则 20/25 |
| 3★（n=144/臂） | scripted 46.5%（67/144）、`empty` 56.9%（82/144）、`static` 48.6%（70/144）、`curated` 61.8%（89/144）、`top5` 68.8%（99/144）、`placebo` 63.2%（91/144）、`random3_a` 63.9%（92/144）、`random3_b` 58.3%（84/144）、`all40` 65.3%（94/144）、`round_plan` 69.4%（100/144） |
| 配对结果 | `empty→top5` +11.8pp（p=0.019，关聚类 CI [+2.8,+20.1]）；`curated→static` −13.2pp（p=0.011）；`curated→placebo` +1.4pp ns；选法间互差 ns；`plan_low` vs `plain` +15.3pp（p=0.019，n=72）；`plan_low` vs `plan_low_empty` +22.2pp（p=0.0037，n=72）；`low` vs `plain` +29.2pp（p=0.016，n=24）；`round_plan` vs `curated` 全 144 +7.6pp（p=0.061）、6 种子 +12.5pp（p=0.022）；`low` vs `low_empty` +4.2pp ns |

**结论**：选法与思考主效应方向复现；技能文本增益减弱且内容特异性未复现；`round_plan` 出现正信号、`plan_low` 仍保留技能优势（非替代）；按 provider 分别验证。

## 5. 运行命令（当前有效）

```sh
REPO=~/projects/gitcg-skills
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
export OMP_NUM_THREADS=1
cd "$REPO"
COMMON="--stages all --seeds 50 --workers 6 --stage-decks configs/stage_decks.json --stage-rules"

# scripted（免费）
"$PY" -m skillloop.run --group scripted $COMMON --out data/runs/scripted.jsonl

# llm_empty（无技能库；规则在 system；需预算上限）
GITCG_LLM_BUDGET_USD=... "$PY" -m skillloop.run --group llm_empty $COMMON \
  --out data/runs/llm_empty.jsonl

# static
GITCG_LLM_BUDGET_USD=... "$PY" -m skillloop.run --group static \
  --library data/skills/static_v1 --loadout reports/loadouts/v2 \
  $COMMON --out data/runs/static.jsonl

# dynamic：round 0 从 static_v1 v2 起（dyn_v4），每轮抽取后再评测
#   --library data/skills/dyn_v4 --loadout reports/loadouts/v4
```

- `--seeds 50` 即 seeds 1–50（无逗号时计数从 1 起）。**seed 0 已禁用**：引擎随机数是
  minstd LCG，0 是吸收态，首轮骰子全为冰（`DICE_TYPE_CRYO`）；逗号列表含 0 会直接报错。
  冒烟把 `--seeds` 换成 `3` 或 `3,4,5`。
- 并发：LLM 组 `--workers` 就是同时在飞的 API 请求数。本轮回跑用 4（稳定、无 429）；
  12 线程机器上建议默认 **6**（约 20% 提速），出现 429/超时再降到 4。scripted 可用 6–8。
- `GITCG_LLM_BUDGET_USD` 是**硬上限**（D11）：触顶只停止启动新局，已在飞的局跑完。
  模型与预算写进 run meta；成本先按 `EVAL_PROTOCOL.md §6` 标定再上全量。
- **规则的唯一来源是 system 里的 `prompt_v2.GAME_RULES_V2`**：技能库已无 `rule` 层
  （旧规则库目录已整个删除，见 D18），rich prompt 也不注入任何规则技能。
  `llm_empty` 是**无技能库**组，与 `static` 的规则段完全相同，差异只在 10 条策略技能。
- **旧 run 的 fingerprint 不兼容**：旧 meta 的 `stages` 字段是文件 hash；新代码
  `stages` 是关卡列表、文件 hash 改名为 `stages_file_sha1`。新实验请用新的
  `--out`，不要续跑旧输出。
- 冒烟要核查：无 `no_llm_config` / `unknown card` 错误；prompt 内库内容与
  loadout 版本匹配；`llm_empty` 不加载技能库（库内容为空）；逐局行
  `injected_skills` 与请求的 loadout pin 一致（rule pin 已被丢弃）。

## 6. Prompt（2026-11-24 重构）

- 决策 system 顺序：角色 → 游戏规则（`GAME_RULES_V2`，wiki 原文 34 节，无「特技」）→ 关卡特殊规则 → 当前对局卡组信息（我方角色/技能、对方角色/技能、我方牌组、名词解释）→ 获胜目标与判定 → 候选「预计」优先级说明 → 学习技能 → 输出契约。规则只来自 system 内置文本，技能库里没有 rule 条目。
- 决策 user：进度（第 R 轮；三星轮数上限；对局上限 15 轮；未完成目标）→ 局面（双方角色/能量/附着/装备/状态、骰子、手牌、支援/召唤物、牌堆张数）→ **对局历史（仅 P0 可见信息）** → 合法动作（需求 / 支付 / 目标 / 反应预览 / 引擎结算「预计」）。对局历史由 `skillloop.history.MatchHistory` 生成：上一次决策以来的公开事件（双方技能/反应、我方抽到的牌名、对方抽牌只给张数）＋公开局面差（双方角色 HP/能量/附着/装备/状态/召唤/支援、我方手牌新增与骰子；对方手牌只比张数），最多保留最近 12 行；对方手牌内容与骰面永不进入该段（引擎掩码 id 也不出现）。首次决策没有历史段；脚本回退的决策不写「我方」行。
- 候选上限 16（起手换牌 32，保证 5 张手牌的全部组合可选），保底「宣布结束」与每张手牌至少一个动作；起手换牌按 mask 保留组合（不再折叠成单张）。
- 复盘 system：教练角色 + 同一份游戏规则 + 关卡特殊规则 + 卡组信息 + 目标判定 + 输出要求；user：统计（不含关卡目标）+ 量化（骰子/手牌利用率、元素反应、对方技能频次）+ 失败回放（对应失败计数最大的 objective）+ 三星回放 + 相关技能。
- 回放：骰子元素、每轮双方掷骰、跨轮抽牌内容；换牌显示「弃置「X」→ 获得「Y」」并带真实归属标注（`（LLM 决策）`/`（脚本策略）`；同步 runner 的换牌/选人是 LLM、重掷是脚本，驻留 runner 三者都是脚本）；重掷显示 `[旧池] → [新池]`；所有进手牌的牌都有带名字的抽牌行（NPC 只给张数）；开局起手也打印；`自动支付`、`→ 此后场上` 公开状态差分、`最终`、截断标记；动作的手牌弃置/获得与角色附属来自所选动作的引擎 `preview`（例如 `手牌：弃置「雷楔」；附属「雷元素附魔」`），不靠手牌数量反推。
- 两份样本是**真实调用原文**（`GITCG_LLM_TRACE` 的 `messages` 逐字节落盘）：
  [`../reports/prompts/decision_prompt.md`](../reports/prompts/decision_prompt.md)、
  [`../reports/prompts/reflection_prompt.md`](../reports/prompts/reflection_prompt.md)。
  生成器 `scripts/prompt_samples.py`；禁止手写或二次渲染。
- 抽取输出预算 `max_tokens=32768`；`finish_reason=length` 时同 messages 翻倍重试一次（上限 65536），仍截断则告警跳过。

## 7. 已知限制

- 对方骰子：`skillloop.run` 已用 `full_state_for_agents=True` 从非掩码全量状态读取并显示真实骰子（`骰子N个：<符号串>`）；web 调试端手工构造 `DecisionContext`（`full_state=view`），看不到对方骰子，只显示「引擎视图未提供」。对方手牌两边都只给数量。
- 名词解释对同一名称最多列 2 个**不同**描述（同文去重），每条尽量标来源 `（来自「X」）`——来源是资产库里 description 提到该名词的卡牌/技能/被动，找不到则标「（另一版本）」；资产库没有「状态↔来源」的真实关联，标签是启发式。
- `重击`/`下落攻击` 按 wiki 保留，但当前牌组不使用。
- `dyn_v4` 当前是 **v6**（10 strategy + 30 stage_specific）；v7 已由入库门禁拒绝（见 §4.1），文件保留在 `history/`，`library.json` 已回滚到 v6。更早的动态库产物含已否定的 `strat_equipment_timing` 旧文本，不得用于评测。

## 8. 下一步

1. ~~seeds 1–5 冒烟~~ / ~~评测块 6–10 三组基线~~ / ~~dynamic 两轮~~ 已完成，见 §4.1。
2. ~~dynamic 整库门禁~~ 已实现并用于拒绝 v7（`scripts/skill_gate.py` +
   `skillloop/admission.py`，CI 里跑 `--verify`）。仍未做的是**逐技能**隔离：
   目前一次门禁决定整版（12 条改写 + 2 条新增一起过），所以一条坏改写会连累
   一批好改写；下一步对候选逐条做配对 A/B，只保留 `CI_low>0` 的改动，
   同一 `replaces` 冲突时拒绝后者。**2026-12-10 定量**：50 seeds/关对 +8–16pp
   的功效只有 0.1–0.3，逐技能门禁要 ≥240 seeds/关才有 0.8。
3. ~~`reasoning=none` vs `low` 对照~~：chefmao 已完成（v6，seeds 41–90），
   `none` 7/50 → `low` 47/50（+80pp，McNemar p=9.78e-12，CI [+67.6,+92.4]pp），
   代价约 10× credits / 10× wall time；仍需跨关复测（2026-12-09 起用
   chefmao seeds 201–220 做 empty vs dynamic 的低 effort 消融）。
4. 按 50 seeds/关、4–6 workers 跑配对；门控按 `EVAL_PROTOCOL.md §4`。
5. 任何 prompt 改动：重采两份样本（`reports/prompts/`），并记录 `prompt_version`。
6. Qoder 接入已完成（§4.2）：对局 `effort=none`、抽取/分析 `high`、并发 8。
   chefmao 100-seed 已完成并拒绝（13/100 vs 14/100，p=0.5）；timmie/blanche 暂停。
   后续 Qoder 包级检验需每臂重跑或改用非配对检验（无 `temperature`，seed 不锁定轨迹）；
   Qoder run 必须单独口径，不与旧端点数字配对。
7. **自进化判定（2026-12-10 晚，复制 + placebo 后）**：库 vs 空库是小正效应
   （held-out 209–220：+8.3pp，p=0.056；同窗口 top5：+6.2pp，p=0.157），
   但**内容特异**（vs 同 id/长度、跨关换文本的 placebo，两块 240 对：
   +8.3pp，p=0.047，关聚类 CI [−2.5,+20.8]；placebo 与空库不可区分）；**层差异（strategy 有无）与逐关归因不复现**
   （逐关 r=0.26，top5→ss_only +2.1pp）。11 个 Qoder 包 0 采纳是**验证设计**问题：
   50 seeds/关对 +8–16pp 的功效只有 0.1–0.3。下一步：
   (a) 只注入 stage_specific、每关 1–2 条；
   (b) 门禁改成**跨关合并的弥散效应**检验（每臂 ≥240 seeds），不再逐包 50 seeds；
   (c) 预注册 + Holm；报告关聚类 CI 而不是池化 p。

## 9. 历史

- 2026-11-25：建立新基线（seeds 1–5 三组 + seeds 6–10 四组 + dynamic 两轮，≈ $2.3）。此前所有胜率与门控结论**全部作废**：
  NPC 座位未按游戏规则置 `alwaysOmni`（掷随机骰）、prompt 含错误费用/血量与候选截断、
  卡池 pin 与资产文本错配、seed 0 退化。
- 2026-11-13 及以前的胜率与门控结论**全部作废**。
- 留档见 [`../reports/`](../reports/) 与 [`failures/`](./failures/)。
