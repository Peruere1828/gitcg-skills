# PLAN — 任务设计、验收与排期

> 本文件是本课程项目的**唯一权威**：任务定义、实验分组、统计口径、里程碑。
> 当前状态见 [`docs/STATUS.md`](./docs/STATUS.md)；有效方法见 [`docs/PLAYBOOK.md`](./docs/PLAYBOOK.md)；
> 负结果见 [`docs/failures/`](./docs/failures/)；评测口径见 [`docs/EVAL_PROTOCOL.md`](./docs/EVAL_PROTOCOL.md)。

## 0. 决策记录（追加不改写）

| # | 日期 | 决策 | 理由 |
|---|---|---|---|
| D1 | 2026-10-24 | 主环境选 **PvE 关卡**（16 关 + 三星判定），不用 PvP 脚本池 | 三星是**绝对**判据（不需要论证对手强度），且是**分级**奖励（0–3 星），样本效率远高于胜负 |
| D2 | 2026-10-24 | 智能体 = **LLM 逐决策选动作**；不做决策编译/硬规则 | 牌局决策因素多，固定模板必然漏；改为「库级配对 A/B」来验证技能，而不是逐技能可执行化 |
| D3 | 2026-10-24 | 技能 = **自然语言 description + 元数据**（条件/证据/版本/状态） | 元数据只用于检索与「激活」统计，不参与执行 |
| D4 | 2026-10-24 | 难度：敌人血量 **≤6 → 6，其余 +2**，一次性重链引擎 | 胜率已饱和（99.7%），需要把难度推到「星级有区分度」的区间 |
| D5 | 2026-10-24 | 独立仓库 `gitcg-skills` + 独立 conda env `gitcg-skill`（**无 torch**） | 课程交付物独立；避免与上游强度主线的纯策略口径/引擎构建互相污染 |
| D6 | 2026-10-30 | 统计：**按关配对**为主口径，50 seeds/关 | 关卡间三星率 20.8%–100%，pooled 方差极大；配对可消掉关卡难度差异 |
| D7 | 2026-10-30 | `win_within_rounds` **统一保持 5**（不用 P70 标定值） | 标定显示脚本/参照策略的胜局回合 P70 普遍 >5（blanche 9、chefmao/ellin 7），但**这正说明 5 回合是一个「技能目标」而不是阈值伪影**；把它调松等于取消这项考试。记录标定结果备查，阈值改回 5 |
| D8 | 2026-10-30 | LLM 开启思考模式 `reasoning_effort=low`、`max_tokens=4096` | 用户要求不计 token 成本换质量；`low` 下单次约 8–14 s、约 450 completion tokens（含思考） |
| D9 | 2026-10-30 | 「静态 skill」= **游戏规则 + 手写的简单打牌策略**；「动态 skill」= 同一底座 + 可增删的策略 | 课程要求的分组定义；静态组可复现、不含学到的内容 |
| D10 | 2026-11-01 | 对局决策回退到 `reasoning_effort=none`（`max_tokens=64`）；思考只用于技能提取/反思（`effort=high`, `max_tokens=8192`） | **暂时回退**：off 时 15 completion tokens/次、$0.004/局；on(low) 时 1215 tokens/次、$0.040/局，成本 10× 而无质量证据。重新开启必须以成对 A/B 证明收益 |
| D11 | 2026-11-01 | 运行器提供 `GITCG_LLM_BUDGET_USD` 硬上限：滑动窗口维持 `workers` 局在飞，每完成一局即检查累计 `cost_usd`，触顶后不再启动新局；已在飞的局跑完、已完成的行照常落盘，有预算时 summary 记 `budget_usd` / `spent_usd`，触顶时加 `aborted: "budget"`。上限只对**本次调用**生效：resume / 重跑时 `spent` 从 0 重计，不跨调用累计。`scripts/estimate_cost.py --rows <run>.jsonl` 加 `--games N` 或 `--per-stage-seeds N --stages 16`，从实测逐局成本外推全量 | t5 烧到额度耗尽才停（当日 $7.93）；成本约束必须是运行时门禁而非文档约定 |
| D12 | 2026-11-12 | 引擎数据把「官方角色卡」与「NPC 变体」拆成两张牌：官方 2301/2202 保持版本卡面值（v3.3.0 下 2301=10；v7.1.0 下 11），新增 NPC 变体 9301/9202（13/12，独立技能/状态号段），`ENEMY_ENGINE_IDS` 指向变体 | 全局 `.gts` 血量补丁会污染玩家牌组里的角色卡；理论/实际都是两张牌，拆开后 PvE 难度与角色卡数据各归其位 |
| D13 | 2026-11-12 | 网页调试必须严格复现 `skillloop.run` 评测协议：关卡 TaskSpec、未过滤库、era/expert base、cap16、原顺序、stage_decks/loadout/card_version/特殊规则/NPC policy；移除 web-only 战术/过滤/重排/cap24；新增只读 `/ai-decisions` 监控面板 | 网页只是 human 扮 NPC 的调试接口，必须能忠实观察自进化经验；web-only 行为会让调试点与实际评测不一致 |
| D14 | 2026-11-24 | 决策/复盘 prompt 重构：规则改 wiki 原文并前置、关卡特殊规则与卡组信息进 system、需求/支付分离、候选保底（宣布结束 + 每张手牌）、回放改为公开状态差分；卡池改为引擎内置（不再 pin v3.3.0）；引擎 seed 固定 1..N（0 是 minstd 吸收态） | 旧 prompt 的费用/血量/候选截断会直接误导动作选择；资产 API 下线，pin 与唯一可用卡面文本错配 |
| D15 | 2026-11-24 | `static_v1` 升 v2：修正「装备前两轮才回本」的错误启发；重生成 `reports/loadouts/v2`；旧实验全部作废 | 错误启发直接进入 prompt；库版本必须与 loadout 匹配 |
| D16 | 2026-11-25 | PvE 路径（`skillloop.run` / `npc.eval` / `parked`）给 NPC 座位启用引擎 `alwaysOmni`：每轮初始 8 万能骰 | 游戏内 NPC 规则如此；此前 NPC 掷随机骰，所有历史对局与 prompt 样本失真 |
| D17 | 2026-11-25 | 以 seeds 1–5 三组建立新基线；**旧验收区间（纯脚本 30–45%）作废**，待按新基线重标定 | 现状实测 scripted 63.75%（旧区间来自随机 NPC 骰 + 旧 prompt）；基线见 `reports/baseline_20261125_pve_prompt_v1.md` |
| D18 | 2026-11-25 | 删除 skill 的 rule 层：库/代码/文档全部移除，规则只保留 system 内置文本；`llm_empty` 改为无库 | 规则与 wiki 文本重复、rule 条目从未进入 rich prompt，保留只会造成口径漂移（rule_equipment 与 GAME_RULES_V2 冲突） |
| D19 | 2026-11-29 | 库版本准入只走 `scripts/skill_gate.py`（`skillloop/admission.py`）：两臂从 `history/v{n}.json` 物化、各自重规划 loadout、**顺序**执行；判定=网格完整 + 按关配对 `CI_low > 0`；结论写 `admission.json`，拒绝即回滚；CI 跑 `--verify` | 人工拼两个 run 无法防止「用未过门禁的版本」「错配 loadout」「端点失效导致 0 用量」；`failures/005`（改写退化）需要机器可执行的门禁 |
| D20 | 2026-11-29 | 多轮自进化：评测块固定 seeds 6–10；每轮换新训练块（11–15、16–20、…）避免「训练块已学会、无新失败」；同一时刻 LLM 并发 ≤2；本轮总预算 $5，逐轮记账 | 固定 1–5 时 v6 已 76%，第二轮无新信号（`failures/005`）；新训练块与固定评测块分离，既不污染评测又可持续获得失败样本 |
| D21 | 2026-12-03 | Qoder 接入：对局走 Agent SDK daemon（`effort=none`、并发 8、每请求独立 system、`tools:[]`）；抽取走同一 bridge（`effort=high`）；自进化分析走 SDK agent + workspace-only MCP（只读仓库/脚本化 `npc.eval`/提案）；npm 与 CN CLI 只在 `tools/qoder/`，PAT 从 research 区域复制到 `.secrets/qoder_pat` | Qoder 无 `temperature`、只返回 credits，旧端点数字不可配对；gate/入库规则不变。实测 2 局 38 次调用 0 错误、8 并发 2.76 s、`gitcg_run` 真实实验 exit 0；见 `reports/qoder_integration_20261203.md` |
| D22 | 2026-12-03 | Qoder 自进化改为**固定 20 训练 seeds（11–30）+ 固定 50 验证 seeds（41–90）× N 轮**：每轮训练用当前库重跑 `--trace --trace-views`；验证只把上一轮 50-seed **聚合**（n/3★率/objective failures）喂给下一轮，逐 seed outcome 和 trace 都不进 agent；`read_trace` 去重后至少覆盖训练集一半以上（20→11）；agent 显式 `--context-window 400000` | 10-trace v5 的 10 局训练只有 3 个 3★，且验证/最终评测混在一起；$15 提案的 10 训练/20 验证又过小。固定 20/50 可在同一台机器上做 3 轮迭代，同时把验证信息限制为聚合，避免 v3 的 per-seed outcome leakage。三轮 chefmao 结果：C1 10/50（p=0.2905）、C2 7/50、C3 7/50（最终 p=0.6128），均未采纳；见 `reports/qoder_fixed20_fixed50_3rounds_20261203.md` |
| D23 | 2026-12-03 | 在 D22 上增加：① agent 注入完整 **skill 修改历史**（每版正文 + accepted）；② 候选长度上限 **16000 字符 / 4096 估算 token**，对局 prompt `DESCRIPTION_LIMIT` 同步 16000；③ **验证通过才更新 skill，否则保持当前库**；④ 3 轮结束后在**新 50 seeds 91–140** 做最终评测 | 只给当前库会让 agent 重复写被拒绝的规则；300 字符上限限制了多分支 playbook，且 60 字符注入会截断长技能。三轮：C1 8/50（p=0.5）、C2 12/50（p=0.1796）、C3 5/50（p=0.8062），全部拒绝，库保持 v6；最终 91–140 fresh base 11/50（同库同 seeds 历史行 6/50，Qoder 无 temperature）。见 `reports/qoder_history_longskill_3rounds_20261203.md` |
| D24 | 2026-12-09 | 自进化判定用**库消融（Qoder 三臂 + 历史 static）**：Qoder `effort=none`，16 关 × fresh seeds 201–212（12 seeds/关，192 局/臂），臂 = `llm_empty` / `dynamic` v6 / `placebo`（stage_specific 的 name+description 跨关交换，同 id/条件/总文本预算）/ `static`；主指标 `three_star`（不是 `stars==3`；`swan` 只有 2 个目标）；同 provider 内按 `(stage,seed)` 配对，另报非配对两比例检验。`scripts/build_placebo_library.py`、`scripts/analyze_ablation.py`、`scripts/run_ablation.sh` | DeepSeek 上 v6 的 +10.6pp（p=0.003）可能只是 provider 特定；Qoder 无 temperature，seed 不锁轨迹；必须用 placebo 把“文本内容”从“多一段 prompt”中分离。结果：`llm_empty` 118/192 vs `dynamic` 121/192，Δ+1.6pp（McNemar p=0.392/0.784，CI [−9.7,+12.8]），有 stage_specific 的 12 关 +0.7pp（p=1.0）；placebo 96 对 empty 44 / dynamic 46 / placebo 43（3★ 差 −1.0/−3.1pp，p≥0.74）；effort=low 同 seeds empty 8/8 vs dynamic 8/8（d10=d01=0）。**DeepSeek 的 +10.6pp/+15pp 不跨 provider 复现**；11 个 Qoder 包 0 采纳。结论：自进化作为一般结论**不是正面结果**。见 `reports/self_evolution_verdict_20261209.md` |
| D25 | 2026-12-10 | 三项诊断（规则理解 / 注入机制 / 自进化流程）：① 25 题规则卷，`GAME_RULES_V2` 在/不在 system、`none`/`low` 均 25/25；② 同 96 对：`empty` 44/96、`top5` 46/96、`top1` 52/96、**`ss_only`（只留 stage_specific、去掉 2 条 strategy）60/96**；`empty→ss_only` **+16.7pp（p=0.0098）**、`top5→ss_only` **+14.6pp（p=0.0144）**；③ timmie 的 2 条 stage_specific 消融：ablated 10/50 vs full 14/50（+8.0pp，p=0.240，拒绝）。 | 负结果不是“模型看不懂规则”或“技能无用”：prompt 足够；只用 stage_specific 注入显著为正（+16.7pp，p=0.0098），5 槽里的 2 条通用 strategy 把它压制到 +1.6pp；50-seed 门禁对 +8pp 功效约 0.2–0.3，检不出真实的小效应。D24 的结论精确化为“学习内容正面、流程/交付负面”；见 `reports/ablation/diagnostics_20261210.md` |
| D26 | 2026-12-10（晚） | `ss_only` 的 held-out 复制：12 关 × seeds 209–220、与空库同窗口各 144 局。3★ `ss_only` 76/144（52.8%）vs `empty` 64/144（44.4%），**+8.3pp，d10=18/d01=30，单侧 p=0.0557**，关聚类 95% CI [+2.1,+14.6]pp；按 α=0.025 不显著。原 96 对 +16.7pp（p=0.0098）的关聚类 CI 仅 [−2.1,+35.4]pp，两块合并点估计 **+11.7pp（95% CI [+4.0,+18.4]）**。**逐关效应不复现**：timmie +75pp→+8pp、lan +62.5→+8.3、timaeus +37.5→0，12 关相关 r=0.26。同臂同键（seeds 209–212）跨日漂移 29/48→24/48（d10=14/d01=9，p=0.40），排除“跨日漂移造出 16.7pp”。同窗口 5 槽 `top5` 73/144 vs 空库 64/144：+6.2pp（p=0.157，关聚类 CI [−4.9,+17.4]），`top5→ss_only` +2.1pp（p=0.380）→ **层差异不成立，“strategy 层是 drag”撤回**。同窗口 placebo（同 id/条件/长度、跨关换文本）两块合计 240 对：ss_only 125/240 vs placebo 105/240，**+8.3pp（d10=56/d01=36，双侧 p=0.047，关聚类 CI [−2.5,+20.8]pp）**；分块 A +15.6pp（96 对）、B +3.5pp（144 对）；placebo vs 空库 40/96→36/96（−4.2pp，p=0.63）→ 内容特异、幅度 ~+8pp、非文本长度。精确 McNemar 功效（单侧 α=0.025，不一致率 0.38）：50 seeds 对 +8/+11pp 为 0.09/0.19，96→0.18/0.38，240→0.44/0.80。 | **D25 的“显著正效应 / stage 级归因 / strategy 层是 drag”作废**：技能库整体是小正效应（~+5–8pp、三种交付同区间、弥散），不是 +16.7pp 的显著效应，也不是层消融能分辨的效应；50-seed 逐包门禁对这个小效应功效不足，所以 0/11 采纳不能当作“内容无用”的证据，也不能当作“门禁有效”的证据。“流程/交付负面”的结论不变；见 `reports/ablation/replication_20261210.md` |
| D27 | 2026-12-12 | 选技能方式的 5 臂块（12 关 × seeds 241–252，144 对/臂，同一窗口）：`empty` 62/144、`curated` 83/144、`random3_a` 84/144、`random3_b` 77/144、`all40` 78/144。选法之间无可检出差异（curated vs 三个替代臂合并 −2.3pp，432 对，p=0.47；两次随机抽差 −4.9pp，p=0.44），但有技能 vs 空库全部 +10…+15pp（p≤0.058）。随机抽与精选只重合 3/30 槽、每关文本预算相同（645 vs 652 字符）。 | **“按关卡精选”没有价值**：在同一批连贯技能文本里换哪几条不重要；起作用的是连贯文本本身。工程上可以直接随机取 2–3 条，省掉 loadout 计划与逐包门禁的选型成本；全库 40 条也没有额外收益。见 `reports/ablation/selection_20261212.md` |
| D28 | 2026-12-13 | 混合思考 4 臂（12 关 × seeds 253–264，144 对/臂）：`plain` 81/144、`round_plan` 85/144（+2.8pp，p=0.65）、`plan_low` 121/144（+27.8pp，p=2.3e−8）、`low` 141/144（+41.7pp）。成本 0.91/0.97/3.35/32.18 credits/局；墙钟 445/450/617/1271 s/局。 | **思考是主动因素**：没有思考的每轮计划文本（`round_plan`）几乎无效；每轮一次 low 思考拿到全程思考 2/3 的收益、约 1/10 的额外 credits。`plan_low → low` 只多 +13.9pp 却多 10× credits。见 `reports/ablation/thinking_20261213.md` |
| D29 | 2026-12-13 | 技能 × 思考交互：同一批键去掉技能库。`none` +14.6pp（241–252 块）→ `plan_low` +4.9pp（121/144 vs 114/144，p=0.32）→ `low` **0.0pp**（69/72 vs 69/72，d10=d01=0）。无技能更贵（6.90 vs 3.35；40.52 vs 32.18 credits/局）。 | **技能与思考是替代关系**：思考越高，技能边际越小；全程思考时技能为 0。部署上先加每轮思考，再考虑技能库；技能只在不能思考的设定里有价值。见 `reports/ablation/interaction_20261213.md` |
| D30 | 2026-12-21 | 用 OpenCode Go `hy4-flash`（provider `opencode_go`，`temperature=0`）替代 Qoder 复现 `reports/experiments_final_conclusions_20261220.md` 的 provider 相关结论：12 个有 stage_specific 的关卡，主块 seeds 241–252（n=144/臂），`plan_low` 241–246（n=72），`low` 241–242（n=24）；驱动 `scripts/run_hy4_replication.sh`、汇总 `scripts/summarize_hy4.py`、报告 `reports/hy4_replication_20261221.md`。结果：规则卷含规则 25/25、去规则 20/25；static 48.6% < curated 61.8%（p=0.011）；选法间互差 ns、all40 无增益且更贵（$0.0137 vs $0.0049/局）；4 个选法技能臂相对 empty 平均 +5.4pp（CI [−1.2,+11.5]，仅 top5 +11.8pp p=0.019），curated vs placebo +1.4pp ns（内容特异性未复现）；`plan_low` +15.3pp（p=0.019）、`low` +29.2pp（n=24 p=0.016）；`round_plan` 全块 +7.6pp（p=0.061）/6 种子 +12.5pp（p=0.022），与 plan_low 仅差 +2.8pp ns；`plan_low` 档技能 +22.2pp（p=0.0037），技能与思考呈互补而非替代，仅 full low 天花板一致（95.8% vs 91.7%，low 臂 9–11% 调用超时错误）。 | Qoder 结论不能跨 provider 直接迁移：选法结论与思考主效应方向复现，但技能效应大小与内容特异性、round_plan 价值、plan_low×技能交互在 `hy4-flash` 上不同；按 provider 分别验证。 |

