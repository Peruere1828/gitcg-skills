# 用 OpenCode Go `hy4-flash` 重复实验结论（2026-12-21）

> 目标：不使用 Qoder，改用 OpenCode Go 的 `hy4-flash`（provider `opencode_go`）
> 重复 [`experiments_final_conclusions_20261220.md`](./experiments_final_conclusions_20261220.md)
> 中与 provider 相关的实验结论（§4.3–§8 与 §5.1 规则卷）。
> 口径：同一批 12 个带 `stage_specific` 的关卡，同 `(stage, seed)` 配对，主指标 `three_star`，
> 精确 McNemar + 关卡聚类 bootstrap 95% CI；跨 provider 数字不配对。原始 JSONL 在
> `data/runs/hy4/`（gitignore），聚合结果在 [`reports/hy4/`](./hy4/)，驱动脚本
> [`scripts/run_hy4_replication.sh`](../scripts/run_hy4_replication.sh)、汇总脚本
> [`scripts/summarize_hy4.py`](../scripts/summarize_hy4.py)。

## 0. 方法与运行信息

| 项 | 取值 |
|---|---|
| 模型 / provider | `hy4-flash` / `opencode_go`（`https://opencode.ai/inference/go/openai/v1`） |
| 温度 / 推理 | `temperature=0`（meta `temperature_control=true`）；对局默认 `reasoning=none`，`plan_low` 每轮 `low`，`low` 每次决策 `low` |
| 关卡 | 12 个有 `stage_specific` 的关：blanche, buyun, chefmao, irontonguetian, lan, liusu, marjorie, shitou, timaeus, timmie, uncletian, wagner |
| 种子 | 主块 241–252（n=144/臂）；`plan_low` 241–246（n=72/臂）；`low` 241–242（n=24/臂） |
| 库 / loadout | `dyn_v4` v6（`v4_ss_only` / `v4` / `random3_a` / `random3_b` / `all40`）、`dyn_v6_placebo`、`static_v1` v3（`reports/loadouts/v2`） |
| Prompt / 代码 | `prompt_version=2026-11-25`，`code_sha=dac1ddc3`，`code_dirty=false`，`code_hash=6054fae6bc6a` |
| 引擎 | `engine_lock=d3961dd5d34d`，`hp_table=cfb8988b37c4`，`stages_file_sha1=da3ad153e409` |
| 数据质量 | 主实验 1,632 局全部 `error=0`/`truncated=0`；`llm_errors` 只在 `low`（49/531 次调用，9.2%）与 `low_empty`（63/563，11.2%）出现，其余臂 0 |
| 总成本 / 计算 | 主实验 $12.68（1,632 局）；另 48 局温度复现检查 $0.37；合计 1,680 局 / $13.06 / 33,551 次对局 LLM 调用 + 779 次计划调用（[`overview.json`](./hy4/overview.json)） |

`run_hy4_replication.sh` 用 8 并发顺序执行所有臂（阶段一 04:46–07:57 UTC，阶段二 07:57–11:46 UTC）。
成本标定：1 关 2 种子 smoke 约 $0.0064/局、48.9 s/局（2 worker）；各臂实际 $/局与耗时见表。

## 1. 规则理解探针（对应 §5.1）

25 道四选一规则题，题面与选项打乱同前；`GITCG_LLM_MODEL=hy4-flash`。

| 配置 | 正确 | 准确率 | 成本 | 用时 |
|---|---:|---:|---:|---:|
| system 含规则，`reasoning=none` | 25/25 | 100% | $0.000296 | 2.46 s |
| system 不含规则，`reasoning=none` | 20/25 | 80% | $0.000111 | 2.10 s |
| system 含规则，`reasoning=low` | 25/25 | 100% | $0.000567 | 6.94 s |

**结果。** 有规则时三臂中两臂满分，prompt 内的规则文本足以让 `hy4-flash` 答对全部题；
但与 Qoder 三臂均 25/25 不同，`hy4-flash` 去掉规则文本后掉到 20/25（80%）。
因此“模型不需要规则块、规则块可能是冗余的”这一条在 `hy4-flash` 上不成立；规则仍在 system
`GAME_RULES_V2` 注入是必要的口径。证据：[`hy4/probe_rules_*.json`](./hy4/)。

