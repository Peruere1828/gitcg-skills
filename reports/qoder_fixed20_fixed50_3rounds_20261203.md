# 固定 20-seed 训练 × 3 轮自进化 + 固定 50-seed 验证（chefmao）

- 日期：2026-12-03
- 设计：**固定训练 20 seeds = 11–30**（全部 `--trace --trace-views`）；
  **固定验证/入库 50 seeds = 41–90**；3 轮进化，最终评测 = 第 3 轮后的同一批 50 seeds。
- 模型：Qoder `DeepSeek-Flash`；自进化 agent `effort=high`、**`context_window=400000`**；
  对局 `effort=none`，8 workers。
- 基线库：`data/qoder/evolution/base_v6`（v6，`current=6`）。
- 真实 `data/skills/dyn_v4` 未动；未 push。

## 1. 每轮流程

| 轮 | 训练 trace（11–30） | agent 输入 | 候选 | 验证（41–90） |
|---|---|---|---:|---:|
| R1 | 20 局，3★ 3/20 | 20 条训练 trace；**无验证结果** | 1 条，193 字符，替换 `skill_chefmao` | C1 10/50 |
| R2 | 20 局（C1 库），3★ 1/20 | 20 条 C1 trace + R1 的 50-seed **聚合**结果（10/50） | 1 条，228 字符，替换 `skill_chefmao` | C2 7/50 |
| R3 | 20 局（C2 库），3★ 2/20 | 20 条 C2 trace + R2 的 50-seed **聚合**结果（7/50） | 1 条，160 字符，替换 `skill_chefmao` | C3 7/50（最终） |

- 每轮 agent 的 `read_trace` 覆盖：R1 11/20、R2 11/20、R3 14/20，
  均 **> 训练集一半**；`write_diagnosis` 硬检查阈值是 `floor(20/2)+1 = 11`。
- 验证只给聚合：`n / 3★ / 3★率 / mean_stars / mean_rounds / objective_failures`；
  **逐 seed outcome 和 trace 都不进 agent**。bundle 的 `validation` 对象只有
  `n_cases`、`per_stage`、`trace_policy`，没有 `cases`。
- `read_trace`/`read_row`/`list_games`/`board_at_step` 全部限制在训练 rows；
  `data/gate` 与 `data/pilot` 对 workspace 工具 deny。

## 2. 三轮验证结果（固定 50 seeds = 41–90）

| 臂 | 3★ | 比率 | win | win_within | defeated< | 平均回合 |
|---|---:|---:|---:|---:|---:|---:|
| base v6 | 7/50 | 0.140 | 36 | 35 | 7 | 4.48 |
| C1（R1） | 10/50 | 0.200 | 33 | 32 | 10 | 4.62 |
| C2（R2） | 7/50 | 0.140 | 38 | 36 | 7 | 4.62 |
| C3（R3，最终） | 7/50 | 0.140 | 33 | 33 | 7 | 4.46 |

精确 McNemar（单侧，H1 候选更好）：

| 比较 | d10 | d01 | 单侧 p | 双侧 p | α=0.025 | α=0.05 |
|---|---:|---:|---:|---:|---|---|
| C1 vs base | 5 | 8 | 0.2905 | 0.5811 | 拒绝 | 拒绝 |
| C2 vs base | 6 | 6 | 0.6128 | 1.0000 | 拒绝 | 拒绝 |
| C2 vs C1 | 7 | 4 | 0.8867 | 1.0000 | 拒绝 | 拒绝 |
| C3 vs base（最终） | 6 | 6 | 0.6128 | 1.0000 | 拒绝 | 拒绝 |
| C3 vs C2 | 5 | 5 | 0.6230 | 1.0000 | 拒绝 | 拒绝 |

- 最终评测：**base 7/50 vs C3 7/50，Δ=0，p=0.6128**；α=0.025 和 α=0.05 都拒绝。
- R1 的 C1 曾到 10/50（Δ+6pp，p=0.2905），但 R2/R3 把它改回 7/50；
  最终候选没有保留 R1 的增益。
- 机制：R1 用「低血先治疗/减伤或换人」把 3★ 7→10，wins 36→33、deaths< 7→10；
  R2 改成「首杀后新前台≤7 先保命 + 不带着骰子结束」，3★ 回落到 7，wins 38；
  R3 改成「回合末≤4 血必须处理」，3★ 仍 7，wins 33。
