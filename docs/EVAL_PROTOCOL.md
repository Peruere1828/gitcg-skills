# EVAL_PROTOCOL — PvE 技能实验的评测口径

> 权威：本文件。任务定义见 [`PLAN.md §1`](../PLAN.md)；当前数字见 [`STATUS.md`](./STATUS.md)。

## 1. 对象

| 符号 | 含义 |
|---|---|
| `S` | 16 个关卡（`configs/npc/npc_stages_*.json`） |
| `K` | 每组每关的种子数（筛选 24，确认 50） |
| `g` | 实验组：`scripted` / `llm_empty` / `static` / `dynamic` |
| `x` | 一局的三星（1/0）；`objectives` 记录逐目标达成 |

四组只允许技能库不同；库/loadout 的缺省与覆盖规则：

| 组 | 库 | 推荐 loadout（需显式 `--loadout`） | `--library` 覆盖 |
|---|---|---|---|
| `scripted` | 无（无 LLM） | 不适用 | 不适用 |
| `llm_empty` | 无（规则在 system `GAME_RULES_V2`） | 不加载 | 忽略 |
| `static` | `data/skills/static_v1`（10 strategy，v3） | `reports/loadouts/v2` | 允许 |
| `dynamic` | `data/skills/dyn_v4`（当前准入 v6：10 strategy + 30 stage_specific；以 `admission.json` 的 `current` 为准） | `reports/loadouts/v4`（随库重建） | 允许 |

`rule` 层已删除：技能库只有 strategy/stage_specific，规则由 system 的 `GAME_RULES_V2` 提供；
loadout 规划器不再产出 rule/目标类 pin，历史 loadout 里的 rule pin 运行时也会被 `SkillAgentPolicy` 丢弃。

一局 **有效** 的条件：`error == 0` 且 `truncated == 0`；无效局不计入分母，但必须报数量。

## 2. 主指标

1. **三星率**（全部目标达成）= 主指标；
2. **逐目标达成率**（按目标类型聚合）= 诊断（哪类目标在丢分）；
3. 次指标：每局 LLM 调用数、token 消耗（回合数见 §2.1，不是单独的「次指标」）。

> 不要跨关直接平均「星数」：各关目标数 1–3 不等，stars 不可比；用三星率或「达成目标数/目标总数」。

## 2.1 二维主指标：三星率 + 达成三星的回合数

基准已饱和时单看三星率无法区分强弱，因此主指标固定为**两维**，必须同时报告：
（2026-11-25 新基线下 scripted 为 6/16 关 5/5、LLM 两组 4/16，已不再饱和；
仍保留两维，因为关卡间难度差异依然很大。）

| 指标 | 定义 | 口径 |
|---|---|---|
| 三星率 | 三星局 / 有效局 | 每关 + pooled（全关合并） |
| 达成三星的回合数 | **仅在三星局内**的 `rounds` 均值 | 每关 + pooled；括号内报 3★ 局数 |

规则：

1. **回合数只在 3★ 子集内可比**。未达三星的局没有「达成三星所需回合数」；把快速失败局混进来会奖赏「更快输掉」。因此条件均值是主口径。
2. 同时报无条件回合均值（全部有效局）仅作上下文；两者不可混读。
3. **高三星率但 3★ 局更慢的 run 不自动更好**：两维必须并列报告，不做未经声明的标量化。若两维冲突，按预注册的任务目标取舍（例如先保三星率，再在同三星率下比回合数），并在报告中写明。
4. 成对检验（`scripts/compare_groups.py`）输出两个门禁：
   - `gate`：三星率，`Δ = b − a`，`CI_low > 0` 才采纳；
   - `rounds_gate`：仅取**两侧都三星**的 `(stage, seed)` 对，`Δ = rounds_b − rounds_a`（**负 = b 更快**），`CI_high < 0` 才采纳；不足 2 关或 5 对时标 `insufficient`，不产出 CI。
