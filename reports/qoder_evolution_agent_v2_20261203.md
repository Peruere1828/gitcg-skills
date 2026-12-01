# 自进化 agent v2：分阶段 prompt、原始数据工具与 schema 校验（2026-12-03）

> 问题不是“信息不够”，而是旧 prompt 同时干太多事：读统计、读回放、做四类量化、
> 写候选、填 replaces/conditions；bundle 是压缩后的，agent 看不到原始逐局；
> 约束只写在自然语言里。实测后果：重复 `skill_id`、322/369 字符描述、候选与证据脱节
> （[`failures/008`](../docs/failures/008-qoder-small-evolution-package.md)）。

## 1. 结论

| 项 | 旧 | v2 |
|---|---|---|
| LLM 调用 | 1 个 query 干全部 | **2 个 query**：explore（诊断）+ propose（写候选） |
| 输入 | 53 KB bundle，内嵌 12 KB trace | **索引**（rows_path/cases/per_stage/library/rules），原始行按需读 |
| 工具 | 读文件 + 1 次实验 + 写提案 | `list_games/read_row/read_trace/board_at_step` + 1 次实验 + `write_diagnosis`；Phase 2 只有 `workspace_read` + `write_proposal` |
| 约束 | 自然语言 | **zod + 语义校验**：唯一 id、≤300 字符、同关同层 replaces、stage pin、evidence quote |
| 证据 | 自由文本 | `{stage,seed,step,quote,observation}`；quote 必须是 trace/decision 标签子串 |
| 对局场面 | 看不到 | `--trace-views` 存 `decision_views`/`decision_meta`；`board_at_step` 精确读取 |
| 实测 | 232 s / 12.0 credits，0 采纳 | explore 53.8 s / 2.76 + propose 26.1 s / 1.69，validation ok |

## 2. 两个角色的设计输入

**oracle（架构）**：
- 2 次常驻 query（勘探+诊断 / 写候选），修复循环按需；不要把四类量化交给模型算，
  应工具化；约束必须由 schema/校验器强制，不能靠 prompt 提醒。
- 每条候选至少 1 个失败局 evidence，quote 必须能在 trace/board 中机械核对；
  自动改名/自动截断是故障源，应拒绝并返回错误，而不是静默修补。
- 数据层：`DecisionRecord.player_view` 已在内存里，渲染 trace 时顺手持久化；不要
  依赖重放（LLM 局不可重放）。

**designer（信息架构）**：
- bundle 只能当索引，绝不能当内容源；逐级下钻 `list_games → read_row → read_trace
  → board_at_step`，每次 ≤4 KB。
- 证据引用格式要模型好写、校验器好查：`stage/seed/step + quote`；
  禁止“bundle 聚合数字”充当候选证据。
- 反模式：整读 JSONL、反复重读同一行、边翻证据边写候选、为凑数抄回放。
- prompt 删/留/拆：删掉“不要读 data/runs”“按 turn 10 写提案”这类压力；
  保留 gate 边界、sandbox 清单、一次实验预算；拆成角色/工具协议/阶段 playbook。

## 3. 阶段设计

```
bundle 索引（确定性）
  → Phase 1 explore（agentic，high）
      list_games → read_row/read_trace → board_at_step ×≤4（含第一次击倒前、最后 1/3、第二次击倒前） → 可选 1 次 gitcg_run
      → write_diagnosis（校验）
  → Phase 2 propose（无探索工具）
      diagnosis + library index + stage objectives
      → write_proposal（zod + 语义校验，失败返回 issue list，最多重试 2 次）
  → 确定性 gate（agent 不接触 ledger/library）
```

Phase 1 的硬预算：`list_games` ≤2、`read_row` ≤2、`read_trace` ≤2、
`board_at_step` ≤4、`gitcg_run` ≤1；turn 8 前写 diagnosis。Phase 2 不注册
raw-data/`gitcg_run`，避免重新探索。

## 4. 工具契约（已实现）

| 工具 | 参数 | 输出/限制 |
|---|---|---|
| `list_games` | `rows_path, stage?, seed?, limit?` | 紧凑 cases：stage/seed/3★/stars/failed/llm_calls/trace_lines/views |
| `read_row` | `rows_path, stage, seed` | 元数据/目标；不含 trace/views |
| `read_trace` | `rows_path, stage, seed, offset?, limit?` | `compact_trace` 原始行，分页 |
| `board_at_step` | `rows_path, stage, seed, step` | `decision_views[step]` 的紧凑场面 + chosen/legal；存储的是 masked player_view（对方骰子/手牌隐藏）；旧行返回 `available:false` |
| `gitcg_run` | `args, timeout_s?` | scripted/expert `npc.eval`（≤2 关、≤4 seeds、≤8 workers；`--raw` 限 `data/qoder/workspace/`） |
| `write_diagnosis` | `diagnosis` | 校验后写 `diagnosis.json` |
| `write_proposal` | `proposal` | 校验后写 `proposal.json`；失败返回 issue list |

数据层：`skillloop.run --trace-views` 在行里追加
`decision_views`（`DecisionRecord.player_view` 的 JSON）和 `decision_meta`
（player/seat_step_index/request_type/chosen/legal/used_dice/decider）。
`scripts/qoder_inspect.py` 是同一数据源的人类 CLI（list/row/trace/board）。

