# 自进化输入与对局决策 prompt（v2）

> 本文回答两件事：
> 1. **自进化时给到 agent 的内容**（A 结构化抽取 + B 两阶段 Qoder 分析 agent）；
> 2. **调用 LLM 做对局决策时的 prompt**。
>
> 所有 prompt 正文来自真实调用或 `evolve.mjs --dry-run` 的原样输出，不做二次渲染。
> 决策样本：[`decision_prompt_qoder.md`](./decision_prompt_qoder.md)；
> 抽取样本：[`reflection_prompt_qoder.md`](./reflection_prompt_qoder.md)；
> 设计说明：[`../qoder_evolution_agent_v2_20261203.md`](../qoder_evolution_agent_v2_20261203.md)。

## 1. 对局决策 prompt（Qoder）

真实样本：`reports/prompts/decision_prompt_qoder.md`（2 局、34 次调用、0 解析回退）。

- provider：`qoder_sdk`；对局 `reasoning_effort=none`、8 workers；
- `temperature` **不发送**（Qoder 没有该参数）；`max_tokens=64` 只是客户端字段，
  Qoder CLI 不强制执行；
- system 每次调用逐字节相同（sha256 前 12 位 `30d4296222ee`），user 每次不同。

system 的固定顺序（`skillloop.render` / `skillloop.prompt_v2`）：

1. 教练/助手角色；
2. `GAME_RULES_V2` 游戏规则；
3. 关卡特殊规则；
4. 本局牌组事实（角色/技能/牌组/名词解释）；
5. 本关目标与三星判定；
6. 候选「预计」优先级说明；
7. 注入技能（`llm_empty` 为空）；
8. 输出契约：只输出 JSON `{"choice": <int>, "used": [...]}`。

user 的固定顺序：进度 → 局面 → 对局历史（仅 P0 可见）→ 合法动作。

## 2. 自进化（A）：结构化抽取 agent

入口：`scripts/extract_skills.py` → `skillloop.extract.propose_candidates`。
真实 Qoder 样本：[`reflection_prompt_qoder.md`](./reflection_prompt_qoder.md)（1 次调用，
`effort=high`，2 条候选，0 解析错误，5.057 credits）。

给到 agent 的内容：

| 块 | 来源 | 作用 |
|---|---|---|
| 失败统计 | `failure_profiles()` | 三星期望、失败 objective、平均回合 |
| 量化 | `skillloop.extract.parse_metrics` | 骰子、手牌、元素反应、对方技能频次 |
| 固定牌组 | `configs/stage_decks.json` + 资产库 | 角色/卡牌 id 与名称、效果 |
| 关卡规则 | `configs/npc/special_rules.json` | 初始支援、开局效果 |
| 现有技能 | base library 相关 + 通用技能 | 避免重复；允许同关同层 `replaces` |
| 代表回放 | 失败局 + 三星局（≤2 条） | 定位具体决策错误 |
| 输出契约 | system 末尾 | 每关 ≤2 条、`stage_specific`、`conditions`、`replaces` |

实际观测：2 次调用 / 0 errors / 4 条候选；`replaces` 命中同关同层；全局 strategy 未改写。
已知问题：每轮 1 次重复 `skill_id`（自动改名 `_2`）、R2 chefmao 322/369 字符。
v2 的 Qoder 管线与结构化抽取路径（`skillloop/proposal.py`）都已拒绝这两类；
真实 Qoder timmie 小抽取 2 candidates / 0 rejected / 0 errors / 4.09 credits（desc 198/146）。

## 3. 自进化（B）：两阶段 Qoder 分析 agent

入口：`scripts/qoder_evolve.py`（构建索引）→ `tools/qoder/evolve.mjs`（Phase 1 explore →
Phase 2 propose）。两阶段各用独立 system prompt，Phase 2 不再拿到探索工具。