## 2. 基线、技能库与内容特异性、选法（对应 §1/§2/§4.3/§5/§6）

主块 12 关 × seeds 241–252，n=144/臂，全部同窗口。

| 臂 | 3★ | 3★率 | Wilson 95% | $/局 | 秒/局 | llm 调用/局 | 备注 |
|---|---:|---:|---|---:|---:|---:|---|
| `scripted` | 67/144 | 46.5% | [38.6, 54.7] | $0 | 2.9 | 0 | 无 LLM |
| `empty` | 82/144 | 56.9% | [48.8, 64.7] | $0.0053 | 61.6 | 22.0 | 仅规则 |
| `curated`（`v4_ss_only`） | 89/144 | 61.8% | [53.7, 69.3] | $0.0049 | 60.6 | 21.9 | 2–3 条 ss |
| `top5`（`v4`） | 99/144 | 68.8% | [60.8, 75.8] | $0.0049 | 62.0 | 21.1 | 3 ss + 2 strategy |
| `static` | 70/144 | 48.6% | [40.6, 56.7] | $0.0047 | 63.6 | 20.9 | static_v1 v3 |
| `placebo` | 91/144 | 63.2% | [55.1, 70.6] | $0.0057 | 69.6 | 22.0 | 同 id/条件/文本预算、跨关换文本 |
| `random3_a` | 92/144 | 63.9% | [55.8, 71.3] | $0.0058 | 68.4 | 22.2 | 全库随机 3 条 |
| `random3_b` | 84/144 | 58.3% | [50.2, 66.1] | $0.0057 | 67.7 | 22.0 | 全库随机 3 条（另一抽样） |
| `all40` | 94/144 | 65.3% | [57.2, 72.6] | $0.0137 | 91.8 | 22.0 | 全库 40 条，13× 文本 |
| `round_plan` | 100/144 | 69.4% | [61.5, 76.4] | $0.0060 | 68.8 | 21.6 | 每轮写 note、不额外思考；见 §3 |

关键配对比较（完整 15 组见 [`hy4/main_block.md`](./hy4/main_block.md)）：

| 比较 | n | A→B | Δ | d10/d01 | p(双侧) | 关聚类 95% |
|---|---:|---|---:|---:|---:|---|
| `empty → scripted` | 144 | 82→67 | −10.4pp | 39/24 | 0.077 | [−31.2, +7.6]pp |
| `empty → static` | 144 | 82→70 | −8.3pp | 29/17 | 0.104 | [−18.8, +2.1]pp |
| `curated → static` | 144 | 89→70 | −13.2pp | 35/16 | **0.011** | [−25.0, −2.1]pp |
| `empty → curated` | 144 | 82→89 | +4.9pp | 16/23 | 0.337 | [−4.2, +12.5]pp |
| `empty → top5` | 144 | 82→99 | **+11.8pp** | 15/32 | **0.019** | [+2.8, +20.1]pp |
| `empty → placebo` | 144 | 82→91 | +6.2pp | 19/28 | 0.243 | [−2.8, +14.6]pp |
| `curated → placebo` | 144 | 89→91 | +1.4pp | 24/26 | 0.888 | [−8.3, +10.4]pp |
| `curated → random3_a` | 144 | 89→92 | +2.1pp | 19/22 | 0.755 | [−6.9, +10.4]pp |
| `curated → random3_b` | 144 | 89→84 | −3.5pp | 26/21 | 0.560 | [−13.2, +6.9]pp |
| `random3_a → random3_b` | 144 | 92→84 | −5.6pp | 27/19 | 0.302 | [−12.5, +2.1]pp |
| `curated → all40` | 144 | 89→94 | +3.5pp | 17/22 | 0.522 | [−4.9, +13.2]pp |
| `curated → top5` | 144 | 89→99 | +6.9pp | 10/20 | 0.099 | [−0.7, +13.9]pp |
| `top5 → placebo` | 144 | 99→91 | −5.6pp | 28/20 | 0.312 | [−18.1, +5.6]pp |
| `top5 → static` | 144 | 99→70 | −20.1pp | 40/11 | 5.7e−5 | [−32.6, −7.6]pp |

**分析与结论。**

