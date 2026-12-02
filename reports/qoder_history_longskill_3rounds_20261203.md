# 带 skill 修改历史 + 长技能（≤4k token）的 3 轮自进化（chefmao）

- 日期：2026-12-03
- 设计：**固定训练 20 seeds = 11–30**；**固定验证 50 seeds = 41–90**；
  3 轮进化，每轮**验证通过才更新 skill，否则保持当前库**；
  3 轮结束后的最终评测在**新 50 seeds = 91–140**。
- 模型：Qoder `DeepSeek-Flash`；agent `effort=high`、`context_window=400000`；
  对局 `effort=none`，8 workers。
- 起始库：`data/qoder/evolution/base_v6`（v6，`current=6`）。
- 真实 `data/skills/dyn_v4` 未动；未 push。

## 1. 本轮新增

### 1.1 skill 修改历史

- `scripts/qoder_evolve.py --history <json>` 把每个版本的**完整** chefmao 技能正文放进
  bundle 的 `skill_history`；两阶段 prompt 都注入，按 version/round 从旧到新排列。
- 每条历史带 `accepted`：`false` 表示该候选被验证拒绝、库没有更新。
- 本轮的 history：
  - R1：v6 base 3 条 chefmao 技能；
  - R2：v6 base + v7 C1（accepted=false，517/456 字符）；
  - R3：v6 base + v7 C1（false）+ v7 C2（false，622/539 字符）。
- agent 能看到「上一轮被拒绝的全文」，prompt 明确要求不要把它当作当前库。

### 1.2 长技能

- 候选 `description` 从 300 字符放宽到 **≤16000 字符且 ≤4096 估算 token**
  （CJK 约 1 token/字；ASCII 约 4 字符/token）。
- 对局 prompt 的 `DESCRIPTION_LIMIT` 从 60 提到 16000，长技能**原样注入**，不再截断。
- 本轮的 6 条候选实际长度 456–584 估算 token（517–661 字符），没有用满 4k；
  但 4000 字（约 4000 token）的候选已由测试验证可通过 admission。

## 2. 每轮结果（固定 50 seeds = 41–90）

| 轮 | 训练 3★ | agent 读 trace | 候选（字符 / ~token） | 验证 3★ | vs base | 判定 | 库是否更新 |
|---|---:|---:|---|---:|---|---|---|
| R1 | 3/20 | 12/20 | 517/456（477/416） | 8/50 | 7/50 | p=0.5000 | **否** |
| R2 | 4/20 | 11/20 | 622/539（542/456） | 12/50 | 7/50 | p=0.1796 | **否** |
| R3 | 2/20 | 12/20 | 624/661（553/584） | 5/50 | 7/50 | p=0.8062 | **否** |

精确 McNemar（单侧，H1 候选更好）：

| 比较 | d10 | d01 | 单侧 p | 双侧 p | α=0.025 | α=0.05 |
|---|---:|---:|---:|---:|---|---|
| C1 vs base | 6 | 7 | 0.5000 | 1.0000 | 拒绝 | 拒绝 |
| C2 vs base | 7 | 12 | 0.1796 | 0.3591 | 拒绝 | 拒绝 |
| C3 vs base | 7 | 5 | 0.8062 | 1.0000 | 拒绝 | 拒绝 |

- **三轮都没有通过验证，因此 skill 从未更新**；3 轮结束后的库仍是 base v6。
- C2（12/50 vs 7/50，Δ+10pp）是三轮里最强的，但仍未过 α=0.025/0.05；
  它的 wins 34、deaths< 12，机制是用「首杀后 1 骰切满血后台」换少死。
- C3 方向相反：把规则收紧到「替补≤5 血必须切」，3★ 掉到 5/50、wins 30。

## 3. 最终评测（新 50 seeds = 91–140）

由于没有候选被采纳，最终 skill 是 base v6。评测在 91–140 上重跑 50 局：

| 臂 | 3★ | 比率 | win | win_within | defeated< | 平均回合 |
|---|---:|---:|---:|---:|---:|---:|
| base v6（本轮新跑） | 11/50 | 0.220 | 35 | 34 | 11 | 4.48 |
| base v6（历史 100-seed 行，同 seeds） | 6/50 | 0.120 | 42 | 41 | 6 | 4.38 |

- 最终评测 = **11/50 3★**（fresh run）。
- 同一库、同一 50 seeds 的两次运行是 11/50 vs 6/50；Qoder 无 `temperature`，
  这是同 seed 轨迹翻转，不是 skill 改动。报告把 11/50 作为最终点估计，6/50 作为
  历史对照，不能把它当成两次独立实验的置信区间。