- 50 对 seed 全部配对；两臂 `llm_errors=0`。

## 3. Agent 运行与上下文

| 轮 | explore | propose | turns | 读 trace | 候选 |
|---|---|---:|---:|---:|---|
| R1 | 144.47 s / 10.8493 credits | 56.66 s / 4.3111 | 11 | 11/20 | 193 字符 |
| R2 | 201.68 s / 15.0729 credits | 35.97 s / 3.1582 | 19 | 11/20 | 228 字符 |
| R3 | 170.92 s / 12.8633 credits | 39.53 s / 2.8724 | 13 | 14/20 | 160 字符 |

- 三次 `result.json` 均记录 `context_window: 400000`；命令均带
  `--context-window 400000`。DeepSeek-Flash 的模型目录提供
  `200000 / 400000 / 1000000` 三档，400K 是合法档位。
- `read_trace` 调用被限制在 bundle 的训练 rows；验证 rows 不在 bundle 里，
  也没有 `cases` 字段，因此无法从 agent 侧读取验证 trace/board。
- 验证聚合由 `scripts/qoder_evolve.py` 从上一轮 50-seed rows 计算，
  只把 `per_stage` 写进 bundle；逐 seed outcomes 被 `_validation_cases`
  丢弃，不落进 agent 输入。

## 4. 复现

```sh
# 固定训练 20 seeds（R1 用 base_v6；R2/R3 用上一轮候选库）
python -m skillloop.run --group dynamic --stages chefmao \
  --seeds 11,12,...,30 --workers 8 --stage-rules \
  --stage-decks configs/stage_decks.json \
  --library <current_lib> --loadout data/qoder/evolution/loadouts_round1 \
  --trace --trace-views --model DeepSeek-Flash \
  --out data/qoder/evolution/<round>_train.jsonl

# 自进化（R1 无 --validation-rows；R2/R3 传上一轮 50-seed rows，脚本只留聚合）
python -m scripts.qoder_evolve \
  --rows data/qoder/evolution/<round>_train.jsonl \
  --validation-rows data/gate/fixed50_r<k-1>/rows/b.jsonl \
  --library <current_lib> --stages chefmao --tag <tag> \
  --out data/qoder/proposals/<tag> --effort high --max-turns 40 \
  --context-window 400000

# 应用候选到库副本
python -m scripts.apply_qoder_proposal \
  --proposal data/qoder/proposals/<tag>/proposal.json \
  --base <current_lib> --out data/qoder/evolution/<next>_lib --tag <tag>

# 固定 50 seeds 验证（41–90）
python -m skillloop.run --group dynamic --stages chefmao \
  --seeds 41,42,...,90 --workers 8 --stage-rules \
  --stage-decks configs/stage_decks.json \
  --library <next>_lib --loadout data/qoder/evolution/loadouts_round1 \
  --model DeepSeek-Flash --out data/gate/fixed50_r<k>/rows/b.jsonl

python -m scripts.package_gate --stage chefmao --seeds 41,...,90 \
  --rows-a data/gate/fixed50_r<k>/rows/a.jsonl \
  --rows-b data/gate/fixed50_r<k>/rows/b.jsonl --alpha 0.025 \
  --out data/qoder/evolution/gate_fixed50_r<k> --tag c<k>_fixed50
```

## 5. 口径与限制

- **最终评测与验证是同一批 50 seeds**（41–90），这是本轮设计的要求；
  因此最终 p 不是独立留出检验，C3 在选择过程中已经通过 R1/R2 的聚合反馈
  间接看过这批种子的 3★ 率。报告把它标为「固定 50-seed 最终评测」，
  不当作无偏确认。
- 训练只固定 20 seeds（11–30）；每轮重跑当前库的 trace，因此同一 seed 的
  轨迹会因 Qoder 无 `temperature` 而翻转（R1 3★ 3/20，R2 1/20，R3 2/20）。
- 验证只给聚合，不给逐 seed outcome；这比 v3 的 140 局 per-seed 语料更严格，
  但仍允许 agent 根据上一轮 3★ 率调整方向。
- 真实 `data/skills/dyn_v4` 保持 `current=6`；三份候选库都在
  `data/qoder/evolution/` 的副本里，未入库。
