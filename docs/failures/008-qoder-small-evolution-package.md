# 008 — Qoder 小规模自进化包：一轮有害、一轮信号证伪

- status: closed（2026-12-03；100-seed 确认 +1pp、p=0.5，小样本正效应证伪；真实库未动，`current=6`）
- 证据：`data/qoder/evolution/`（训练行、copy library v12、package gate 报告；gitignored）；
  报告 [`../reports/qoder_evolution_smoke_20261203.md`](../reports/qoder_evolution_smoke_20261203.md)、
  [`../reports/qoder_large_sample_20261203.md`](../reports/qoder_large_sample_20261203.md)。
- 口径：Qoder `DeepSeek-Flash`，对局 `effort=none`、抽取 `effort=high`、8 workers；
  训练 seeds 11–15（R1）/16–20（R2），评测 seeds 21–40（R1/R2 20 seeds）、
  41–80（R2 40 seeds）、41–140（R2 100 seeds）。

## 现象

两轮都把 `data/skills/dyn_v4` 复制到 `data/qoder/evolution/lib*`，只对 `blanche`/`chefmao`
抽取并做逐包精确 McNemar：

| 轮 | 关 | 训练 3★ | 评测 seeds | base | candidate | Δ | 单侧 p | 结论 |
|---|---|---|---|---|---|---|---|---|
| R1 | blanche | 1/5 | 21–40（20） | 6/20 | 7/20 | +0.05 | 0.500 | 拒绝 |
| R1 | chefmao | 2/5 | 21–40（20） | 7/20 | 1/20 | **−0.30** | 0.996 | 拒绝（方向为负） |
| R2 | blanche | 2/5 | 41–60（20） | 5/20 | 6/20 | +0.05 | 0.500 | 拒绝 |
| R2 | chefmao | 1/5 | 41–60（20） | 1/20 | 5/20 | **+0.20** | 0.109 | 拒绝 |
| R2 | chefmao | 1/5 | 41–80（40） | 7/40 | 12/40 | **+0.125** | 0.113 | 拒绝 |
| R2 确认 | chefmao | 1/5 | 41–140（100） | 13/100 | 14/100 | **+0.010** | 0.500 | 拒绝；同 40 seeds 重跑不复现 |

R2 chefmao 的 +20pp 在扩到 40 seeds 后缩到 +12.5pp，扩到 100 seeds 后只剩
+1pp（见下节）；40 seeds 时 d10=3、d01=8，近似 95% CI ≈ [−0.03, +0.28]，仍跨 0。

## 为什么失败

- 训练块只有 5 seeds/关，抽取看到的是「这一小撮失败」，候选很容易过拟合具体 seed 的线路。
- Qoder 没有 `temperature`，同一 seed 的决策会变；20 seeds 的 +20pp 既可能是噪声，
  也可能是小样本选择偏差（与 `failures/007` 同型）。100-seed 重跑已证实这一点：
  同一 40 seeds 的 candidate 从 12/40 回到 7/40（见下节）。
- 每关原先只做 20–40 seeds 的精确检验；+12.5pp 在 40 seeds 下 p≈0.11，
  扩到 100 seeds 后归零，说明当时连「方向」都没有稳定下来。
- Qoder 抽取的候选文本偏长（R2 chefmao 322/369 字符），且同关出现重复 `skill_id`
  （代码自动改名 `_2`）；这些会让注入 prompt 拥挤，但不改变「效应不显著」的结论。

## 影响

- 两轮 0 个包被采纳；真实 `data/skills/dyn_v4` 的 `library.json`、`admission.json`、
  `history/*` 哈希逐一未变，`current=6`；`reports/loadouts` 也没有改动。
- 实验只写 `data/qoder/evolution/` 与 `data/gate/`（gitignored）。
- 不能把 R2 chefmao 的 +12.5pp 写成结论；100-seed 确认已把它证伪（+1pp，p=0.5）。

## 2026-12-03 v2 修复

Qoder 管线已改成两阶段（explore → propose）+ schema 校验：
`tools/qoder/schema.mjs` 拒绝重复 `skill_id`、>300 字符、跨关/跨层 `replaces`、
错误 stage pin、无 trace/decision 子串的 evidence quote；`tools/qoder/test-schema.mjs`
8/8。v2 smoke（timmie 2 局）validation ok，explore+propose 约 90 s / 5.4 credits。