## 5. Schema 与校验

`tools/qoder/schema.mjs`（zod）：

- `skill_id`：3–64 `[a-z0-9_]`；提案内唯一；不得复用库内 id（除非 `replaces` 指向它）。
- `layer`：`stage_specific`。
- `skill_name`：4–80；`description`：20–300；单行。
- `conditions.stages`：恰好 `[stage]`；`objective_types` 必须是该关真实目标；
  `enemies`/`round_max` 可选。
- `replaces`：null 或库内同关同层 `stage_specific` id。
- `evidence`：1–3 条；`stage/seed/step` 必须存在；`quote` 必须是 trace 行或
  chosen/legal 标签的逐字子串；`step` 在 `decision_views` 范围内。
- `candidates` ≤3；`stage_findings` ≤4；`experiments` ≤2。

错误以 `field: message` 返回给 `write_proposal`，模型在 Phase 2 内修复；
最终 `evolve.mjs` 再校验一次，失败则退出 1，不进入 gate。

## 6. 实测

`data/qoder/proposals/v2_smoke2/`（timmie 2 局，views 可用）：

| 阶段 | 墙钟 | credits | 结果 |
|---|---|---|---|
| explore | 54.4 s | 3.0023 | diagnosis 4.1 KB，4 条 evidence（含 step 20/23） |
| propose | 37.82 s | 2.4339 | proposal 5.2 KB，3 条中文候选，validation ok |
| propose（中文复跑） | 38.64 s | 2.2534 | 3 条候选，name 8–9 字，desc 67–91 字 |

对比旧单阶段：232.48 s / 11.9865 credits。v2 的候选：
- `timmie_low_hp_forced_switch`（11 字名，64 字描述，2 条 evidence）
- `timmie_scarce_dice_switch_first`（13 字名，54 字描述，2 条 evidence）
- `timmie_protect_last_two_bodies`（11 字名，64 字描述，2 条 evidence）

全部通过 `skillloop` 的 300 字符/唯一 id/同关同层 replaces 校验；
quote 来自 `board_at_step` 的 chosen/legal 标签。

## 7. 实现文件

| 文件 | 作用 |
|---|---|
| `tools/qoder/prompts.mjs` | Phase 1/2 system/user |
| `tools/qoder/schema.mjs` | zod + 语义校验（id/长度/replaces/stage/evidence/quote） |
| `tools/qoder/evolve.mjs` | 两阶段编排、MCP 工具、transcript/result |
| `tools/qoder/sandbox.mjs` | `runInspect` 白名单子进程；路径/命令边界 |
| `scripts/qoder_inspect.py` | raw row/trace/board CLI |
| `scripts/qoder_evolve.py` | 索引 bundle（schema_version=2，cases/rows_path，无内嵌 trace） |
| `skillloop/run.py` | `--trace-views` 持久化 views/meta；fingerprint 只在开启时加 key |
| `tests/test_qoder_inspect.py` | board/denial/case 单测 |
| `tools/qoder/test-schema.mjs` | 8 个 schema 用例（重复 id/超长/坏 quote/跨关 replaces 等） |
| `reports/prompts/self_evolution_agent.md` | 两阶段 prompt 原文与复现 |
| `skillloop/proposal.py` | 结构化抽取的共享 Python 校验（唯一 id/≤300/同关同层 replaces） |
| `tests/test_skill_extract.py` | 322/369 字符、重复 id、跨关/跨层 replaces fixture |

## 8. 权衡与未做

- **成本**：2 次 query 比 1 次多约 30–50%，但旧管线一次坏候选会浪费整个配对 gate
  （小时级 + 几十 credits）；v2 的 explore+propose 约 90 s / 5.4 credits。
- **views 体积**：一局 20–50 个决策，每 view ~6 KB → 120–300 KB/局；只在
  `--trace-views` 显式开启时写入，`data/*` gitignored。
- **未做**：deterministic `stage_metrics` 工具（bundle 已有 per-stage 统计）、
  `write_note` 中间笔记、第三阶段 repair query（当前靠 `write_proposal` 的
  issue list 在 Phase 2 内修复）。
- **已补**：结构化抽取路径 `skillloop/extract.py` 接 `skillloop/proposal.py`，
  与 Qoder 共用唯一 id/≤300/同关同层 replaces 规则；重复 id 不再 `_2`。
  真实 Qoder timmie 小抽取：2 candidates / 0 rejected / 0 errors / 4.09 credits，
  name 24/30、desc 198/146、replaces `r1_r2_timmie`/`2_timmie`（同关）。
- **开放问题**：views 是否需要压缩成 digest（当前精确但体积大）；Phase 2 修复
  次数是否要单独统计；是否把同一 schema 用到结构化抽取路径。

## 9. 复现

```bash
source scripts/qoder_env.sh
python -m skillloop.run --group llm_empty --stages timmie --seeds 11,12 \
  --workers 2 --trace-views --model DeepSeek-Flash --out data/runs/qoder_views.jsonl
python -m scripts.qoder_evolve --rows data/runs/qoder_views.jsonl \
  --library data/skills/dyn_v4 --tag demo --max-turns 12
node tools/qoder/test-schema.mjs
python -m scripts.qoder_inspect board --rows data/runs/qoder_views.jsonl \
  --stage timmie --seed 12 --step 10
```
