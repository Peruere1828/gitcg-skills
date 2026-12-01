# 自进化输入与对局决策 prompt

> 本文回答两件事：
> 1. **自进化时给到 agent 的内容**（结构化抽取 agent + Qoder 分析 agent）；
> 2. **调用 LLM 做对局决策时的 prompt**。
>
> 所有 prompt 正文来自真实调用或 `evolve.mjs --dry-run` 的原样输出，不做二次渲染。
> 决策样本：[`decision_prompt_qoder.md`](./decision_prompt_qoder.md)；
> 抽取样本：[`reflection_prompt_qoder.md`](./reflection_prompt_qoder.md)。

## 1. 对局决策 prompt（Qoder）

真实样本：`reports/prompts/decision_prompt_qoder.md`（2 局、34 次调用、0 解析回退）。

- provider：`qoder_sdk`；对局 `reasoning_effort=none`、8 workers；
- `temperature` **不发送**（Qoder 没有该参数）；`max_tokens=64` 只是客户端字段，
  Qoder CLI 不强制执行；
- system 每次调用逐字节相同（sha256 前 12 位 `30d4296222ee`），user 每次不同。

system 的固定顺序（`skillloop.render` / `skillloop.prompt_v2`）：

1. 教练/助手角色；
2. `GAME_RULES_V2` 游戏规则（准备、投掷、行动、结束、反应、关键词）；
3. 关卡特殊规则（`configs/npc/special_rules.json`，本轮 `llm_empty` 未启用
   `--stage-rules`，所以为空）；
4. 本局牌组事实：我方角色/技能、对方角色/技能、我方牌组、名词解释；
5. 本关目标与三星判定；
6. 候选动作的「预计」优先级说明；
7. 注入的学习技能（`llm_empty` 为空；`static`/`dynamic` 才有）；
8. 输出契约：只输出 JSON `{"choice": <int>, "used": [...]}`。

user 的固定顺序：进度（第 R 轮/上限/未完成目标）→ 局面（双方角色 HP/能量/附着/装备/状态、
骰子、手牌、支援/召唤物、牌堆）→ 对局历史（仅 P0 可见信息）→ 合法动作（需求/支付/目标/
反应预览/引擎「预计」）。首次决策没有历史段。

## 2. 自进化（A）：结构化抽取 agent

入口：`scripts/extract_skills.py` → `skillloop.extract.propose_candidates`。
真实 Qoder 样本：[`reflection_prompt_qoder.md`](./reflection_prompt_qoder.md)（1 次调用，
`effort=high`，2 条候选，0 解析错误，5.057 credits）。

### 2.1 给到 agent 的内容

| 块 | 来源 | 作用 |
|---|---|---|
| 失败统计 | `failure_profiles()` | 每关三星期望、失败 objective 及次数、平均回合 |
| 量化 | `skillloop.extract` | 骰子可用/支付、手牌打出/调和/留存、元素反应次数、对方技能频次 |
| 固定牌组 | `configs/stage_decks.json` + 资产库 | 角色/卡牌 id 与名称、技能/卡牌效果 |
| 关卡规则 | `configs/npc/special_rules.json` | 初始支援、开局效果、特殊规则 |
| 现有技能 | base library 的相关 + 通用技能 | 避免重复；允许 `replaces` 同关同层技能 |
| 代表回放 | 该关失败局 + 三星局（最多 2 条） | 定位具体决策错误；`--trace` 行才带 |
| 输出契约 | system 末尾 | 每关最多 2 条、`skill_id`/`skill_name`/`layer`/`conditions`/`replaces` |

system 还强制四类量化分析：骰子利用率、手牌利用率、元素反应、对方规律；
候选至少一条要引用量化数字。抽取输出是 `stage_specific`，不允许改写跨关 `strategy`。

### 2.2 实际观测