结构化抽取路径也已接同一套 Python 校验（`skillloop/proposal.py`）：
重复 `skill_id` 直接拒绝（不再自动改名 `_2`）、>300 字符整条拒绝、非法/跨关
`replaces` 清空并记 `bad_replaces`（无重试循环时保留候选文本）；
`tests/test_skill_extract.py` 新增 322/369 字符、重复 id、跨关/跨层 replaces 的 fixture。
真实 Qoder 小抽取（timmie 2 局）2 条候选、0 rejected、0 errors、4.09 credits；name 24/30 字符、desc 198/146 字符、replaces 均为同关 stage_specific。
本失败条目的**小样本正效应**已由下节的 100-seed 确认证伪；schema 修复已落地。

## 2026-12-03 100-seed 确认：信号消失

预注册（`data/qoder/evolution/large_sample_plan.json`）的 H1 已执行：chefmao，
seeds 41–140，两臂各 100 局，base v6 vs `cand_v12_r2`，8 workers，单侧 α=0.025
（3 测试 Holm 下阈值 0.00833）：

| 臂 | 3★ | 比率 |
|---|---|---|
| base v6 | 13/100 | 0.130 |
| cand v12 | 14/100 | 0.140 |

Δ=+0.010，d10=11、d01=12，单侧 p=0.500，**拒绝**。95% CI（配对近似）
≈ [−0.084, +0.104]；按 13% 基线，100 seeds/臂对 15pp 效应只有约 75% 功效，
10pp 约 45%，5pp 约 16%（单侧 0.025 近似）。

### 同种子重跑不复现

把 100-seed 结果限制到旧的 41–80（同一库、同一 prompt、同一 loadout）：
base 7/40（旧 7/40），candidate **7/40（旧 12/40）**；candidate 有 11/40 个 seed
的 3★ 翻转，base 也有 10/40 翻转。逐行对比没有配置漂移
（`prompt_version=2026-11-25`、`system_hash=c54f2c04b8d4`、`skill_loadout_hash`
相同；`library_version`/`deck` 相同），变的是 `llm_calls`/`credits`/`rounds`。
行里 `provider=qoder_sdk`、`temperature_control=false`。

结论：Qoder 没有 `temperature`，同一 seed 不锁定对局轨迹；旧 40-seed 的
**+12.5pp** / `p=0.113` 是一次噪声抽样，不是可复现的效应。seed 配对只能对齐洗牌，
不能对齐 LLM 的决策随机性。

### 对后续的含义

- chefmao 候选不采纳；R2 的 +20pp/+12.5pp 从「值得扩样」改判为「已证伪」。
- timmie/blanche 两组按用户要求暂停，尚未执行；预注册的 3 测试 Holm 只消耗了 1 个。
- 以后 Qoder 包级检验要先把随机性处理掉：每臂每 seed 重跑 k 次取平均，
  或用非配对两样本检验并显著增大 n；不能把单次 seed 配对当成确定性 A/B。

详细数字与复现命令见 [`../reports/qoder_large_sample_20261203.md`](../reports/qoder_large_sample_20261203.md)。

## 2026-12-03 后续：对比式 agent 候选

两阶段 prompt 修复（两阶段都看到 `GAME_RULES_V2` / `deck_facts` / `special_rules_text` /
库内技能正文）后，Qoder agent 在 chefmao seeds 16–20（不重跑 rollout）上读
0★ seed 19 + 3★ seed 20，写 1 条 223 字符候选替换 `skill_chefmao`。
40 seeds 41–80：base 3/40 vs candidate 5/40，Δ+5pp，d10=2/d01=4，p=0.3438，
**未采纳**；wins 28/28、deaths< 3→5（legacy 100 seeds 是 win 78→73、deaths 13→14）。
方向符合「保 3★ 线、只修失败窗口」，但 40 seeds 功效不足。
随后把可观测样本从 5 局扩到 10 局（`r1_train`+`r2_train`，seeds 11–20，3★ 3/10），
explore 预算提到 4 read_row/4 read_trace/6 board；agent 读 11/13/19/15 四条 trace，
产出 2 条 186/152 字符候选（替换 `skill_chefmao`/`skill_chefmao_2`），validation ok，
**40-seed gate 尚未跑**；详细轨迹见同一报告 §6。

