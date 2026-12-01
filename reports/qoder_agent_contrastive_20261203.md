# 两阶段 Qoder agent：上下文修复 + 对照式候选（chefmao，40 seeds）

- 日期：2026-12-03
- 关：`chefmao`
- 训练数据：`data/qoder/evolution/agent_chefmao_train.jsonl`（从 `r2_train.jsonl` 过滤出的
  seeds 16–20，5 局；**没有重新跑训练 rollout**）
- 基线库：`data/qoder/evolution/base_v6`（v6）
- 候选库：`data/qoder/evolution/agent_chefmao_v7`（v7，只替换 `skill_chefmao`）
- 模型：Qoder `DeepSeek-Flash`，`provider=qoder_sdk`，agent `effort=high`，
  对局 `effort=none`
- 产物：`data/qoder/proposals/agent_chefmao_v1/`（diagnosis / proposal / transcripts）；
  `data/qoder/evolution/gate_agent/agent_chefmao_40/`（package gate）
- 报告中的数字来自 `package.json` 和 `rows/*.jsonl`；真实 `data/skills/dyn_v4` 未动。

## 1. 两阶段之前各自能看到什么

| 上下文 | phase 1（diagnosis）修复前 | phase 2（写技能）修复前 | 修复后 |
|---|---|---|---|
| `GAME_RULES_V2`（4031 字符） | 否 | 否 | **两阶段都注入** |
| `stage_decks`（deck slug + notes） | 是 | 否 | 两阶段 |
| `deck_facts`（角色/元素/卡牌计数） | 否 | 否 | **两阶段** |
| `special_rules_text`（人类可读规则） | 否（只有 JSON） | 否 | **两阶段** |
| stage objectives | 是 | 是 | 两阶段 |
| per-stage 统计（n / 3★ / failures） | 是 | 否 | **两阶段** |
| case index | 是 | 否 | **两阶段** |
| library index（id/layer/stages） | 否 | 是 | 两阶段 |
| library 正文（skill_name/description） | 否 | 否 | **两阶段** |

修复前 phase 2 只拿到 `rowsPath`、`libraryPath`、`libraryIndex`（只有 id/layer/stages）、
`stageObjectives`、`diagnosis`；它看不到牌组、关卡特殊规则、游戏规则，也看不到要被替换的
技能原文。phase 1 也只看到 `stage_decks` 的 slug/notes，没有实际的牌组 facts 和游戏规则。

修复后两阶段都从同一个 bundle 读取 `game_rules`、`deck_facts`、`special_rules_text`、
`stage_decks`、`stage_objectives`、`per_stage`、`cases`，以及带 `skill_name`/`description`
的库索引。dry-run prompt 已核对：`【游戏准备】`、`菲谢尔(雷)`、`卯师傅`、`skill_chefmao`
在 explore 和 propose 两侧都出现。

改动文件：

- `scripts/qoder_evolve.py`：bundle 增加 `game_rules` / `deck_facts` / `special_rules_text`；
- `tools/qoder/evolve.mjs`：两阶段共用 `sharedContext`；库索引带正文；
- `tools/qoder/prompts.mjs`：两阶段注入同一套上下文；phase 1 要求写 `winning_line`，
  phase 2 要求 3★ + 失败双证据、每关 ≤2 条、禁止把训练统计写进 description；
- `tools/qoder/schema.mjs`：诊断增加 `winning_line`；proposal 校验每关 ≤2 条，
  且每条候选至少引用 1 个 3★ 和 1 个失败局；
- `scripts/apply_qoder_proposal.py`：把 proposal 通过 `skillloop/proposal.py` 应用到库副本，
  不触碰真实库。

## 2. Agent 实际跑出来的轨迹

命令（没有重新跑训练；rows 是已有 5 局）：

```sh
python -m scripts.qoder_evolve \
  --rows data/qoder/evolution/agent_chefmao_train.jsonl \
  --library data/qoder/evolution/base_v6 --stages chefmao \
  --tag agent_chefmao_v1 --out data/qoder/proposals/agent_chefmao_v1 \
  --effort high --max-turns 14
```

- explore：96.28 s / 6.4117 credits；propose：59.71 s / 4.4577 credits；validation ok。
- 工具序列：`list_games` → `read_row`(seed 19) → `read_row`(seed 20) →
  `read_trace`(seed 19, 62 行) → `read_trace`(seed 20, 59 行) → `write_diagnosis`。