- 2 次调用（2 关各 1 次）、0 errors、4 条候选；`finish_reason=stop`，无截断。
- `replaces` 命中同关同层技能；`conditions.stages` 正确；全局 strategy 未被改写。
- 已知问题：
  - 每轮 1 次重复 `skill_id`（同关两条候选落到同一基础 id），代码自动改名 `_2`；
  - R2 chefmao 两条描述 322/369 字符，超过注入侧常用的 300 字符。
- 建议 prompt 增加：`skill_id` 唯一、不得复用 existing_ids（除非 `replaces`）、
  description ≤300 字符；然后用同一批 rows 做候选文本 A/B。

## 3. 自进化（B）：Qoder 分析 agent

入口：`scripts/qoder_evolve.py`（构建证据包）→ `tools/qoder/evolve.mjs`（一次 SDK query）。
它比 A 多了「读仓库 + 跑脚本化实验 + 写提案」的工具面，但**不直接入库**。

### 3.1 证据包（`data/qoder/bundles/<tag>.json`）

| 字段 | 内容 |
|---|---|
| `source` / `generated_at` | 训练 JSONL 路径、生成时间 |
| `n_rows` / `n_valid` / `seeds` / `stages` / `model` / `group` | 口径 |
| `library` | 当前库版本、40 条技能的 id/layer/stage/name/description(≤300)/replaces |
| `admission` | `current`、baseline、最近 5 条门禁转场（from/to/accepted/reason） |
| `stage_decks` | 每关固定牌组（`deck` + notes） |
| `special_rules` | 每关 `rule_text`/`initial_supports`/effects |
| `expert_decks` | 20 个 `npc.eval` 可用的 expert deck slug |
| `per_stage` | 每关 n/三星期望/平均星/平均回合/失败 objective/最好、最差、3★ 代表行（含 trace） |

本轮 smoke 包：`data/qoder/bundles/smoke_timmie.json`，5 局、1 关，
`timmie` 3/5 3★、失败 objective `defeated_less_than=2`、最好局 seed 11 / 3★ / 3 回合。 关键字段（截断，完整包 53 KB）：

````
{
  "n_rows": 5,
  "n_valid": 5,
  "seeds": [
    11,
    12,
    13,
    14,
    15
  ],
  "stages": [
    "timmie"
  ],
  "library": {
    "library_version": 6,
    "n_skills": 40
  },
  "admission": {
    "current": 6,
    "baseline": 6,
    "n_transitions": 5
  },
  "stage_decks": {
    "timmie": {
      "deck": "keqing_jihua",
      "notes": "post-rules era matrix 3★ 5/5 (seeds 1-5, stage_rules on)"
    }
  },
  "expert_decks": [
    "aywolfskirk",
    "beidou_skirk_ayaka",
    "double_geo_navia",
    "dual_mualani_stacks",
    "dvalin_bonk"
  ],
  "per_stage": {
    "timmie": {
      "n": 5,
      "three_star": 3,
      "three_star_rate": 0.6,
      "mean_stars": 2.6,
      "mean_rounds": 3.8,
      "objective_failures": {
        "defeated_less_than": 2
      }
    }
  }
}
````

### 3.2 给到 agent 的 system（原文）

````
You are the analysis agent for a GITCG (Genius Invokation TCG) skill self-evolution project.
You receive one evidence bundle built from a training run and the current skill library.
Your job is diagnostic: find why specific stages fail, propose concrete skill candidates,
and optionally run scripted-policy experiments to test a hypothesis.

TOOL PROTOCOL (important, saves turns)
- The tools are exposed through mcp_call. Do NOT call mcp_get or mcp_list; you already have the schemas below.
- Read a file: mcp_call({"toolName":"mcp__gitcg__workspace_read","arguments":{"path":"...","limit":120}})
- List a dir:  mcp_call({"toolName":"mcp__gitcg__workspace_list","arguments":{"path":"..."}})
- Search:      mcp_call({"toolName":"mcp__gitcg__workspace_search","arguments":{"query":"...","glob":"*.json"}})
- Experiment:  mcp_call({"toolName":"mcp__gitcg__gitcg_run","arguments":{"args":["-m","npc.eval",...],"timeout_s":300}})
- Write final: mcp_call({"toolName":"mcp__gitcg__write_proposal","arguments":{"proposal":{...}}})
- Do not inspect npc/eval.py or other source code. The bundle and the command template are enough.