1. **基线方向复现**：`empty`（56.9%）高于 `scripted`（46.5%，+10.4pp，p=0.077，n=144 下不显著）
   与 `static`（48.6%）；`curated` 显著高于 `static`（+13.2pp，p=0.011），`top5` 高于 `static`
   `+20.1pp`（p=5.7e−5）。与 §1.3/§2 中“手写静态策略不优于空库、学习库/动态库优于 static”的方向一致。
2. **技能文本效应比 Qoder 小且不均匀**：4 个“按选法”技能臂 `curated/random3_a/random3_b/all40`
   相对 `empty` 的平均差为 **+5.4pp**（聚类 95% CI [−1.2, +11.5]；各臂 +1.4…+8.3pp 均不显著）；
   只有包含 2 条 strategy 的 `top5` 达到 +11.8pp（p=0.019）。Qoder 选法块四个技能臂相对空库
   为 +10.4…+15.3pp，本模型明显更弱。
3. **内容特异性未复现**：`curated` vs `placebo` 为 **+1.4pp**（p=0.888，CI 含 0），
   placebo（63.2%）与 curated（61.8%）几乎相同，且两者都比空库高约 5–6pp；
   Qoder 报告的是 `ss_only` 相对 placebo 约 +8.3pp（240 对，p=0.047）。本块 n=144，
   不能排除约 5pp 小差异，但点估计方向不支持“正确文本相对错配文本有额外收益”。
4. **选法仍无可检出的差异**：`curated` vs `random3_a/b` 为 +2.1/−3.5pp，vs `all40` +3.5pp
   （p 均 ≥0.52）；两次随机抽样相差 −5.6pp（p=0.30），与 Qoder 的 4–5pp 随机波动一致。
   `all40` 文本量约 13×（$0.0137 vs $0.0049/局、91.8 vs 60.6 s/局）但没有额外收益；
   “随机 3 条即可、不需要逐关精选/全库注入”在 `hy4-flash` 上成立。
5. **层级差异仍不能确认**：`top5` 比 `curated` +6.9pp（单侧 p=0.049，双侧 p=0.099，
   关聚类 CI 含 0），仅处在边缘；无法据此断言 strategy 层在 `hy4-flash` 上有稳定增益。
6. **round_plan 出现正信号**：相对 `curated/plain` +7.6pp（全 144 对，双侧 p=0.061，
   CI [+1.4,+13.2]；6 种子子集 +12.5pp，p=0.022）；详见 §3。

## 3. 混合思考（对应 §7）

`plain` = `curated`（2–3 条 stage_specific，不思考）；`round_plan` 每轮写 note 但不额外推理；
`plan_low` 每轮 extra 一次 `low` 推理；`low` 每次决策都 `low` 推理。

**A. 6 种子块（seeds 241–246，n=72/臂，含无技能对照）：**

| 臂 | 3★ | 3★率 | 平均星 | $/局 | 秒/局 | plan 调用/局 |
|---|---:|---:|---:|---:|---:|---:|
| `plain`（`curated`） | 43/72 | 59.7% | 2.333 | $0.0052 | 62.6 | 0 |
| `round_plan` | 52/72 | 72.2% | 2.500 | $0.0063 | 69.5 | 0 |
| `plan_low` | 54/72 | 75.0% | 2.611 | $0.0144 | 242.2 | 5.24 |
| `empty` | 39/72 | 54.2% | 2.278 | $0.0058 | 63.0 | 0 |
| `plan_low_empty` | 38/72 | 52.8% | 2.361 | $0.0144 | 255.7 | 5.58 |

| 比较 | n | A→B | Δ | d10/d01 | p(双侧) | 关聚类 95% |
|---|---:|---|---:|---:|---:|---|
| `plain → round_plan` | 72 | 43→52 | +12.5pp | 2/11 | **0.022** | [+4.2, +22.2]pp |
| `plain → plan_low` | 72 | 43→54 | +15.3pp | 4/15 | **0.019** | [+2.8, +30.6]pp |
| `round_plan → plan_low` | 72 | 52→54 | +2.8pp | 5/7 | 0.774 | [−4.2, +11.1]pp |
| `plain → empty` | 72 | 43→39 | −5.6pp | 12/8 | 0.503 | [−18.1, +8.3]pp |
| `empty → plan_low_empty` | 72 | 39→38 | −1.4pp | 11/10 | 1.000 | [−15.3, +12.5]pp |
| `plan_low → plan_low_empty` | 72 | 54→38 | −22.2pp（有技能更高） | 22/6 | **0.0037** | [−37.5, −9.7]pp |