## 1. 任务定义

```
task = (stage, deck, seed)
自然语言: "在【{关卡名}】使用【{牌组}】三星通关：{目标1}、{目标2}、{目标3}。"
成功判据: stars == 3  且  error == 0  且  truncated == 0
```

- 16 关，敌人由确定性 `NpcPolicy`（greedy + rotation）驱动，玩家恒为先手；
- 失败判据：未三星（含未通关、目标未达成、超回合）；
- 评测牌组由 `configs/stage_decks.json` / loadout 固定；卡池 = 引擎内置（`configs/engine.lock`），
  时代牌组只描述牌组来源，不再 pin 引擎版本。`configs/pools/` 的旧池仍用于历史实验/对照。

## 2. 难度标定（D4）

血量补丁（`engine-overlay/` + `configs/npc/`，脚本 `scripts/patch_npc_hp.py`）：

| 原 HP | 新 HP |
|---|---|
| 3–4 | 6 |
| 8 / 9 / 10 | 10 / 11 / 12 |

标定流程：
1. 重链引擎 → 装进 `gitcg-skill` env；
2. 用**已知手写目标策略**（`npc/contestant.py`）跑 24 seeds/关，得到回合数分布；
3. 每关 `win_within_rounds` 取该分布的 **P70**（难关可放宽到 P80）；
4. **阈值保持 5（D7）**，不做放宽；标定结果只作为「难度画像」存档
   （`reports/calibration/thresholds.json`）：脚本/参照策略的胜局回合 P70 为 6–9，
   说明 5 回合本身就是一个需要**主动加速**的技能目标。