## 4. Agent 运行

| 轮 | explore | propose | turns | 候选数 |
|---|---|---:|---:|---:|
| R1 | 219.28 s / 14.7492 credits | 88.15 s / 5.5851 | 14 | 2 |
| R2 | 232.50 s / 15.8805 credits | 130.44 s / 7.8708 | 14 | 2 |
| R3 | 206.91 s / 13.5250 credits | 98.45 s / 6.1306 | 12 | 2 |

- 三次 `result.json` 均记录 `context_window: 400000`。
- `read_trace` 去重覆盖：R1 12/20、R2 11/20、R3 12/20，均 > 一半（11）。
- 验证只给聚合（`n/3★率/objective failures`）和 `accepted=false`；
  逐 seed outcome/trace/board 都不进 agent。

## 5. 代码改动

- `scripts/qoder_evolve.py`：`--history` 载入完整 skill 历史；`--validation-accepted`
  写入 bundle；library summary 不再截断 300 字符。
- `tools/qoder/prompts.mjs`：两阶段注入 `skill_history`、`validation.accepted`；
  候选长度改为 20–16000 字符 / ≤4096 估算 token，并鼓励多分支长 playbook。
- `tools/qoder/schema.mjs`：`MAX_DESCRIPTION_CHARS=16000`、`MAX_DESCRIPTION_TOKENS=4096`，
  加 token 估算与拒绝。
- `skillloop/proposal.py`：同步 16000 字符 / 4096 token 上限；`estimate_tokens`。
- `skillloop/loadout.py`：`DESCRIPTION_LIMIT=16000`，对局 prompt 不截断长技能。
- `skillloop/extract.py`：结构化抽取 prompt 同步新上限。
- 新增测试：长 playbook 通过、>4k token 拒绝、history 保留全文并按关过滤。

## 6. 复现

```sh
# 训练：固定 20 seeds，当前库（本轮三轮都因验证失败而保持 base_v6）
python -m skillloop.run --group dynamic --stages chefmao \
  --seeds 11,12,...,30 --workers 8 --stage-rules \
  --stage-decks configs/stage_decks.json \
  --library data/qoder/evolution/base_v6 \
  --loadout data/qoder/evolution/loadouts_round1 \
  --trace --trace-views --model DeepSeek-Flash \
  --out data/qoder/evolution/hist_r1_train.jsonl

# 自进化：带 history；R2/R3 传上一轮 50-seed rows + accepted=false
python -m scripts.qoder_evolve \
  --rows data/qoder/evolution/hist_r1_train.jsonl \
  --library data/qoder/evolution/base_v6 --stages chefmao \
  --history data/qoder/evolution/history_chefmao/round1.json \
  --tag hist_r1 --out data/qoder/proposals/hist_r1 \
  --effort high --max-turns 40 --context-window 400000

# 候选库 + 固定 50 seeds 验证（41–90）
python -m scripts.apply_qoder_proposal \
  --proposal data/qoder/proposals/hist_r1/proposal.json \
  --base data/qoder/evolution/base_v6 \
  --out data/qoder/evolution/hist_c1_lib --tag hist_r1
python -m scripts.package_gate --stage chefmao --seeds 41,...,90 \
  --rows-a data/gate/hist_r1/rows/a.jsonl \
  --rows-b data/gate/hist_r1/rows/b.jsonl --alpha 0.025 \
  --out data/qoder/evolution/gate_hist_r1 --tag hist_r1

# 最终评测：新 50 seeds 91–140（本轮未采纳任何候选，所以是 base_v6）
python -m skillloop.run --group dynamic --stages chefmao \
  --seeds 91,92,...,140 --workers 8 --stage-rules \
  --stage-decks configs/stage_decks.json \
  --library data/qoder/evolution/base_v6 \
  --loadout data/qoder/evolution/loadouts_round1 \
  --model DeepSeek-Flash --out data/gate/hist_final_91_140/rows/b.jsonl
```

## 7. 结论

- 加入完整 skill 修改历史后，agent 确实换了修改目标（R1 skill_chefmao/_2，
  R2 8_6_chefmao/skill_chefmao，R3 skill_chefmao/_2），但没有把验证通过率推过门槛。
- 长技能上限已经打开到 4096 估算 token，且对局 prompt 不再截断；本轮模型实际只写到
  456–584 token，没有用满预算。
- 三轮验证全部拒绝，skill 未更新；最终 91–140 评测是 base v6，fresh 11/50（0.22）。
- 若继续追 chefmao 的正向信号，C2 的「首杀后切满血后台」是最值得保留的方向；
  但按本轮预注册规则，它不能入库。
