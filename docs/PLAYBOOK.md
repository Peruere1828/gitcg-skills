# PLAYBOOK — 有效方法（本项目）

> 只写**已被本项目实验验证**的方法。未验证的候选写在 §3，验证后提升到 §1。
> 旧结论已全部作废；新结论写入 §1 前一律视为「计划」。

## 1. 已验证

（暂无。旧结论已作废（见 `docs/STATUS.md §9`）；新方法验证后写入本节。）

## 2. 稳定的工程实践（与实验结论无关，先行遵守）

| 实践 | 原因 |
|---|---|
| 同种子配对 + 按关聚合 | 关卡间三星率 0–100%，pooled 方差被难度主导 |
| 50 seeds/关做确认、24 seeds 做筛选 | 见 `EVAL_PROTOCOL.md` §3 功效估算 |
| prompt「稳定前缀 + 动态尾」 | 缓存命中价 ¥0.02/M vs 不命中 ¥1/M（50×） |
| 只输出动作 ID，不输出解释 | 输出 ¥4/M，是缓存输入的 200× |
| 跳过只有一个合法选项的决策 | 减少 30–50% 调用 |
| 每条技能带 `conditions` 元数据 | 检索与「激活」统计都需要，但不参与执行 |
| 记录 `prompt_version` + `system_hash`（meta 与逐局行） | 事后归因与断点续跑；`system_hash` 是该局实际 system 前缀的指纹 |
| 规则只在 system，不进技能库 | 规则文本唯一来源是 `GAME_RULES_V2`，避免库内副本漂移/冲突 |
| 重掷按队伍元素：只留万能 + 我方角色元素，其余全弃（`skillloop/reroll.py`） | P0 固定脚本策略，不交给 LLM；避免重投掉本队可用的元素骰 |
| `--seeds` 从 1 起，禁用 0 | 引擎 minstd LCG 的 0 是吸收态，首轮 8 骰恒为 CRYO |
| 卡池 = 引擎内置（`configs/engine.lock`），不 pin 旧版本 | 唯一可用资产目录是 latest，pin 会造成卡面/费用/血量错配 |
| prompt 样本必须来自 `GITCG_LLM_TRACE` 的 `messages` | 二次渲染会与真实调用漂移，无法审计 |
| 抽取 `max_tokens≥32768`，length 时翻倍重试一次 | reasoning 与正文共享预算，8192 会稳定截断到 0 候选 |
| 抽取候选不得改写全局 strategy（单关归纳 → stage_specific） | 全局策略手工维护且无 `conditions.stages` pin；单关建议一旦覆盖会注入所有关卡（见 `docs/failures/extract-overwrote-global-strategy.md`） |
| 库版本升级必须过 `scripts/skill_gate.py`（配对 A/B，`CI_low>0`，网格完整） | 未过门禁的版本会被 CI 的 `--verify` 拒绝；v7 即在此被拒并回滚到 v6（见 `docs/failures/dynamic-round2-regression.md`） |
| LLM 组 `cost=$0` / 两臂逐局结果完全相同 ⇒ 先查端点，不当结论 | key 过期会静默回落 expert，门禁现判 `invalid`（见 `docs/failures/gate-zero-cost-run.md`） |
| Qoder 对局用 SDK daemon、`effort=none`、并发 8；抽取/分析用 `high` | Qoder 默认 effort 极慢；`none` 实测 8 并发 2.76 s/批、0 错误；只返回 credits，行/meta 记 `provider`/`credits`/`temperature_control=false`（`reports/qoder_integration_20261203.md`） |
| Qoder 自进化 agent 用两阶段 + schema | explore 只读原始局/`board_at_step` 写 diagnosis，propose 只写候选；`write_proposal` 拒绝重复 id、>300 字符、跨关 replaces、无 trace/decision 子串的 quote；`--trace-views` 持久化逐决策视图（`reports/qoder_evolution_agent_v2_20261203.md`） |
| 抽取候选走 `skillloop/proposal.py` | 重复 id 拒绝、>300 字符拒绝、非法 replaces 清空并记 `bad_replaces`；结构化抽取与 Qoder 共用同一套语义规则 |
| Qoder 包级检验不能只做单次 seed 配对 | 无 `temperature`，同 seed 重跑会翻转 ~25% 的 3★（chefmao 41–80：candidate 12/40→7/40，11 个 seed 翻转）；100 seeds 只对 ≥15pp 效应有 ~75% 功效。每臂重复 k 次取平均，或改用非配对检验（`reports/qoder_large_sample_20261203.md`） |
| 两阶段 agent 喂同一套上下文 | phase 1 只看 stage slug/notes、phase 2 只看 diagnosis 会写出与牌组/规则脱节的技能；两阶段都注入 `GAME_RULES_V2` + `deck_facts` + `special_rules_text` + 库内技能正文，phase 2 还要 per-stage 统计/case 索引（`reports/qoder_agent_contrastive_20261203.md`） |
| 主指标用 `three_star`，不用 `stars==3` | `three_star` = 达成全部目标；`swan` 只有 2 个目标，2 星即达标。v13 的三臂分析若用 `stars==3` 会每臂少算 9 局 |
| 库的效应按 provider 分别验证，不跨 provider 迁移/配对 | DeepSeek v13 的 +10.6pp（p=0.003）在 Qoder `none` 上只有 +1.6pp（p=0.39/0.78）；Qoder 无 temperature，同 seed 轨迹不锁 |
| 自进化候选每臂 ≥100–250 seeds；50 seeds 只够检出 ≥15pp | 50 seeds 对 +10pp 的功效约 0.2；最佳 +10pp 候选在 100 seeds 上回落到 +1pp（`reports/self_evolution_verdict_20261209.md`） |
| 技能内容消融用「同 id/条件/总文本预算、跨关交换 name+description」的 placebo | 两块合计 240 对：正确文本 125/240 vs placebo 105/240（**+8.3pp，双侧 p=0.047，关聚类 CI [−2.5,+20.8]pp**）；placebo 与空库不可区分（40/96→36/96，p=0.63）→ 增益内容特异、非文本长度。单块 96 对会给 +15.6pp 的高估，placebo 对照也要 ≥240 对 |
| 先在强推理（low）下测 headroom，再决定是否自进化 | chefmao low 同 seeds empty 8/8 vs dynamic 8/8（d10=d01=0）；库在 low 下没有边际价值，47/50 是推理预算而非技能 |
| 技能与思考先测交互，再谈技能效应 | 同一批键：技能在 `none` 下 +14.6pp、每轮一次思考 +4.9pp（ns）、全程思考 0.0pp（69/72 vs 69/72）。任何“技能有效”的结论必须固定思考预算；先买思考再买技能 |
| 思考预算先做“每轮一次”再考虑全程 | 4 臂 144 对：`plain` 56.2%、`round_plan` 59.0%（+2.8pp，p=0.65）、`plan_low` 84.0%（+27.8pp）、`low` 97.9%。每轮一次 `low` 思考 = 全程思考 2/3 的收益，3.7× vs 35× credits |
| 计划文本必须由思考产生才有价值 | 同样把路线写进 user prompt：不思考的 `round_plan` +2.8pp（ns），思考产生的 `plan_low` +27.8pp。模型消费信息量，不消费格式 |
| 选技能条数/方式：先问“有没有”，再问“选哪条” | 5 臂 144 对/臂：curated 57.6%、random3_a 58.3%、random3_b 53.5%、all40 54.2%，vs 空库 +10…+15pp；选法互差 ≤4pp（合并 −2.3pp，p=0.47）。同一批文本里选哪几条不重要，文本量 3→40 也没有收益 |
| 随机 3 条是够用的默认 loadout | 与精选重合仅 3/30 槽、文本预算相同，结果 +15.3pp（p=0.002）；不需要逐关精选，也不需要全库注入 |
| 任何正效应先 held-out + 同窗口复制，再改结论 | 原 ss_only +16.7pp（p=0.0098）→ held-out +8.3pp（p=0.056）；层差 +14.6pp → +2.1pp。两个“显著”都没有复制；先跑复制块，再写 STATUS/PLAN/报告 |
| 正效应先看关聚类 CI，再看池化 p | 原 ss_only +16.7pp 的池化 p=0.0098，但 12 关聚类 95% CI 是 [−2.1,+35.4]pp；held-out 的 +8.3pp 聚类 CI [+2.1,+14.6]pp。游戏是独立单位，**关才是推广单位**；池化 p 会高估显著性 3–4 倍 |
| 先做 25 题规则卷，再怀疑 prompt | `GAME_RULES_V2` 在/不在 system、`none`/`low` 均 25/25；模型理解规则，prompt 不是负结果的原因（`scripts/probe_rules.py`） |
| 注入机制先做层消融，但层差本身也要复制 | 原 96 对：top5 46 vs ss_only 60（+14.6pp）；held-out 同窗口 144 对：top5 73 vs ss_only 76（**+2.1pp，p=0.380**）、top5 vs 空库 +6.2pp。层消融是必要的机制检查，但它给出的差异不复制：库效应 ~+5–8pp，与 1 条 / 2–3 条 / 加不加 strategy 无关 |
| 50-seed 门禁对 +8–12pp 功效不足（精确定量） | timmie 消融 ablated 10/50 vs full 14/50（+8.0pp，p=0.240）。按实测不一致率 0.38 的精确 McNemar（单侧 α=0.025）：50 seeds 对 +8/+11pp 的功效 0.09/0.19，96 seeds 0.18/0.38，144 0.27/0.56，**240 才 0.44/0.80**。逐技能门禁需要 ≥240 seeds；50 seeds 的拒绝不构成“内容无用” |
| 候选必须做 3★ + 失败对照 | 只读失败局会写出「一律保命」的规则；agent 读 2 个 0★ + 2 个 3★（4 条 trace），写 `winning_line`，候选只在「低血 + 敌方仍有 3+ 伤害技能」时防守。chefmao 5 局版 40 seeds 3/40→5/40（p=0.34，未采纳）；140 局语料（10 traced + 130 outcome-only）版 40 seeds 3/40→7/40（p=0.1094，未采纳；3★ 3→7、wins 28→24、deaths 3→7）；10-trace v5 50 seeds 6/50→9/50（p=0.2905；α=0.025/0.05 均拒绝；wins 42→35、deaths 6→9） |
| 验证 trace 不可见；逐 seed outcome 也不进候选 | 10-trace v5（seeds 11–20）只看训练 trace，50-seed 验证 91–140 clean：p=0.2905；v3 的 140 语料把 41–140 的逐 seed 结局放进 case index，又用 41–80 gate，v3 p=0.1094 可能偏乐观。当前设计只把上一轮 50-seed **聚合**（n/3★率/objective failures）喂给下一轮，逐 seed outcome 和 trace 都不进 agent |
| 固定 20 训练 / 50 验证 × 3 轮 | seeds 11–30 每轮 `--trace --trace-views`；seeds 41–90 固定验证/最终评测。R1 3★ 3/20→C1 10/50（p=0.2905），R2 1/20→C2 7/50（p=0.6128），R3 2/20→C3 7/50（最终 p=0.6128）；三轮都未过 α=0.025/0.05。R1 的 +6pp 没保留到最终 |
| 自进化 agent 显式 400K 上下文 | Qoder 的 DeepSeek-Flash 目录有 200K/400K/1M 三档；`--context-window 400000` 会写进 `result.json`。20 条 trace 的 explore 预算用 16 read_row/14 read_trace/16 board，避免因上下文压缩提前停 |
| `read_trace` 至少覆盖训练集一半以上 | `write_diagnosis` 硬检查 `read_trace` 去重后 >= `floor(N/2)+1`；20 条 trace 要读 11 条。实测 R1/R2 读 11/20、R3 读 14/20；只读 6 条的 run 会被拒绝 |
| 给 agent 看 skill 修改历史 | 只给当前库会让 agent 重复写上一轮被拒绝的规则。`--history` 注入每个版本的完整正文和 `accepted`；R2/R3 传 rejected 全文后，agent 改为换 `8_6_chefmao`/`skill_chefmao_2` 等不同目标。历史是文本，不是训练 trace，不构成验证泄漏 |
| 长技能上限与对局注入 | 候选上限 16000 字符 / 4096 估算 token；`skillloop/loadout.py` 的 `DESCRIPTION_LIMIT` 必须同步提高，否则 agent 写 4k、游戏 prompt 只注入 60 字符。实测候选 456–584 token，未用满；4000 字候选已由测试通过 |
| 验证通过才更新 skill | 三轮固定 20 训练 / 50 验证：C1 8/50（p=0.5）、C2 12/50（p=0.1796）、C3 5/50（p=0.8062），全部拒绝，库保持 base v6；最终 91–140 评测 fresh 11/50，历史同库同 seeds 6/50（Qoder 无 temperature，翻转 5 局） |