5. 验收区间：纯脚本组 **30–45%**、参照组 **35–50%**，且**未饱和**（留 ≥50pp 空间）。
   > 2026-11-25：该区间作废（D17）。新基线下 scripted 63.75%，需按新骰/新 prompt 重标定。

> 2026-11-12（D12）：血量只作用于 **NPC 变体**（9301/9202）；官方角色卡
> 2301/2202 使用引擎内置卡池的卡面值。上表的「原 HP → 新 HP」读作
> 「NPC 敌人原 HP → NPC 变体 HP」。

## 3. 技能（Skill）

```json
{
  "skill_id": "speed_stage_equip_cap",
  "skill_name": "速通关卡：装备最多 1 张",
  "description": "当关卡目标包含「N 回合内胜利」时，第二张装备牌的节奏损失大于收益……",
  "conditions": {"objective_types": ["win_within_rounds"], "round_max": 5, "enemy_tags": ["monster"]},
  "layer": "stage_specific",
  "evidence": {"library_version": 4, "games": 320, "delta_three_star": 0.06, "ci_low": 0.01},
  "version": 2, "status": "active", "source_games": ["timmie:1001", "wagner:1007"]
}
```

**分层**：`strategy`（跨关策略）→ `stage_specific`（关卡特化）；游戏规则不在库里，只在 system 的 `GAME_RULES_V2`。