HARD RULES
- The only readable paths are inside this repository.
- Never attempt to read .secrets, .env, .git, node_modules, or any path outside the repo.
- The only command runner is gitcg_run. It allows only scripted/expert npc.eval (<=2 stages, <=4 seeds, <=8 workers, --raw under data/qoder/workspace/), scripts.estimate_tau, scripts.compare_eval_runs.
- Do NOT run LLM policies, do NOT modify the library or admission ledger, do NOT run the gate.
- A deterministic paired gate decides admission. You produce evidence and candidates; you never admit a skill.
- Budget: at most ONE experiment. If the bundle is enough, skip experiments and write the proposal immediately.
- Do NOT list or search data/runs; the bundle already contains the per-stage statistics and representative traces. Do not inspect source code.
- Aim to write the proposal by turn 10 and answer by turn 14.

EXPERIMENT TEMPLATE (use a deck from bundle.expert_decks; stage_decks may name a non-expert deck):
["-m","npc.eval","--stages","<stage>","--deck","<expert_deck>","--seeds","<one seed>","--policy","expert:<expert_deck>","--workers","1","--raw","data/qoder/workspace/qoder_probe.jsonl"]

Evidence bundle: data/qoder/bundles/smoke_timmie.json
Bundle summary: {"rows":5,"stages":["timmie"],"seeds":[11,12,13,14,15],"library_version":6,"run_model":[],"per_stage":{"timmie":{"n":5,"three_star":3,"rate":0.6,"mean_stars":2.6,"failures":{"defeated_less_than":2}}},"stage_decks":{"timmie":"keqing_jihua"}}
Sandbox: {"workspace":"/home/ubuntuaaa/projects/gitcg-skills","denied":[".secrets",".git","node_modules","tools/qoder/node_modules","data/qoder/secrets","reports/raw",".env"],"commands":["python -m npc.eval","python -m scripts.estimate_tau","python -m scripts.compare_eval_runs"]}

Final answer: output exactly one JSON object with this shape:
{
  "summary": "one paragraph",
  "stage_findings": [{"stage": "...", "diagnosis": "...", "evidence": ["..."]}],
  "candidates": [{"stage": "...", "skill_id": "...", "layer": "stage_specific", "skill_name": "...", "description": "...", "replaces": "optional-existing-id"}],
  "experiments": [{"args": ["..."], "exit": 0, "takeaway": "..."}],
  "next_actions": ["..."]
}
Write the same object to write_proposal before you finish.
````

### 3.3 给到 agent 的 user（原文）

````
Analyze the training run in data/qoder/bundles/smoke_timmie.json. Read the bundle first (it is compact JSON; use limit=400 if your reader needs it), then the current library (data/skills/dyn_v4/library.json) and the stage rules (configs/npc/special_rules.json). Focus on the stages with the lowest three-star rate and the failed objectives. Propose at most 3 candidates. Run at most one experiment, only if it distinguishes two explanations. Write the final proposal JSON and then answer with the same JSON.
````

### 3.4 工具面与边界

| 工具 | 允许范围 |
|---|---|
| `workspace_read` / `workspace_list` / `workspace_search` | 仅仓库内；realpath 校验；拒绝 `.secrets`、`.env`、`.git`、`node_modules`、`reports/raw` |
| `gitcg_run` | 仅 `python -m npc.eval`（scripted/expert policy；≤2 关、≤4 seeds、≤8 workers；`--raw` 必须在 `data/qoder/workspace/`）、`scripts.estimate_tau`、`scripts.compare_eval_runs` |
| `write_proposal` | 只写 `data/qoder/proposals/<tag>/proposal.json` |

内置 `Bash`/`Read`/`Write`/`Edit`/`Web` 由 `tools: []` + `disallowedTools` 关闭；
PAT 只在宿主内存，不进 daemon env；子进程 env 清洗 `QODER*`/`GITCG_LLM*`/`DEEPSEEK*`。