5. 种子配对（`(stage, seed)`）是前提；条件子集的样本量小于全量，报告必须写出 `n_pairs` / `n_dropped`。

## 3. 统计

**主口径 = 按关配对**：

```
对每关 s：Δ_s = rate_g2(s) − rate_g1(s)     （同 seeds）
聚合：Δ̄ = mean_s(Δ_s)，SE = sd_s(Δ_s)/√16，CI = Δ̄ ± t(15)·SE
```

理由：16 关的三星率从 ~0.0 到 ~1.0（2026-11-25 基线：scripted 0/5–5/5），pooled 方差被关卡难度主导；配对后关卡难度抵消。
（上游项目的 pooled Wilson / cluster CI 见 `docs/PROVENANCE.md` 链接；本仓库不采用 pooled 作主判据。）

**功效（估算）**：每关 50 seeds 时，单关 Δ 的 SE ≈ 0.10；16 关聚合 SE ≈ 0.025 →
95% CI 可检出 **≥5pp** 的总体差异。24 seeds 只用于筛选（检出 ~8–10pp）。

## 4. 预注册规则

- 候选库版本 v_{n+1} 采纳条件：**留出/全关配对 Δ 的 CI 下界 > 0**；
- 若 CI 跨 0：不采纳，记入 `docs/failures/`；
- 每个实验组固定种子清单，**不允许事后换种子**；种子清单写进报告；
- 引擎/血量/卡池版本写进每个 run 的元数据（`engine.lock` + `hp_table.json`）。

### 4.2 多轮进化（2026-11-29 起）

- **评测块固定 seeds 6–10**，所有轮次共用；门禁只在这里比较（同 stage/seed 配对）。
- **训练块每轮更新**：round 3 用 11–15，round 4 用 16–20，依此类推；不重复使用已学过的块，
  避免「v6 在 1–5 已 76%、第二轮没有新失败」的问题（`failures/005`）。
- 每轮流程：当前库在训练块跑 80 局（`--trace`）→ `scripts.extract_skills`（版本号自动跳过
  `history/` 已有快照）→ `scripts.plan_loadout` 生成新版本 loadout → `scripts/skill_gate.py`
  以当前库为基线、候选为新版本，在评测块按 §4 判定；拒绝则回滚，下一轮换新训练块继续。
- 并发：训练与门禁都用 `--workers 2`（同时在飞 LLM 请求 ≤2）；门禁两臂串行。
- 多次在同一评测块上比较同一基线，名义 95% CI 不含多重比较校正；报告必须写明该轮是第几次
  使用评测块，且候选来自训练块、未参考评测块结果。
- 预算：每轮预计 ≤$1.2（训练 $0.34 + 抽取 ~$0.15 + 门禁 $0.68）；总预算见 `PLAN.md` D20。

### 4.3 固定 20 训练 / 50 验证 × N 轮（2026-12-02 起）

用于 chefmao 的多轮自进化迭代，和 §4.2 的「每轮换训练块」不同：

- **训练块固定 20 seeds（11–30）**，每轮都用当前库重跑 `--trace --trace-views`；
  同一 seed 的轨迹会因 Qoder 无 `temperature` 翻转，这是训练噪声，不是泄漏。
- **验证/入库块固定 50 seeds（41–90）**，每轮只跑候选臂（base 行固定复用），
  用 `scripts.package_gate --alpha 0.025` 判定。
- **验证与最终评测分块**：3 轮都用固定 41–90 做准入；3 轮结束后另跑
  91–140（新 50 seeds）作为最终评测。若三轮都拒绝，最终库就是未更新的基线。
  验证只给聚合，最终 p 仍报告，但不把 41–90 的验证 p 当作独立确认。
