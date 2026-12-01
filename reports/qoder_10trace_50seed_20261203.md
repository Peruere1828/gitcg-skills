# 10-trace 自进化一轮 + 50-seed 验证（chefmao）

- 日期：2026-12-03
- 训练 trace：`data/qoder/evolution/agent_chefmao_train10.jsonl`，chefmao seeds **11–20**
  （10 局，3★ 3/10；全部有 `trace`，没有新 rollout）
- 基线库：`data/qoder/evolution/base_v6`（v6）
- 候选库：`data/qoder/evolution/agent_chefmao_v5_lib`（v7，只替换 `skill_chefmao`）
- 验证 seeds：**91–140（50 个）**，与训练 seeds 11–20 及之前 40-seed gate 的 41–80 不重叠
- 模型：Qoder `DeepSeek-Flash`，agent `effort=high`，对局 `effort=none`
- 真实 `data/skills/dyn_v4` 未动；`current=6`。

## 1. 10 条 trace 的 agent run

- explore：222.95 s / 7.3297 credits；propose：49.17 s / 1.4814；validation ok。
- 硬约束：`write_diagnosis` 现在会检查 `read_trace` 是否覆盖每个 traceable case（≤10）；
  v4 run 只读了 6 条，被丢弃；v5 读满 **10 条**：
  13、11、14、20、19、12、15、16、17、18。
- 诊断：3★ 是 13/15/20；14/16/17/18 赢在 5 回合内但多死 1 人；
  11/12/19 是 0★。3★ 共性：R1 用莲花酥/蒙德土豆饼把刻晴垫到 7 血或抵掉一发
  「潋波绽破」，3 充能当回合立刻开天街巡游，之后只接受刻晴 1 次阵亡。
- 候选 1 条，212 字符，`replaces=skill_chefmao`：

> 卯师傅每轮给双方出战附火，藏镜仕女水伤打附火出战角色=蒸发5点。刻晴只当一次牺牲：
> R1先用莲花酥/蒙德土豆饼把她垫到≥7血，3充能且付得出天街巡游的当回合立刻开，
> 绝不再花3骰补充能；血量≤4时不站场，也不许付1骰把她切回前台。牺牲名额用掉后，
> 结束回合前若出战角色≤6血且对方还有5点水伤/突刺，先用1骰换满血后台
> （换班时间/交给我吧！）或贴莲花酥，过牌与支援牌只在保命和技能之后打。
> 天街巡游仍在3充能当回合兑现，获胜线不变。

## 2. 50-seed 验证（seeds 91–140）

base 行复用 100-seed base 的 v6 rows（`data/gate/r2_chefmao_100/rows/a.jsonl`，
只取 91–140）；candidate 只新跑 50 局（451.8 s）。

| 臂 | 3★ | 比率 | win | win_within | defeated< | 平均回合 |
|---|---:|---:|---:|---:|---:|---:|
| base v6 | 6/50 | 0.120 | 42 | 41 | 6 | 4.38 |
| v5 package | 9/50 | 0.180 | 35 | 34 | 9 | 4.60 |

- Δ = +0.060；d10=5（base 赢）、d01=8（候选赢）；95% CI ≈ [−8.0pp, +20.0pp]。
- **单侧 p = 0.2905**（双侧 0.5811）。
- α=0.025：**拒绝**（p=0.2905 > 0.025）。
- α=0.05：**拒绝**（p=0.2905 > 0.05）。
- 机制：3★ 6→9；wins 42→35、deaths< 6→9——用 7 个胜场换 3 个少死，净 3★ +3；
  不是 free improvement。
- 1 次 `llm_errors`（无整局 error）；50 对 seed 全部配对。

## 3. 和 v3 的 40-seed 结果对比：注意 leakage

| 轮 | 训练输入 | 验证 | base | candidate | Δ | p |
|---|---|---|---:|---:|---:|---:|
| v3 | 10 traces + **130 条 41–140 的 outcome** | 41–80（40） | 3/40 | 7/40 | +10pp | 0.1094 |
| v5 | **只有 10 traces（11–20）** | 91–140（50） | 6/50 | 9/50 | +6pp | 0.2905 |