### 3.5 实际一次运行（强制实验）

`data/qoder/proposals/smoke_experiment/`：

- 另一次常规分析：16 turns、232.48 s、11.9865 credits、`subtype=success`，
  产出 11.8 KB `proposal.json`；
- 强制实验的 8-turn 运行：85.62 s、5.7968 credits、`subtype=success`；
- `gitcg_run` 实测：`--stages timmie --deck superconduct_aggro --seeds 11
  --policy expert:superconduct_aggro --workers 1` → **exit 0，2.75 s**；
- 提案含 3 条 timmie 候选、1 条实验记录、后续动作；
- 没有改库/ledger；提案只写到 `data/qoder/proposals/`。

实验记录（提案原文）：

```json
{
  "args": [
    "-m",
    "npc.eval",
    "--stages",
    "timmie",
    "--deck",
    "superconduct_aggro",
    "--seeds",
    "11",
    "--policy",
    "expert:superconduct_aggro",
    "--workers",
    "1",
    "--raw",
    "data/qoder/workspace/qoder_probe.jsonl"
  ],
  "exit": 0,
  "takeaway": "stdout tail: '[npc-eval] games=1 win_rate=1.000 three_star_rate=1.000 -> .../reports/npc/20261201T061828_npc_eval.json'. The stage is comfortably 3-star-achievable with an expert deck/policy on seed 11 (1 game, 3★, 2.75s), so the keqing_jihua 2★ games are a play-line/skill-text problem, not a stage-rule or stage-difficulty problem. Caveat: seed 11 was already the successful best example, so this probe confirms the ceiling but does not by itself isolate the seed-12 regression."
}
```

## 4. 结论

- 对局 prompt 与旧 provider 共用同一套 system/user 结构；Qoder 只改变了
  「请求参数」（无 temperature、max_tokens 不生效）和记账（credits）。
- 自进化有两条路径：A 是结构化抽取（每关最多 2 条，直接进候选库）；
  B 是 Qoder agentic 分析（证据包 + 工具 + 提案，仍由 gate 决定）。
- 两条路径的 prompt 都能正常解析；当前可修点是抽取的 `skill_id` 唯一性与
  描述长度。真实库未被污染（见 `reports/qoder_evolution_smoke_20261203.md`）。

## 5. 复现

```bash
# 决策样本（Qoder，2 局）
source scripts/qoder_env.sh
GITCG_LLM_TRACE=/tmp/opencode/trace_qoder_decision2.jsonl \
  python -m skillloop.run --group llm_empty --stages timmie --seeds 11,12 \
  --workers 2 --model DeepSeek-Flash --out data/runs/qoder_prompt_sample2.jsonl

# 抽取样本（Qoder，high）
GITCG_LLM_TRACE=/tmp/opencode/trace_qoder_extract.jsonl \
  python -m scripts.extract_skills --rows data/runs/qoder_prompt_sample2.jsonl \
  --base data/skills/dyn_v4 --out /tmp/opencode/qoder_extract_sample \
  --only-stages timmie --effort high --max-tokens 32768 --dry-run

# 生成 markdown（真实 trace，不二次渲染）
python -m scripts.prompt_samples decision \
  --trace /tmp/opencode/trace_qoder_decision2.jsonl \
  --rows data/runs/qoder_prompt_sample2.jsonl --out reports/prompts/decision_prompt_qoder.md
python -m scripts.prompt_samples reflection \
  --trace /tmp/opencode/trace_qoder_extract.jsonl \
  --rows data/runs/qoder_prompt_sample2.jsonl --base data/skills/dyn_v4 \
  --out reports/prompts/reflection_prompt_qoder.md

# Qoder 分析 agent 的 system/user（不调用模型）
node tools/qoder/evolve.mjs --bundle data/qoder/bundles/smoke_timmie.json \
  --out data/qoder/proposals/dry_doc --dry-run
```