## 4. 自进化机制

| 机制 | 做法 | 回答课程里的哪个问题 |
|---|---|---|
| **库级配对门控** | 候选技能成一个库版本 v_{n+1}；与 v_n 在**同一批 seeds** 上配对比较；三星率 CI 下界 > 0 才采纳 | 「什么经验该成为 Skill」 |
| **批量更新** | 每 20 局（可调）触发一次提取+门控，而不是每局 | 「Skill 什么时候该更新」 |
| **分层组织** | 策略层按条件检索；特化层优先级最高（规则不在库内，始终在 system） | 「多个 Skill 如何组织」 |
| **激活日志 + 消融** | 每条技能记录被检索/被引用的决策数；长期零激活或消融为负 → 退役 | 「错误 Skill 如何淘汰」 |
| **冲突处理** | 条件重叠且方向相反的技能强制 A/B，输者 `degraded` | 课程示例「冲突处理」 |

## 5. 实验

四组的**唯一变量是技能库**；LLM 组使用同一智能体、同一提示词骨架、同一候选顺序。

| # | 组名 | 技能库 | 内容 |
|---|---|---|---|
| ① | `scripted` | 无 | `expert:<deck>`（无目标注入，无 LLM）；参照天花板：`npc/contestant.py`（历史 74.7%） |
| ②′ | `llm_empty` | 无（规则在 system `GAME_RULES_V2`） | LLM + **仅游戏规则**；不加载技能库，不用 loadout |
| ② | `static` | `data/skills/static_v1`（10 strategy，v3） | LLM + 游戏规则 + 手写静态策略；可用 `reports/loadouts/v2` |
| ③ | `dynamic` | `data/skills/dyn_v4`（10 strategy + 28 stage_specific，v5，随轮次演进） | LLM + 游戏规则 + 动态策略；可用 `reports/loadouts/v4`，自演化 |