- **agent 可见性**：
  - 训练：20 条 trace 全部可读，`read_trace` 去重后至少覆盖
    `floor(N/2)+1`（20 条 → 11 条）；
  - 验证：只给上一轮的**聚合**（`n / 3★ / 3★率 / mean_stars / mean_rounds /
    objective_failures`）；逐 seed outcome、trace、decision view 都不进 bundle；
  - `read_trace`/`read_row`/`list_games`/`board_at_step` 只允许训练 rows；
    `data/gate`、`data/pilot` 对 workspace 工具 deny。
- **上下文**：agent 显式 `--context-window 400000`；Qoder 的 DeepSeek-Flash
  目录提供 200K/400K/1M 三档。
- **预算/并发**：训练 20 局 + 验证 50 局 + agent 3 轮，8 workers；一次
  50-seed 验证实测 14–15 min、约 100 credits。
- **更新规则（2026-12-03 起）**：每轮候选先在固定 50 seeds 上判；**通过才更新 skill，
  否则库保持不变**，下一轮仍从当前（未更新）库重跑训练 trace。
- **skill 修改历史**：`--history` 把每个版本的完整正文和 `accepted` 注入两阶段 prompt；
  `accepted=false` 的候选仍可见，但明确标记为未入库。历史只包含 skill 文本，
  不含验证 trace/逐 seed outcome。
- **长技能**：候选上限 16000 字符 / 4096 估算 token；`skillloop/loadout.py` 的
  `DESCRIPTION_LIMIT` 同步为 16000，对局 prompt 不截断。4k token 是上限，不是要求。
- **最终评测**：3 轮结束后在**新的 50 seeds（例如 91–140）**上跑最终库一次；
  若三轮都拒绝，最终库就是未更新的基线，报告必须写明这一点。

### 4.1 执行入口：`scripts/skill_gate.py`

规则由代码执行，不靠人工拼两个 run（实现 `skillloop/admission.py`）：

```sh
PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
"$PY" -m scripts.skill_gate --library data/skills/dyn_v4 \
    --base-version 6 --candidate-version 7 --seeds 6,7,8,9,10 \
    --workers 2 --budget 0.5 --out reports/gate --rollback-on-reject
```

- 两臂都从 `history/v{n}.json` 物化到 `data/gate/<tag>/libs/`，并**各自**重规划 loadout
  （采纳单位是「技能 + 冻结 loadout」）；
- 两臂**顺序**执行；`--workers` 上限为 2，等价于**同时在飞的 LLM 请求 ≤ 2**
  （一局同一时刻只发一个请求，`skillloop.run --workers N` = N 局并行）；
- **网格必须完整**：两臂的 `(stage, seed)` 有效集合一致且等于声明网格，否则直接
  `reject`（错误/截断局不能悄悄缩小分母），也不产出 CI；
- **模型必须真的被调用**：两臂 token 总量必须 > 0 且 `llm_errors == 0`，否则整轮记为
  **无效运行**（退出码 2，不写 ledger、不回滚）。key 过期时每步回落 expert，
  会产出「两臂完全相同」的假结论，见 `failures/006`；`--allow-zero-cost` 仅用于
  明确的脚本化诊断；
- 结论追加进 `<library>/admission.json`：`current` 只会前进到**被采纳**的版本；
  拒绝的候选保留在 `history/`，`--rollback-on-reject` 把 `library.json` 恢复为基准快照；
- 报告落 `reports/gate/<tag>/gate.md`（版本差异、逐关表、CI、成本、复现命令）；
- `--rows-a/--rows-b` 对归档 JSONL 复算，不调用引擎与模型（无 key 也可跑）；
- `python -m scripts.skill_gate --verify --library data/skills/dyn_v4` 是 CI 检查：
  从 ledger 记录的逐关 Δ 重算 `CI_low`/`accept`，并要求 `library.json` 版本 = `current`。
  `.github/workflows/tests.yml` 已接入；未过门禁或被手工改过的版本无法通过。

## 5. 可复现