- 没有 `board_at_step`（5 局都没有 `decision_views`，`views_available=false`）；
  两次 `gitcg_run` 都因参数不符合工具守卫被拒绝，`experiments: []`，
  **没有产生任何新 rollout**。
- 诊断选的是 **0★ seed 19 + 3★ seed 20**，不是旧的失败种子 16–18；`winning_line`：

  > seed 20，step 11：第一次「潋波绽破」把刻晴打到 5 血后，花 1 火骰打「莲花酥」，
  > 同轮第二次「潋波绽破」伤害归零；对比 seed 19 在类似时点把骰子花在「强能之雷」
  > 和 3 骰 2 伤的「云来剑法」上，第二发未被减免（5→2），R2 刻晴被「突刺」击倒。

- 候选只有 1 条，223 字符，`skill_id=skill_chefmao`、`replaces=skill_chefmao`（同关同层），
  证据同时包含 seed 20（3★）和 seed 19（失败）：

  > 每轮行动前先确认敌方是否还有未使用的3点以上伤害技能（藏镜仕女「潋波绽破」蒸发、
  > 火债「突刺」等）；若我方出战角色生命≤5且手上有「莲花酥」或「蒙德土豆饼」，
  > 先用1骰减伤/回血再输出，此窗口内不花3骰打「云来剑法」「祈颂射艺」这类2点物理。
  > 宣布结束前同样自查：出战角色在斩杀线且敌方技能未交时，宁可付1-2骰换人或
  > 「换班时间」回血，也别打「运筹帷幄」空过。出战角色≥6血或该伤害已交出时，
  > 3骰「抵天雷罚」「雷楔」雷线照常优先，保住超载与雷附魔节奏。

这条规则和 legacy 的 322/369 字符「保命 > 过牌 > 充能 > 技能」相反：它只在
「≤5 血 + 敌方仍有 3+ 伤害技能未交」时防守，≥6 血或伤害已交出时保留雷线。

## 3. 40-seed 检查

```sh
SEEDS=$(seq -s, 41 80)
python -m scripts.package_gate \
  --base-lib data/qoder/evolution/base_v6 \
  --candidate-lib data/qoder/evolution/agent_chefmao_v7 \
  --stage chefmao --seeds "$SEEDS" \
  --loadout data/qoder/evolution/loadouts_agent --workers 8 --no-trace \
  --out data/qoder/evolution/gate_agent --tag agent_chefmao_40
```

| 臂 | 3★ | 比率 | win | win_within | defeated< | 平均回合 |
|---|---:|---:|---:|---:|---:|---:|
| base v6 | 3/40 | 0.075 | 28 | 28 | 3 | 4.45 |
| agent v7 | 5/40 | 0.125 | 28 | 28 | 5 | 4.65 |

- Δ = +0.050；d10=2（base 赢）、d01=4（候选赢）；单侧 p=0.3438，双侧 p=0.6875；
  **不采纳**。95% CI（配对近似）≈ [−6.9pp, +16.9pp]。
- 关键机制：**wins 28→28 不变，defeated< 从 3→5**；没有 legacy 那种「用胜利换少死」
  （legacy 100 seeds：win 78→73、deaths 13→14、3★ 13→14）。
- 3 行有 1 次 `llm_errors`（base seed 47，candidate seed 76/79），无整局 `error`；
  40 对 seed 全部配对。

40 seeds 的功效只够看大效应；+5pp（净 +2 局）不显著。方向与预期机制一致，
但不能据此采纳；若继续，下一步应是 100 seeds（41–140）的预注册确认。

## 4. 与 legacy 候选的对比

| | legacy `cand_v12_r2` | agent `agent_chefmao_v7` |
|---|---|---|
| 来源 | `scripts/extract_skills.py`，5 局 profile | 两阶段 Qoder agent，5 局 trace |
| 看 3★ 对照 | 有回放，但候选只引用失败局 | 明确读 0★ + 3★，写 `winning_line` |
| 文本 | 322/369 字符，被新校验拒绝 | 223 字符，替换 `skill_chefmao` |
| 100/40 seeds | 100 seeds 13 vs 14（p=0.5） | 40 seeds 3 vs 5（p=0.3438） |
| 机制 | win 78→73，deaths 13→14 | win 28→28，deaths 3→5 |

新候选不是「显著更好」，但它是第一版**没有用胜利换少死**的候选；这支持
「3★ + 失败对照」这个方向，而不是支持「候选已经有效」。