**B. 2 种子块（seeds 241–242，n=24/臂，含 `low`）：**

| 臂 | 3★ | 3★率 | $/局 | 秒/局 | llm 错误 |
|---|---:|---:|---:|---:|---:|
| `plain` | 16/24 | 66.7% | $0.0052 | 60.0 | 0 |
| `round_plan` | 17/24 | 70.8% | $0.0063 | 67.5 | 0 |
| `plan_low` | 19/24 | 79.2% | $0.0143 | 241.8 | 0 |
| `low` | 23/24 | **95.8%** | $0.0490 | 1198.0 | 49 |
| `low_empty` | 22/24 | 91.7% | $0.0533 | 1350.2 | 63 |
| `plan_low_empty` | 15/24 | 62.5% | $0.0145 | 255.4 | 0 |
| `empty` | 14/24 | 58.3% | $0.0059 | 61.9 | 0 |

关键配对：`plain→low` +29.2pp（d10=0/d01=7，双侧 p=0.0156，CI [+12.5,+50.0]pp）；
`plan_low→low` +16.7pp（d10=0/d01=4，p=0.125）；
`empty→low_empty` +33.3pp（p=0.0078，CI [+12.5,+54.2]pp）；
`low_empty→low` +4.2pp（p=1.0）；`plain→plan_low` +12.5pp（p=0.375）。

**分析与结论。**

- **思考仍带来主要增益**：`plan_low` 相对 plain +15.3pp（n=72，p=0.019），`low` 相对 plain
  +29.2pp（n=24，p=0.016）；方向与 Qoder 一致，但 `plan_low` 的 +27.8pp 在 `hy4-flash`
  上缩小到约一半（注意 n=72 与 Qoder 144 的差异）。
- **`round_plan` 出现正信号**：在 6 种子块 `round_plan` 相对 plain +12.5pp（p=0.022）；
  全 12 种子块 `round_plan` 相对 `curated` +7.6pp（p=0.061，CI [+1.4,+13.2]）；6 种子子集
  与 `plan_low` 只差 +2.8pp（p=0.774）。因此在 `hy4-flash` 上，写本轮 note 本身似乎就能
  带来一部分收益，“没有额外推理的计划文本几乎无效、只有思考产生的信息才有效”这条结论
  未获支持；但全块 p=0.061 且另 6 种子仅 +2.8pp，只能算提示性证据，不能单凭此否定思考假设。
- **成本/时间曲线不同**：`plan_low` 相对 plain 是 2.8× 成本、3.9× 墙钟（Qoder 报告约 3.7×
  credits、+39% 时间）；`low` 相对 plain 是 9.4× 成本、约 20× 墙钟（且 `low` 调用长约
  1.2–1.35k s/局）。`plan_low` 仍比 `low` 便宜约 3.4×、快约 5×，但 `hy4-flash` 上时间代价
  明显更大。
- **局限/注意**：`low` / `low_empty` 分别有 49/531（9.2%）与 63/563（11.2%）LLM 调用错误
  （120 s 超时配置下），且出错行 3★ 率更高（17/17 与 6/7），二者均为高天花板，
  `low` 的绝对数字只能作方向参考；`plan_low`/`plan_low_empty` 0 错误。

## 4. 技能 × 思考交互（对应 §8）

| 思考档 | 有技能 | 无技能 | Δ（有−无） | 配对 p(双侧) | 关聚类 95% | 说明 |
|---|---:|---:|---:|---:|---|---|
| 不思考（`plain` vs `empty`，144 对） | 61.8% | 56.9% | **+4.9pp** | 0.337 | [−4.2, +12.5] | §2 同块 |
| 不思考（6 种子 72 对） | 59.7% | 54.2% | +5.6pp | 0.503 | [−8.3, +18.1] | `plan_low` 同键块 |
| 每轮一次 `low`（`plan_low`，72 对） | 75.0% | 52.8% | **+22.2pp** | **0.0037** | [+9.7, +37.5] | 与 Qoder +4.9pp 相反 |
| 全程 `low`（24 对） | 95.8% | 91.7% | +4.2pp | 1.000 | [+0.0, +12.5] | 双方近满分 |