- 每局记录 `stage / seed / deck / group / library_root / library_version / model / prompt_version / system_hash`，
  以及 `injected_skills`（该局实际注入的技能）与 `trace_meta.deciders`（各决策的实际决策方：LLM/脚本）；
  meta sidecar 现含 `code_sha / code_dirty / code_hash / prompt_version`（`code_hash` 覆盖
  `skillloop envs reps npc common` 的源码，排除 tests/docs/reports），逐局含 `system_hash`
  （该局实际 system 前缀哈希，非 LLM 组为空串）；`prompt_hash` 不再需要单独实现——`system_hash`
  即真实前缀指纹；resume 只由 `prompt_version` + `code_hash`（内容哈希）把关，
  `code_sha / code_dirty` 仅作 provenance 写入 meta，commit 或 `git add` 不会让同 `--out` 的续跑失效；
- run 元数据指纹里 `stages` 是关卡列表，关卡文件哈希在 `stages_file_sha1`；
  指纹使用**实际解析后的库根**（`llm_empty` 无技能库，库根为空）；
- 原始逐局 JSONL 落 `data/`（gitignore），聚合摘要落 `reports/`（入库）；
- LLM 温度 0；但本端点实测 `temperature=0` **不是字节级可复现**（只降低采样方差）。复现以 50 seeds 的统计而非单局复现为准。

## 6. 成本门禁（任何调用模型的 run）

上全量网格**之前**必须完成四步：

1. **小样本标定**：跑 1 关 × 1 种子（或 ≥20 次决策），测出 `completion_tokens/次`、`calls/局`、`$/局`；
2. **外推**：用已有 run 的逐局 JSONL 算出全量成本（无需联网/引擎）：
   `"$PY" -m scripts.estimate_cost --rows data/runs/llm_empty.jsonl --per-stage-seeds 50 --stages 16`
   （`scripts/run_all_groups.sh` 的四组输出为 `data/runs/<group>.jsonl`；也可用 `--games N`）；
   输出实测 `$/局`、`calls/局`、`completion tokens/次` 与 projected total；
3. **设上限**：写明本次预算上限并在运行环境设 `GITCG_LLM_BUDGET_USD`，由运行器在启动新局前检查累计 `cost_usd`（D11；普通 `skillloop.run` 与 `scripts/run_parked` 共用同一守卫）。
   触顶只停止启动新局，已在飞的局会跑完；因此超额最多是当时在飞局（含刚越过阈值的那一局）的成本，不随网格规模放大；
4. **写口径**：把 `completion_tokens/次`、`$/局`、预算上限三项写进该 run 的 meta 与报告。

> 没做标定的配置不得上全量。模型、`max_tokens`、`reasoning_effort`、并发任一变更都算**新配置**，需重新标定。

### 6.1 Qoder（credits）口径

Qoder 不返回 token 数，只返回 `credits`；`common/llm.py` 把它记进
`LLMUsage.credits`，逐局行/meta 写 `provider`、`credits`、`temperature_control=false`。
因此：

- **用量证据**：`skillloop/admission.py` 的 `require_model_usage` 接受
  `tokens > 0` **或** `credits > 0`；两者皆 0 仍判 `invalid`。
- **成本门禁**：第 1 步的 `$/局` 改为记录 `credits/局`；`GITCG_LLM_BUDGET_USD`
  对 Qoder 不生效（cost=0），额度由账号侧控制，报告写 `credits` 合计。
- **不可配对**：Qoder 没有 `temperature`，模型显示名 `DeepSeek-Flash`，与
  `deepseek-v4.1-flash` 不是同一服务栈；新 provider 的结果只能与同 provider
  的同配置 run 配对。
- **并发**：Qoder 桥允许 8 并发（用户 2026-12-03 决定）；引擎侧
  `--workers 8`。旧端点的「LLM 并发 ≤2」规则不适用于 Qoder。