注意：base 3/40 与 legacy 100-seed 的 13/100 不是同一批运行，Qoder 无 `temperature`，
绝对率不可直接比较；这里看同一 40 对内的 wins/deaths 结构。

## 5. 复现

```sh
# 1) 过滤已有训练 rows（不重新跑 rollout）
python - <<'PY'
import json
rows=[json.loads(l) for l in open('data/qoder/evolution/r2_train.jsonl')]
keep=[r for r in rows if r['stage']=='chefmao']
with open('data/qoder/evolution/agent_chefmao_train.jsonl','w') as f:
    for r in keep: f.write(json.dumps(r,ensure_ascii=False)+'\n')
PY

# 2) 两阶段 agent（见上）
# 3) 应用到库副本
python -m scripts.apply_qoder_proposal \
  --proposal data/qoder/proposals/agent_chefmao_v1/proposal.json \
  --base data/qoder/evolution/base_v6 \
  --out data/qoder/evolution/agent_chefmao_v7 --tag agent_chefmao_v1

# 4) 40-seed gate（见上；loadout root 需有 v6/ 和 v7/）
```

## 6. 后续：把可观测样本从 5 局增到 10 局

没有新 rollout，只把已有的 Qoder chefmao rows 合并：

- `r1_train.jsonl`（seeds 11–15）+ `r2_train.jsonl`（seeds 16–20）→
  `data/qoder/evolution/agent_chefmao_train10.jsonl`：10 局、3★ 3/10、全部有 `trace`。
- explore 预算从 `2 read_row / 2 read_trace / 4 board_at_step` 提到
  `4 / 4 / 6`；工作流改为最多 2 个失败 + 2 个 3★（4 条 trace），`--max-turns 16`。
- 实测：explore 154.03 s / 5.3519 credits；propose 95.08 s / 3.1035；validation ok。
- 轨迹：`list_games` → `read_row` 11/13 → `read_trace` **11/13/19/15**
  （2 个失败 + 2 个 3★）→ `write_diagnosis`。诊断明确对比 3★ 13/15 与失败 11/19：
  seed 15 在第一次潋波后打莲花酥，seed 13 用土豆饼/云来剑法；
  seed 11/19 把 6 骰全砸进星斗归位+雷楔，以 2 血进 R2 被突刺击倒。
- 候选 2 条，均替换同关同层：
  - `skill_chefmao`（186 字符）：藏镜仕女前台时先保命，≤5 血有莲花酥/土豆饼先花 1 骰，
    不要把 6 骰全砸进雷楔；刻晴能量=3 时 R2 第一行动打天街巡游。
  - `skill_chefmao_2`（152 字符）：优先击杀藏镜仕女；同一轮同一目标只打一次雷技能，
    避免超载把火债弹回后台分摊伤害。

这一版是「10 局采样」的候选，**40-seed gate 尚未跑**；上一版 5 局候选的
3/40 vs 5/40（p=0.3438）不能直接套到这一版。

更大的现成样本：`data/pilot/c_chef_base.jsonl` 有 100 局 chefmao（seeds 131–230，
3★ 16/100，带 trace；`data/pilot/c_chef_pkg.jsonl` 20/100）。它们没有
`provider`/`credits`，是旧 `deepseek-v4.1-flash` 口径，不是 Qoder；可以用来看机制/结局，
但诊断会混入旧策略。要更多**同策略 Qoder** 样本，只能新跑一次带 `--trace` 的评估
（例如 seeds 21–40 的 20 局），这不是训练 rollout。

## 7. 140 局 Qoder 语料 + v3 候选（40-seed 已跑）

把**已经跑过但没有进训练**的 Qoder base rollout 全部并入 case index，但只把有
`trace` 的 10 局当作可读轨迹：

| 来源 | seeds | 局数 | 3★ | trace |
|---|---|---:|---:|---|
| `r1_train` + `r2_train` | 11–20 | 10 | 3 | 有 |
| `agent_chefmao_smoke` base | 1–10 | 10 | 3 | 无 |
| `r1_chefmao` base | 21–40 | 20 | 7 | 无 |
| `r2_chefmao_100` base | 41–140 | 100 | 13 | 无 |
| **合计** | 1–140 | **140** | **26** | **10** |