**结论。** `hy4-flash` 上不思考时技能增益较弱且不显著（+4.9pp）；在 `plan_low` 档，
技能库仍有 **+22.2pp** 的显著优势，且 `plan_low` 无技能臂相对 `empty` 无增益（−1.4pp），
呈现“有技能时每轮计划才放大收益”的互补关系，而非 Qoder 报告的“技能与思考是替代关系、
每轮思考后技能只剩 +4.9pp ns”。只有全程 `low` 时双方都到天花板（95.8% vs 91.7%），
“全程思考无 headroom”方向一致（n=24，且 `low` 臂有调用错误，需更大样本确认）。

## 5. 与 Qoder 报告结论对照

| 报告结论（文件 §） | Qoder 结果 | `hy4-flash` 结果 | 是否复现 |
|---|---|---|---|
| 规则题 25/25，规则块非瓶颈（§5.1） | 含/不含规则、none/low 均 25/25 | 含规则 none/low 25/25；不含规则 20/25 | 部分：有规则足够，但去规则会掉分 |
| 手写 static 不优于空库（§1.3/§2） | static≈/略低于 empty；dynamic/学习库>static | static 48.6% < empty 56.9%；curated 61.8% > static（p=0.011） | 方向复现 |
| Qoder `none` 技能库整体无明显优势（§4.3） | dynamic 63.0% vs empty 61.5%（+1.6pp，ns）；placebo≈empty | top5 68.8% vs empty 56.9%（+11.8pp，p=0.019）；curated +4.9ns | 不完全：top5 显著为正，但 curated/其他选法弱 |
| 技能文本约 +8–15pp、内容特异、分布弥散（§5/§6） | 4 个选法臂 +10.4…+15.3pp；ss_only vs placebo +8.3pp | 4 个选法臂均值 +5.4pp（CI [−1.2,+11.5]）；curated vs placebo +1.4pp（ns） | 文本增益减弱；内容特异性未复现 |
| 选哪几条技能无差异；随机 3 条够用；all40 无额外收益（§6） | 选法互差 −4.2…+0.7pp；all40 −3.5pp | curated vs random/all40 互差 −3.5…+3.5pp（均 ns）；随机两次差 −5.6pp；all40 无增益且贵/慢 | 复现 |
| 思考是主要增益；round_plan 无效（§7） | round_plan +2.8pp ns；plan_low +27.8pp；low +41.7pp | plan_low +15.3pp（p=0.019）；low +29.2pp（p=0.016）；round_plan 全块 +7.6pp（p=0.061）、6 种子 +12.5pp（p=0.022） | 思考正向复现；round_plan 也出现正信号且与 plan_low 仅差 +2.8pp ns，未支持“无推理计划无价值” |
| plan_low 以 1/10 额外成本拿 2/3 收益（§7） | 3.35 vs 32.18 credits/局，617 vs 1271 s | plan_low $0.0144/242 s vs low $0.049/1198 s（约 1/3.4 成本、1/5 时间） | 方向复现，时间/成本曲线更陡 |
| 技能与思考替代：none +14.6 → plan_low +4.9 → low 0（§8） | 是（仅 low 0 显著） | none +4.9ns → plan_low +22.2pp（p=0.0037）→ low +4.2ns | 未复现：`plan_low` 下技能仍强，呈互补；仅 low 天花板一致 |
| 库效应按 provider 分别验证、不能跨 provider 配对（§4.1/§9） | 已提出 | `hy4-flash` 与 Qoder 绝对率、效应量、成本/时间均不同 | 支持该原则 |