> `llm_empty` 不是「无提示词」：规则始终由 system 的 `GAME_RULES_V2` 注入（规则不在技能库里），
> 用于隔离「LLM + 规则」与「LLM + 规则 + 策略」的差别。`--library` 只能覆盖 static/dynamic；
> `--loadout` 只对 static/dynamic 生效。

**因子实验（≥3 个）**：更新门控（每局/每 20 局/配对门控）、检索 top-k（1/3/5/8）、
技能表示（自然语言 / 结构化 JSON / 两者）、泛化（留出 6 关）。

**预注册**：留出关卡上的三星率按关配对 Δ，`CI_low > 0` 才算有效；零结果照实写进 `docs/failures/`。

## 6. 里程碑

| 阶段 | 交付 | 验收 |
|---|---|---|
| M1 环境与标定 | 新仓库 + 独立 env + 血量重链 + 阈值重标 | 手写策略 60–75%，脚本组 15–35% |
| M2 静态组 | 静态策略库 + 检索 + LLM 智能体 + ② 组跑通 | 24 seeds/关筛选表 |
| M3 动态组 | 提取/门控/退役闭环 | ③ vs ② 按关配对 |
| M4 因子与泛化 | 4 个因子 + 留出关卡 | 曲线/表格 + 原因分析 |
| M5 报告与演示 | 综述 + 技术创新报告 + 演示 | 课堂检查 |