> **2026-12-03 更新**：两阶段现在都注入 `GAME_RULES_V2`（4031 字符）、`deck_facts`
> （角色/元素/卡牌计数）、`special_rules_text`、per-stage 统计、case 索引和库内技能正文；
> phase 1 要求写 `winning_line`（3★ seed/step/quote/contrast），20 条 trace 的 explore
> 预算为 4 list_games / 16 read_row / 14 read_trace / 16 board_at_step；phase 2 要求每条
> 候选同时引用 3★ 与失败证据、每关 ≤2 条。`write_diagnosis` 硬检查 `read_trace` 去重后
> 至少覆盖训练集一半以上（`floor(N/2)+1`；20 条 → 11 条），不要求读完。agent 显式
> `--context-window 400000`（DeepSeek-Flash 有 200K/400K/1M 三档）。
> 验证只给上一轮 50-seed 的聚合（n/3★率/objective failures）与 `accepted`；逐 seed
> outcome 和 trace 都不进 agent。`--history` 注入每个版本的完整 skill 正文和 accepted，
> 让 agent 避免重复被拒绝的规则。候选上限 16000 字符 / 4096 估算 token，对局 prompt
> 不再截断（`DESCRIPTION_LIMIT=16000`）。固定 20 训练 / 50 验证 × 3 轮、验证通过才更新：
> R1 C1 8/50（p=0.5）、R2 C2 12/50（p=0.1796）、R3 C3 5/50（p=0.8062），均拒绝；
> 最终 91–140 为未更新的 base v6，fresh 11/50。下面 3.2/3.3 是旧版原文；
> 当前原文以 `tools/qoder/prompts.mjs` 和 `evolve.mjs --dry-run` 为准，实测见
> [`../qoder_fixed20_fixed50_3rounds_20261203.md`](../qoder_fixed20_fixed50_3rounds_20261203.md)、
> [`../qoder_history_longskill_3rounds_20261203.md`](../qoder_history_longskill_3rounds_20261203.md)。

### 3.1 证据索引（`data/qoder/bundles/<tag>.json`）

v2 只给索引，不再内嵌 12 KB trace：

| 字段 | 内容 |
|---|---|
| `rows_path` / `n_valid` / `seeds` / `stages` / `views_available` | 口径 |
| `cases` | 每局 stage/seed/3★/stars/failed/llm_calls/llm_errors/trace_lines/views |
| `per_stage` | n/3★/平均星/平均回合/失败 objective/最好、最差、3★ 的 seed |
| `library` | 版本、40 条技能的 id/layer/stages/name/description/replaces |
| `admission` | current/baseline/最近 5 条门禁 |
| `stage_decks` / `special_rules` / `expert_decks` | 固定牌组、关卡规则、可用 expert deck |
| `game_rules` / `deck_facts` / `special_rules_text` | 决策 prompt 同款规则、角色/卡牌计数、人类可读关卡规则 |

原始逐局内容由工具按需读取：

| 工具 | 输出 |
|---|---|
| `list_games` | 紧凑 cases（≤80 条） |
| `read_row` | 单局元数据/目标（无 trace） |
| `read_trace` | `compact_trace` 原始行（分页） |
| `board_at_step` | `decision_views[step]` 的紧凑场面 + `decision_meta` 的 chosen/legal |
| `gitcg_run` | scripted/expert `npc.eval`（≤2 关、≤4 seeds、≤8 workers） |
| `write_diagnosis` | 校验后写 `diagnosis.json` |
| `write_proposal` | 校验后写 `proposal.json` |

`board_at_step` 依赖 `skillloop.run --trace-views` 写入的 `decision_views` / `decision_meta`；
存储的是 masked player_view（对方骰子/手牌隐藏，P1 字段返回 `"masked"`）；需要公开对方骰子时
用 trace/prompt log。旧行没有时明确返回 `available:false`，不伪造局面。
`scripts/qoder_inspect.py` 是同一数据源的人类 CLI。