再把 130 条 `--no-trace` 的 Qoder 评测结局并入 case index（seeds 1–10、21–40、41–140），
共 140 局、26 个 3★、10 条可读 trace；v3 agent 读 8 条 trace，写 2 条 200/191 字符候选
（替换 `skill_chefmao`/`8_6_chefmao`）。40 seeds（base 行复用 v7 gate）：
base 3/40 vs v3 7/40，Δ+10pp，d10=1/d01=5，p=0.1094，**未采纳**；
3★ 3→7、wins 28→24、deaths< 3→7。比 v7（5/40，p=0.34）好，但 40 seeds 仍不足以过
α=0.025；100-seed base 已有 13/100，可作为下一轮确认的 base 行。
见 [`../reports/qoder_agent_contrastive_20261203.md`](../reports/qoder_agent_contrastive_20261203.md)。

之后用 **10 条 trace（seeds 11–20）** 重跑一轮（`write_diagnosis` 硬检查要求全部 10 条），
产出 1 条 212 字符候选（替换 `skill_chefmao`）。50 seeds 91–140：
base 6/50 vs candidate 9/50，Δ+6pp，d10=5/d01=8，**p=0.2905**；
α=0.025 和 α=0.05 都拒绝；3★ 6→9、wins 42→35、deaths< 6→9。
这一轮只用训练 trace，91–140 未进 agent 输入；v3 的 140 局语料把 41–140 的逐 seed
结局放进了 case index，又用 41–80 gate，**outcome leakage** 使 v3 的 p=0.1094 可能偏乐观。
验证/eval seeds 的 trace 和 outcome 都不应进候选生成。
见 [`../reports/qoder_10trace_50seed_20261203.md`](../reports/qoder_10trace_50seed_20261203.md)。

按「固定 20 训练 / 固定 50 验证 × 3 轮」再跑一次（训练 seeds 11–30，验证 41–90；
R2/R3 只喂上一轮 50-seed 聚合，不给逐 seed outcome/trace）：
R1 3★ 3/20 → C1 10/50（Δ+6pp，p=0.2905），R2 1/20 → C2 7/50（p=0.6128），
R3 2/20 → C3 7/50（最终，p=0.6128）；三轮 α=0.025/0.05 都拒绝。
每轮 `read_trace` 覆盖 11/20、11/20、14/20（> 一半），`context_window=400000`。
R1 的增益没有保留到最终；固定 50 验证与最终评测共用同一批种子，最终 p 不是独立留出。
见 [`../reports/qoder_fixed20_fixed50_3rounds_20261203.md`](../reports/qoder_fixed20_fixed50_3rounds_20261203.md)。

再按「固定 20 训练 / 50 验证 + skill 修改历史 + 长技能」跑 3 轮：
agent 看到每版完整正文与 accepted，候选上限 4096 估算 token（对局 prompt 不再截断），
验证通过才更新。R1 C1 8/50（p=0.5）、R2 C2 12/50（p=0.1796）、R3 C3 5/50（p=0.8062），
三轮都拒绝，库保持 v6；最终 91–140 评测 fresh base 11/50（同库同 seeds 历史行 6/50）。
C2 的「首杀后 1 骰切满血后台」是三轮里最强方向，但未过 α=0.025/0.05，不能入库。
见 [`../reports/qoder_history_longskill_3rounds_20261203.md`](../reports/qoder_history_longskill_3rounds_20261203.md)。

## 重开条件

1. 训练块 ≥20 seeds/关，评测包 ≥100 seeds（两臂 200 局），预注册并做 Holm；
2. 候选只允许同关、同层 `replaces`；`skill_id` 唯一、description ≤16000 字符且
   ≤4096 估算 token；
3. 先修正抽取 prompt 的重复 id / 长度约束，并用同一批 rows 做 A/B 比较候选文本；
4. 任何接受都必须走 `package_gate`/`skill_gate` 的配对证据；Qoder 自评不算；
5. Qoder 无 `temperature`：同 seed 重跑会翻转 ~25% 的 3★，所以包级检验需每臂
   重跑 ≥2 次取平均，或改用非配对两样本检验并增大 n；单次 seed 配对不构成
   可复现的 A/B。