## 3. 候选方法（未验证）

| 候选 | 设计 | 判据 |
|---|---|---|
| 批量更新（每 20 局） | 对比每局更新 / 每 20 局 / 认证门控 | 库大小 vs 三星率 |
| 靶向抽取（只写失败关卡） | 只对训练块 3★<60% 的 ≤4 关写候选，包从 18 条降到 8 条 | v10 净 +5 局但 CI 下界 −0.022（`reports/evolution_campaign_20261129.md`）；需逐条门禁或更大样本 |
| 检索 top-k | 1/3/5/8 | 三星率与 token/局 |
| 技能表示 | 自然语言 / 结构化 JSON / 两者 | 检索命中率、引用率 |
| 分层技能（策略/关卡特化） | 特化层优先匹配 | 留出关卡上的迁移 |
| 激活日志裁撤 | 零激活 200 次或消融为负 → retired | 库精度、三星率 |
| Qoder agentic 分析 | 证据包 + 工作区工具 + 一次脚本化实验，产出候选提案 | 与人工/纯统计抽取的候选质量对比；必须过配对 gate |

## 4. 不要做的（来自上游负结果，见 `docs/failures/`）

- 不要用「整局胜负」当技能筛选信号（上游 matchup 重加权/胜局筛选 −0.14）；
- 不要用 LLM 自评决定技能去留（上游 search-as-teacher 与自评门控均无效）；
- 不要跨关平均「星数」（目标数 1–3 不等，不可比）。