### 3.2 Phase 1 explore：system（原文）

````
You are the evidence explorer for a GITCG (Genius Invokation TCG) skill self-evolution round.
Your ONLY job is to inspect real games and write a diagnosis. Do NOT write skill candidates or a proposal; a second phase does that.

TOOLS
- list_games(rows_path, stage?, seed?, limit?): compact cases.
- read_row(rows_path, stage, seed): run metadata/objectives.
- read_trace(rows_path, stage, seed, offset, limit): rendered replay lines.
- board_at_step(rows_path, stage, seed, step): stored player view + legal actions at decision index step (0-based global index; not the engine's per-seat step).
- gitcg_run: scripted/expert npc.eval only (<=2 stages, <=4 seeds, <=8 workers; --raw under data/qoder/workspace/).
- write_diagnosis: validate and write the diagnosis JSON.

TOOL BUDGET (hard)
- <=2 list_games, <=2 read_row, <=2 read_trace, <=4 board_at_step, <=1 gitcg_run.
- Do NOT read configs/source; the case index and stage context below are the rules/deck facts.
- After the budget, write_diagnosis immediately. Do not scan every step.

WORKFLOW
1. list_games; pick 1-2 stages with the lowest three-star rate and at least one losing game.
2. For each chosen stage, read one losing row and its trace. Call board_at_step at 2-4 decisive steps: one before the first knockout, one in the final third / before the second knockout, and one at a missed kill or exposed end-of-round.
3. Optionally run ONE scripted experiment only if it distinguishes two explanations. Do not run LLM policies.
4. write_diagnosis by turn 8, then answer with the same JSON.

EVIDENCE RULES
- stage/seed/step must come from the tools. step is the 0-based index you passed to board_at_step.
- quote is 4-240 chars copied verbatim from read_trace output or board_at_step's chosen/legal label. The validator rejects a quote that is not a substring.
- observation is 10-300 chars and concrete: explain the action/HP/dice fact. No invented cards/HP.
- Do not put skill ids or full skill text in the diagnosis; candidate_directions are short hints for phase 2.
- If views_available is true, board_at_step works for every recorded decision (0..n_views-1); do not claim the exact board is unavailable or ask for a rerun.
- If views_available is false, use read_trace and say exact board is unavailable; recommend rerunning with --trace-views. Do not pretend a view exists.

OUTPUT (write_diagnosis)
{
  "summary": "one paragraph, max 1200 chars",
  "stage_findings": [
    {
      "stage": "timmie",
      "diagnosis": "root cause, max 1500 chars",
      "quantitative": {"dice": "...", "hand": "...", "reactions": "...", "opponent": "..."},
      "evidence": [
        {"stage": "timmie", "seed": 12, "step": 10,
         "quote": "4-240 chars copied verbatim from read_trace or the chosen/legal label",
         "observation": "10-300 chars, concrete action/HP/dice from the board"}
      ],
      "candidate_directions": ["short direction, no full skill text"]
    }
  ],
  "experiments": [{"args": ["..."], "exit": 0, "takeaway": "..."}],
  "open_questions": ["..."]
}
````

### 3.3 Phase 1 explore：user（原文）

````
Rows: data/runs/qoder_views_probe.jsonl
Evidence bundle: data/qoder/bundles/views_v2.json
views_available: true
Stage summary (n / 3★ / failures):
{
  "timmie": {
    "n": 2,
    "three_star": 1,
    "rate": 0.5,
    "failures": {
      "defeated_less_than": 1
    }
  }
}
Stage objectives (type + text):
{
  "timmie": [
    {
      "type": "win",
      "text": "赢得胜利"
    },
    {
      "type": "win_within_rounds",
      "text": "5回合内胜利"
    },
    {
      "type": "defeated_less_than",
      "text": "胜利时，角色被击倒次数小于2"
    }
  ]
}
Stage context (decks/rules):
{
  "stage_decks": {
    "timmie": {
      "deck": "keqing_jihua",
      "notes": "post-rules era matrix 3★ 5/5 (seeds 1-5, stage_rules on)"
    }
  },
  "special_rules": {
    "timmie": {
      "stage": "timmie",
      "display": "提米",
      "display_en": "Timmie",
      "region": "mondstadt",
      "challenge_title": "两个丘丘人",
      "rule_text": "我方支援区初始存在一张「提米」。",
      "initial_supports": [
        {
          "name": "提米",
          "card_id": 322007,
          "removable": true,
          "removable_verified": false,
          "removable_basis": "标准支援牌（GCG_CARD_ASSIST）；HoYoWiki 规则只写「初始存在」，未标注不可弃置；未做游戏内溢出替换实测。",
          "card_text": "每回合自动触发1次：此牌累积1只「鸽子」。如果此牌已累积3只「鸽子」，则弃置此牌，抓1张牌，并生成1点万能元素。"
        }
      ],
      "effects": [],
      "special_rules": [
        "initial_support:timmie"
      ],
      "legacy_special_rules": [],
      "verified": true,
      "source": "https://baike.mihoyo.com/ys/obc/content/1335/detail",
      "source_api": "https://api-static.mihoyo.com/common/blackboard/ys_obc/v1/content/info?app_sn=ys_obc&content_id=1335",
      "source_note": "HoYoWiki（观测枢）NPC 条目 1335 的「挑战目标or特殊规则」块，冒险挑战「两个丘丘人」；抓取日期 2026-11-02。"
    }
  }
}
Case index (may be truncated):
[
  {
    "stage": "timmie",
    "seed": 11,
    "three_star": true,
    "stars": 3,
    "failed": [],
    "llm_calls": 23,
    "llm_errors": 0,
    "trace_lines": 0,
    "views": 53,
    "provider": "qoder_sdk"
  },
  {
    "stage": "timmie",
    "seed": 12,
    "three_star": false,
    "stars": 2,
    "failed": [
      "defeated_less_than"
    ],
    "llm_calls": 26,
    "llm_errors": 0,
    "trace_lines": 0,
    "views": 54,
    "provider": "qoder_sdk"
  }
]

Inspect the failing cases with the raw-data tools, then write the diagnosis.
````

Phase 1 输出 `diagnosis.json`，每条 finding 必须带 `evidence`：
`{stage, seed, step, quote, observation}`。`quote` 必须逐字出现在
`read_trace` 行或 `board_at_step` 的 chosen/legal 标签里；`step` 是 0-based
全局 decision 索引（不是引擎的 per-seat step）。

### 3.4 Phase 2 propose：system（原文）

````
You are the skill writer for a GITCG skill self-evolution round.
You receive a validated diagnosis from phase 1. Do NOT explore, do not run experiments, and do not re-read raw rows. Write at most 3 stage_specific candidates.

MACHINE VALIDATION (write_proposal enforces it; a violation returns the exact issue list)
- skill_id: unique, 3-64 chars of [a-z0-9_], not an existing library id unless replaces equals it.
- layer: exactly "stage_specific".
- skill_name: 4-80 chars.
- description: 20-300 chars, trigger -> concrete action/priority; no generic "pay attention".
- conditions.stages: exactly [candidate.stage].
- conditions.objective_types: only objectives that exist for that stage; enemies only real ids; round_max optional.
- replaces: null, or an existing stage_specific skill of the same stage.
- evidence: 1-3 refs copied from the diagnosis; stage/seed/step must exist; step must be inside stored views when views exist; quote must be a literal substring of the trace or chosen/legal label.
- Every candidate must cite at least one evidence ref. A candidate without evidence is rejected.
- Write skill_name and description in Chinese (the game prompt and library are Chinese). Keep skill_id ASCII snake_case.
- If write_proposal returns issues, fix the JSON and retry (at most 2 retries).

OUTPUT (write_proposal)
{
  "summary": "one paragraph, max 1200 chars",
  "stage_findings": [
    {"stage": "timmie", "diagnosis": "copied/condensed from the diagnosis",
     "evidence": [{"stage": "timmie", "seed": 12, "step": 10, "observation": "..."}]}
  ],
  "candidates": [
    {
      "stage": "timmie",
      "skill_id": "unique_lower_snake_case_3_64",
      "layer": "stage_specific",
      "skill_name": "4-80 chars",
      "description": "20-300 chars: trigger -> action/priority",
      "replaces": null,
      "conditions": {"stages": ["timmie"], "objective_types": ["defeated_less_than"],
                     "enemies": ["hilichurl"], "round_max": 5},
      "evidence": [{"stage": "timmie", "seed": 12, "step": 10,
                    "quote": "verbatim trace line or chosen/legal label",
                    "observation": "concrete observation"}]
    }
  ],
  "experiments": [{"args": ["..."], "exit": 0, "takeaway": "..."}],
  "next_actions": ["..."]
}
````

### 3.5 Phase 2 propose：user（原文）

````
Rows: data/runs/qoder_views_probe.jsonl
Library: data/skills/dyn_v4
Existing library index (id / layer / stages):
[
  {
    "id": "1_marjorie",
    "layer": "stage_specific",
    "stages": [
      "marjorie"
    ]
  },
  {
    "id": "1_timaeus",
    "layer": "stage_specific",
    "stages": [
      "timaeus"
    ]
  },
  {
    "id": "2_timmie",
    "layer": "stage_specific",
    "stages": [
      "timmie"
    ]
  },
  {
    "id": "5_4_1_marjorie",
    "layer": "stage_specific",
    "stages": [
      "marjorie"
    ]
  },
  {
    "id": "5_irontonguetian",
    "layer": "stage_specific",
    "stages": [
      "irontonguetian"
    ]
  },
  {
    "id": "7_lan",
    "layer": "stage_specific",
    "stages": [
      "lan"
    ]
  },
  {
    "id": "8_6_chefmao",
    "layer": "stage_specific",
    "stages": [
      "chefmao"
    ]
  },
  {
    "id": "buyun_cryo_shield_geo_strip_and_burst_buyun",
    "layer": "stage_specific",
    "stages": [
      "buyun"
    ]
  },
  {
    "id": "buyun_five_round_all_in_tempo_buyun",
    "layer": "stage_specific",
    "stages": [
      "buyun"
    ]
  },
  {
    "id": "buyun_geo_reaction_two_hits_buyun",
    "layer": "stage_specific",
    "stages": [
      "buyun"
    ]
  },
  {
    "id": "r1_0_wagner",
    "layer": "stage_specific",
    "stages": [
      "wagner"
    ]
  },
  {
    "id": "r1_blanche",
    "layer": "stage_specific",
    "stages": [
      "blanche"
    ]
  },
  {
    "id": "r1_r2_timmie",
    "layer": "stage_specific",
    "stages": [
      "timmie"
    ]
  },
  {
    "id": "skill_blanche",
    "layer": "stage_specific",
    "stages": [
      "blanche"
    ]
  },
  {
    "id": "skill_blanche_2",
    "layer": "stage_specific",
    "stages": [
      "blanche"
    ]
  },
  {
    "id": "skill_chefmao",
    "layer": "stage_specific",
    "stages": [
      "chefmao"
    ]
  },
  {
    "id": "skill_chefmao_2",
    "layer": "stage_specific",
    "stages": [
      "chefmao"
    ]
  },
  {
    "id": "skill_irontonguetian",
    "layer": "stage_specific",
    "stages": [
      "irontonguetian"
    ]
  },
  {
    "id": "skill_irontonguetian_2",
    "layer": "stage_specific",
    "stages": [
      "irontonguetian"
    ]
  },
  {
    "id": "skill_lan",
    "layer": "stage_specific",
    "stages": [
      "lan"
    ]
  },
  {
    "id": "skill_liusu",
    "layer": "stage_specific",
    "stages": [
      "liusu"
    ]
  },
  {
    "id": "skill_liusu_2",
    "layer": "stage_specific",
    "stages": [
      "liusu"
    ]
  },
  {
    "id": "skill_marjorie",
    "layer": "stage_specific",
    "stages": [
      "marjorie"
    ]
  },
  {
    "id": "skill_shitou",
    "layer": "stage_specific",
    "stages": [
      "shitou"
    ]
  },
  {
    "id": "skill_shitou_2",
    "layer": "stage_specific",
    "stages": [
      "shitou"
    ]
  },
  {
    "id": "skill_timaeus",
    "layer": "stage_specific",
    "stages": [
      "timaeus"
    ]
  },
  {
    "id": "skill_uncletian",
    "layer": "stage_specific",
    "stages": [
      "uncletian"
    ]
  },
  {
    "id": "skill_uncletian_2",
    "layer": "stage_specific",
    "stages": [
      "uncletian"
    ]
  },
  {
    "id": "skill_wagner",
    "layer": "stage_specific",
    "stages": [
      "wagner"
    ]
  },
  {
    "id": "skill_wagner_2",
    "layer": "stage_specific",
    "stages": [
      "wagner"
    ]
  },
  {
    "id": "strat_burst_timing",
    "layer": "strategy",
    "stages": []
  },
  {
    "id": "strat_card_draw",
    "layer": "strategy",
    "stages": []
  },
  {
    "id": "strat_dice_economy",
    "layer": "strategy",
    "stages": []
  },
  {
    "id": "strat_end_round",
    "layer": "strategy",
    "stages": []
  },
  {
    "id": "strat_equipment_timing",
    "layer": "strategy",
    "stages": []
  },
  {
    "id": "strat_focus_fire",
    "layer": "strategy",
    "stages": []
  },
  {
    "id": "strat_mulligan",
    "layer": "strategy",
    "stages": []
  },
  {
    "id": "strat_protect_low_hp",
    "layer": "strategy",
    "stages": []
  },
  {
    "id": "strat_reaction",
    "layer": "strategy",
    "stages": []
  },
  {
    "id": "strat_switch_cost",
    "layer": "strategy",
    "stages": []
  }
]
Stage objectives (type + text; objective_types must use the type keys):
{
  "timmie": [
    {
      "type": "win",
      "text": "赢得胜利"
    },
    {
      "type": "win_within_rounds",
      "text": "5回合内胜利"
    },
    {
      "type": "defeated_less_than",
      "text": "胜利时，角色被击倒次数小于2"
    }
  ]
}
Diagnosis:
{
  "summary": "dry-run placeholder",
  "stage_findings": [],
  "experiments": [],
  "open_questions": []
}

Write the candidates with write_proposal. Do not add prose outside the JSON.
````

Phase 2 只拿到 Phase 1 的 diagnosis、library 索引和 stage objective 词表；
不再注册 raw-data / `gitcg_run` 工具。`write_proposal` 的 zod + 语义校验会拒绝：

- 重复 `skill_id`、`skill_id` 复用库内已有 id（除非 `replaces` 指向它）；
- `description >300` 字符、`skill_name` 越界、`layer != stage_specific`；
- `replaces` 不存在/跨关/跨层、`conditions.stages != [stage]`；
- `evidence` 缺失、`quote` 不是 trace/decision 标签子串、`step` 越界；
- `objective_types` 不在该关真实目标里。

### 3.6 实际 v2 运行

`data/qoder/proposals/v2_smoke2/`（`views_v2` 包，timmie 2 局）：

| 阶段 | 墙钟 | credits | 结果 |
|---|---|---|---|
| explore（首轮） | 53.82 s | 2.7567 | `diagnosis.json` 4.1 KB，3 条 evidence |
| propose（首轮） | 26.09 s | 1.6877 | `proposal.json` 5.2 KB，validation ok |
| explore（终版） | 54.4 s | 3.0023 | step 20 残血未换人，4 条 evidence |
| propose（终版） | 37.82 s | 2.4339 | 3 条中文候选，validation ok |

中文候选复跑（propose-only）：38.64 s / 2.2534 credits，3 条候选，
`skill_name` 8–9 字、`description` 67–91 字、每条 1–2 个 evidence，validation ok。
对比旧单阶段：232.48 s / 11.9865 credits；v2 约 **80 s / 4.4 credits**，且约束由
schema 强制，不再依赖自然语言提醒。

### 3.7 实际候选样例

```json
{
  "stage": "timmie",
  "skill_id": "timmie_low_hp_forced_switch",
  "layer": "stage_specific",
  "skill_name": "残血强制换人保击破预算",
  "description": "当前出战角色≤3血、后排有≥8血角色且目标限制被击倒<2次时，优先选择合法换人而不是用骰子打技能；先把残血角色撤下，再考虑输出。",
  "replaces": null,
  "conditions": {
    "stages": [
      "timmie"
    ],
    "objective_types": [
      "defeated_less_than"
    ],
    "round_max": 5
  },
  "evidence": [
    {
      "stage": "timmie",
      "seed": 12,
      "step": 20,
      "quote": "use_skill:0:1,4,4",
      "observation": "Ganyu 1/12 血出战且有合法换人时，LLM 仍用技能，随后被反击击倒；应先换人保住击破预算。"
    },
    {
      "stage": "timmie",
      "seed": 12,
      "step": 23,
      "quote": "play_card:6:8",
      "observation": "Ganyu 已 0/12，仅剩 1 颗骰却用于打牌；第一次击破已发生，目标容错只剩一次。"
    }
  ]
}
```

## 4. 检查结论

- 旧 prompt 的三个实测问题（重复 id、322/369 字符、候选与证据脱节）在 v2 管线中
  由 `tools/qoder/schema.mjs` 拦截：重复 id/长度/replaces/stage pin/quote 都有单测
  （`node tools/qoder/test-schema.mjs` 8/8）。
- 两阶段拆分后，Phase 2 的 system 只讲契约，Phase 1 只讲勘探；工具预算
  （≤2/2/2/4）避免反复读同一局。
- `board_at_step` 让 agent 能看到具体 step 的 HP/骰子/手牌/合法动作；旧行没有
  `--trace-views` 时明确降级到 trace，不编造。
- 真实库/ledger 未动；v2 运行只写 `data/qoder/proposals/`。

## 5. 复现

```bash
source scripts/qoder_env.sh
# 训练时写入逐决策视图（供 board_at_step）
python -m skillloop.run --group llm_empty --stages timmie --seeds 11,12 \
  --workers 2 --trace-views --model DeepSeek-Flash --out data/runs/qoder_views.jsonl

# 构建索引并跑两阶段
python -m scripts.qoder_evolve --rows data/runs/qoder_views.jsonl \
  --library data/skills/dyn_v4 --tag demo --max-turns 12

# 只跑 propose（复用已有 diagnosis）
node tools/qoder/evolve.mjs --bundle data/qoder/bundles/demo.json \
  --phase propose --diagnosis data/qoder/proposals/demo/diagnosis.json \
  --out data/qoder/proposals/demo_propose

# 原始数据/局面检查
python -m scripts.qoder_inspect list --rows data/runs/qoder_views.jsonl
python -m scripts.qoder_inspect board --rows data/runs/qoder_views.jsonl \
  --stage timmie --seed 12 --step 10

# schema 单测
node tools/qoder/test-schema.mjs
```