**关于温度/可复现（§4.1 对照）。** `hy4-flash` 端点接受 `temperature=0`，meta 记
`temperature_control=true`；为核实“可配对”的假设，另在 seeds 241–244 × 12 关重跑
`empty` 臂（48 局，`repro_empty_241_244.jsonl`）并与首轮同键比较。结果见本节补充（若已完成）：
**关于温度/可复现（§4.1 对照）。** `hy4-flash` 端点接受 `temperature=0`，meta 记
`temperature_control=true`；为核实“可配对”的假设，另在 seeds 241–244 × 12 关重跑
`empty` 臂（48 局，`repro_empty_241_244.jsonl`，0 error/truncated，$0.3748，1,065 次调用）
并与首轮同键比较：原首轮 27/48（56.3%）vs 重跑 21/48（43.8%）；3★ 一致 34/48，
**翻转 14/48 = 29.2%**（10 局 1→0、4 局 0→1），stars 相同 31/48。
即便请求了 `temperature=0`，同 seed 重跑的 3★ 翻转率仍与 Qoder 的约 25% 同量级：
该端点不能按单局/单 seed 字节级复现（与 `EVAL_PROTOCOL.md §5` 的旧端点结论一致），
本报告所有效应量都应带上这类翻转噪声；单次配对结果不是逐局可复现。

## 6. 证据与复现命令

```bash
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
# 阶段一：probes + 主块（12 关 × seeds 241–252）
ARMS="probe_with_none,probe_without_none,probe_with_low,scripted,empty,curated,top5,static,curated_placebo,random3_a,random3_b,all40,round_plan" \
  bash scripts/run_hy4_replication.sh
# 阶段二：plan/low 与交互（plan_low 6 seeds，low 2 seeds）
SEEDS=241,242,243,244,245,246 ARMS="plan_low,plan_low_empty,low,low_empty" \
  bash scripts/run_hy4_replication.sh
# 汇总（示例）
"$PY" -m scripts.summarize_hy4 \
  --arm scripted=data/runs/hy4/scripted.jsonl --arm empty=data/runs/hy4/empty.jsonl \
  --arm curated=data/runs/hy4/curated.jsonl --arm top5=data/runs/hy4/top5.jsonl \
  --arm static=data/runs/hy4/static.jsonl --arm placebo=data/runs/hy4/curated_placebo.jsonl \
  --arm random3_a=data/runs/hy4/random3_a.jsonl --arm random3_b=data/runs/hy4/random3_b.jsonl \
  --arm all40=data/runs/hy4/all40.jsonl --arm round_plan=data/runs/hy4/round_plan.jsonl \
  --ref curated --md reports/hy4/main_block.md --json reports/hy4/main_block.json
```

- 原始 JSONL / meta：`data/runs/hy4/*.jsonl(.meta.json)`；日志 `data/logs/hy4_*.log`。
- 聚合表： [`hy4/main_block.md`](./hy4/main_block.md)、[`hy4/thinking_plan.md`](./hy4/thinking_plan.md)、
  [`hy4/thinking_low.md`](./hy4/thinking_low.md)、[`hy4/overview.json`](./hy4/overview.json)、
  [`hy4/probe_rules_*.json`](./hy4/)。
- 本轮未重跑：§2 的 v7 门禁、§3 的 4 轮自进化 campaign、§4.2 的 Qoder 11 个自进化包与
  §4.3 的 `low` 推理小样本（需要抽取/agent/门禁流程；Qoder 历史数字保持原样）。本报告只对
  上面列出的具名结论作 provider 替换复现；不跨 provider 合并统计。

## 7. 局限

- 仅 12 个带 `stage_specific` 的关、单个 `dyn_v4` v6 库；未覆盖 4 个无 stage_specific 关。
- 主块 n=144/臂、`plan_low` n=72/臂、`low` n=24/臂；小样本 CI 较宽（例如 `curated→placebo`
  CI [−8.3,+10.4]pp 不能排除 Qoder 量级的 +8pp）。多臂多次比较未做 Holm 校正；
  边缘结果（`curated→top5` p=0.099、`round_plan` 全块 p=0.061）只作方向参考。
- `low`/`low_empty` 有 9–11% LLM 调用错误（120 s 超时配置下），且低推理调用耗时约 20 分钟/局；
  “全程 low 95.8% vs 91.7%”及成本/时间数字需在更高 setTimeout / 更稳网络下复测。
- `hy4-flash` 的 `temperature=0` 并非字节级可复现：同键重跑 48 局 3★ 翻转 14/48=29.2%
  （§5 补充）；阶段一/二跨越约 7 小时，未做跨日漂移配对，顺序执行可能引入时间漂移。
- `hy4-flash` 与 Qoder/DeepSeek 的绝对 3★ 率不同（`empty` 56.9% vs Qoder 43.1%），
  所有跨 provider 比较只比较方向与效应量级，不作配对显著性推断。