- 这些行全部是 `provider=qoder_sdk`、v6 库、prompt `2026-11-25`；没有新 rollout。
- `trace_lines=0` 的行只用于 prevalence/per-stage 统计；agent 明确不读它们的 trace。
- 预算提到 `4 list_games / 10 read_row / 10 read_trace / 10 board_at_step`，
  explore 默认 24 turns（本次 `--max-turns 28`），propose 8 turns。
- 实测：explore 174.13 s / 5.9295 credits；propose 63.37 s / 2.3539；validation ok。
- 轨迹读了 8 条 trace：13、11、14、19、15、20、16、12（3 个 3★ + 5 个失败；
  17/18 未读，但 140 局统计已在 prompt 里）。诊断直接引用 26/140 三★、
  114 次 `defeated_less_than` 失败；3★ 线是 seed 13/15/20 的「R1 用料理把刻晴
  抬到 6+ 血，R2 先打天街巡游，只允许死她一个」。
- 候选 2 条，均替换同关同层：
  - `skill_chefmao`（200 字符，`chefmao_round_boundary_hp_gate`）：R1 结束前
    刻晴≤5 血先莲花酥/土豆饼/换人，确保 R2 开局≥6 血；R2 若仍≤2 血，第一步不得
    星斗归位/雷楔，更不能付骰把残血刻晴切到前台。
  - `8_6_chefmao`（191 字符，`chefmao_spare_dice_to_food_then_burst`）：每轮先对账，
    剩≥3 骰且刻晴≤5 血时把骰换成料理或一发星斗；能量=3 且凑得出 4 雷时立刻天街巡游，
    即使 2 血也打，打完只允许死她一个。

**40-seed gate**（seeds 41–80；base 行复用上一版 v7 gate 的 v6 base rows，
不重跑 base）：

| 臂 | 3★ | 比率 | win | win_within | defeated< | 平均回合 |
|---|---:|---:|---:|---:|---:|---:|
| base v6 | 3/40 | 0.075 | 28 | 28 | 3 | 4.45 |
| v3 package | 7/40 | 0.175 | 24 | 24 | 7 | 4.50 |

- Δ=+0.100；d10=1、d01=5；单侧 p=0.1094，双侧 p=0.2188，**不采纳**；
  95% CI ≈ [−1.6pp, +21.6pp]。
- 机制：3★ 3→7；wins 28→24、deaths< 3→7——用 4 个胜场换 4 个少死，
  净 3★ +4；比 v7（5/40，p=0.34）好，但 40 seeds 仍不足以过 α=0.025。
- base 3/40 是上一版 gate 的 v6 行；100-seed base 是 13/100（13%），
  40-seed base（7.5%）是低抽样，不能把 +10pp 直接外推。

注意：100-seed/40-seed 的 gate 行是 `--no-trace`，这次只用了它们的**结局**；
如果要它们的决策 trace，必须用 `--trace` 重跑（新评估，不是训练）。同策略 Qoder 的
可读 trace 目前仍是 seeds 11–20 这 10 局。

**Leakage caveat（2026-12-03 后续）**：v3 的 140 局语料把 41–140 的逐 seed 结局放进了
agent 的 case index，而 v3 的 40-seed gate 又用 41–80；即使 agent 没读这些局的 trace，
`3★/失败` 的逐局结局仍然是验证信息，v3 的 p=0.1094 可能偏乐观。只用 10 条训练 trace
（seeds 11–20）、在 91–140 上做 50-seed 验证的 v5 结果：base 6/50 vs candidate 9/50，
p=0.2905，α=0.025 和 α=0.05 都拒绝。验证/eval seeds 的 trace 和 outcome 都不应进
候选生成；需要 prevalence 时只用训练块或独立种子块的聚合统计。
见 [`qoder_10trace_50seed_20261203.md`](./qoder_10trace_50seed_20261203.md)。

## 8. 限制

- v3 explore 在 `gitcg_run` 参数上重试了 8 次才写 diagnosis；该工具已从 explore
  移除，后续 run 只读 trace/board，减少无效 turns/credits。
- 5 局训练只有 1 个 3★；seed 19 的 R2「突刺」目标在 trace 中不易判定（agent 的
  `open_questions` 已记录），完整 `decision_views` 需要 `--trace-views` 才能复核。
- 40 seeds 的 p=0.3438；不能写成「有效」。
- agent 的 `gitcg_run` 两次都被参数守卫拒绝，因此没有 scripted baseline；
  这也意味着本次没有额外 rollout。
- 真实库/ledger 未动：`data/skills/dyn_v4` 哈希 10/10 OK，`current=6`。