- **effort**：对局 `none`，抽取/自进化 `high`；默认 effort 实测慢 10–30 倍，
  不得用于对局。

## 7. 可选：局内记录板（scratchpad）

`skillloop.run --scratchpad`（默认关）给 LLM 组加一块**每局独立**的工作记忆：模型可在
回复 JSON 里多写一个 `note`（1–3 句整体思路/当前轮计划/下一手意图），下一次决策把最新
`note` 原样放进 user message 前部。它不写技能库、不跨局，也不参与 `choice/used` 解析。

- **默认关**：prompt、system hash、`max_tokens=64` 与旧 run 完全一致，旧结果可直接比较。
- **A/B**：只能在**同 stages / 同 seeds** 下与关闭组配对；run 指纹已记录 `scratchpad`
  （`data/runs/<group>.jsonl.meta.json`），开启与关闭的 run 不能续写进同一个 `--out`。
- **成本**：每次 prompt 多一段记录板（≈ 记录板长度；上限 `note_max_chars=240`），
  且 `max_tokens` 从 64 提到 160。按 §6 重新标定 `completion_tokens/次`、`$/局` 后再上量。
- **缓存**：记录板说明追加在 stable system 末尾（可缓存）；记录板正文只在 user message
  （动态尾部），不会破坏 system prefix 的缓存键。

决策 user 段的固定顺序是**进度 → 局面 → 对局历史 → 合法动作**。对局历史（`skillloop.history`）
从上一次决策以来的公开事件与公开局面差生成，只含我方（P0）可见信息：对方手牌只给张数、
对方骰面不参与差分，刻意不做复盘式上帝视角；最多 12 行，首次决策没有该段。它属于动态尾部，
不改变 system prefix 的缓存键，但**改变了 prompt 结构**（`PROMPT_VERSION` 2026-11-25），
旧 run 不能与新 prompt 混跑/续跑。

同属可选项、默认关闭、各自进指纹的还有三个实验开关（只在显式 A/B 时成组使用）：

| 开关 | 作用 |
|---|---|
| `--round-plan` | 记录板改为轮级计划（隐含 `--scratchpad`）：每轮第一次决策提示「目标/本轮路线/风险/留骰」 |
| `--compact-render` | **仅复现历史**：回到旧紧凑 prompt。默认已使用完整 prompt：system 含 3.3 规则/反应表、双方角色全部技能与整套牌效果；user 局面含元素/武器、附着、支援/召唤物/状态/装备、手牌费用；候选带反应效果 |
| `--base-guard` | 只有模型引用了库内技能（strategy/stage_specific）时才采纳其选择；否则退回牌组 expert 的脚本动作 |
| `--base-guard-strict` | 配合 `--base-guard`，只认 `stage_specific` 或以 `_<stage>` 结尾的技能 id |
| `--override-kinds` | 只允许模型在这些高层动作类型上越权（如 `action_use_skill`），其余交还 expert |
| `--override-stages` | 只在这些关卡调用模型；其他关卡纯 expert，不产生 API 调用 |
| `--expert-hint` | 把 expert 的脚本建议写进 user message，作为模型的先验 |
| `--base-seed` | expert 的 tie-break seed（诊断用；比较时必须用同 seed 重跑 scripted） |
| `--reasoning` | 模型推理强度（默认 `none` 对局；`low`/`medium`/`high` 会把回复预算提到 12288 token） |
| `--stage-profiles` | 按关卡覆盖 era expert 规则参数（如 `configs/stage_profiles.json` 的 lan `setup_rounds=0`）；进指纹，treatment/control 可用同一画像比较 |

`--base-guard*` 只是**决策兜底**，不改变模型调用次数与 prompt；它用同一 LLM 选择做门控，
因此不会破坏同种子配对。该报告（`reports/dynamic_improvements_20261113.md`）里的
爬坡数值已随旧 prompt / NPC 随机骰作废，只保留机制设计可参考。