v3 的 140 局语料把 **41–140 的逐 seed 结局**放进了 agent 的 case index；v3 的
40-seed gate 又正好用 41–80。agent 虽然没读这些局的 trace，但看到了每局 3★/失败，
这已经是 **validation outcome leakage**，v3 的 p=0.109 可能偏乐观。v5 只看 10 条训练
trace，91–140 完全没进 agent 输入，50-seed p=0.2905 是更干净的估计。

这也修正了「验证不记录 trace 就不会泄漏」的想法：**trace 和 outcome 都算信息**。
验证/eval seeds 的逐局结局不应该进 agent 的 case index；如果要 prevalence，只用
训练块或另一个不参与验证的种子块的聚合统计。

## 4. 代码改动

- `tools/qoder/evolve.mjs`：`write_diagnosis` 要求 `read_trace` 覆盖每个 traceable case
  （≤10）；v4 只读 6 条被拒绝，v5 读满 10 条。
- `tools/qoder/prompts.mjs`：workflow 改为「≤10 条 traceable 时全部读；否则 5 失败 + 5 三星」；
  `gitcg_run` 已从 explore 移除，避免参数重试浪费 turns。
- `scripts/apply_qoder_proposal.py`：把 proposal 应用到库副本（v5 只替换 `skill_chefmao`）。

## 5. 复现

```sh
# agent（10 traces，无新 rollout）
python -m scripts.qoder_evolve \
  --rows data/qoder/evolution/agent_chefmao_train10.jsonl \
  --library data/qoder/evolution/base_v6 --stages chefmao \
  --tag agent_chefmao_v5 --out data/qoder/proposals/agent_chefmao_v5 \
  --effort high --max-turns 28

# 应用到副本
python -m scripts.apply_qoder_proposal \
  --proposal data/qoder/proposals/agent_chefmao_v5/proposal.json \
  --base data/qoder/evolution/base_v6 \
  --out data/qoder/evolution/agent_chefmao_v5_lib --tag agent_chefmao_v5

# candidate arm 50 seeds 91-140（base 行复用 100-seed base）
python -m skillloop.run --group dynamic --stages chefmao \
  --seeds 91,92,...,140 --workers 8 --stage-rules \
  --stage-decks configs/stage_decks.json \
  --library data/qoder/evolution/agent_chefmao_v5_lib \
  --loadout data/qoder/evolution/loadouts_agent_v5 \
  --out data/gate/agent_chefmao_v5_50/rows/b.jsonl

# alpha=0.025 / 0.05（同一批 rows，p 不变）
python -m scripts.package_gate --stage chefmao --seeds 91,...,140 \
  --rows-a data/gate/agent_chefmao_v5_50/rows/a.jsonl \
  --rows-b data/gate/agent_chefmao_v5_50/rows/b.jsonl \
  --alpha 0.025 --out data/qoder/evolution/gate_agent_v5 --tag agent_chefmao_v5_50
python -m scripts.package_gate ... --alpha 0.05 \
  --out data/qoder/evolution/gate_agent_v5_alpha05 --tag agent_chefmao_v5_50
```

## 6. 结论

- 10 条 trace 全部读完后，agent 写出一条 212 字符、保留 3★ 线的候选；但 50-seed
  验证 **base 6/50 vs candidate 9/50，Δ+6pp，p=0.2905**；α=0.025 和 α=0.05 都拒绝。
- 候选仍在用胜场换少死（wins 42→35、deaths 6→9），不是可采纳的净提升。
- 10 条 trace 只有 3 个 3★，仍容易过拟合；v5 的干净结果也说明 v3 的 140 局
  outcome 语料可能让 40-seed 的 +10pp 偏乐观。验证 seeds 的结局和 trace 都不应进
  agent 的输入；需要 prevalence 时用训练块/独立种子块的聚合统计。
