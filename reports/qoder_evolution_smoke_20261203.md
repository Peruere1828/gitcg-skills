# Qoder 小规模自进化与基线对照（2026-12-03）

> 口径：Qoder CN `DeepSeek-Flash`；对局 `effort=none`、抽取 `effort=high`、8 workers；
> `provider=qoder_sdk`，`cost_usd=0`，用量记 `credits`。实验库是
> `data/skills/dyn_v4` 的**副本**（`data/qoder/evolution/lib*`），真实库全程未动。

## 1. 基线：llm_empty vs static

4 关（blanche / chefmao / shitou / timmie）× seeds 11–15，8 workers，`--stage-rules --stage-decks`。

| 组 | blanche | chefmao | shitou | timmie | 合计 | calls | errors | 墙钟 | credits |
|---|---|---|---|---|---|---|---|---|---|
| llm_empty | 1/5 | 0/5 | 3/5 | 1/5 | **5/20** | 440 | 0 | 115.0 s | 52.741 |
| static | 2/5 | 2/5 | 2/5 | 1/5 | **7/20** | 423 | 0 | 107.9 s | 39.658 |

同 seeds 配对：static 净 +2/20（Δ=+0.10；d10=3、d01=5；精确单侧 p=0.363，
近似 95% CI ≈ [−0.17, +0.37]）——**不显著**。分关：blanche +1、chefmao +2、
shitou −1、timmie 0。两组的 prompt/token 字段都是 0，只有 credits；`llm_errors=0`。

## 2. 两轮小规模自进化

每轮：副本库 v6 → dynamic 训练 2 关 × 5 seeds → Qoder 抽取（high）→ 逐包精确 McNemar。
训练与评测 seeds 分离（R1 训练 11–15、评测 21–40；R2 训练 16–20、评测 41–60/80）。

### 2.1 训练

| 轮 | 关 | 3★ | calls | errors | 墙钟 | credits |
|---|---|---|---|---|---|---|
| R1 | blanche | 1/5 | — | — | — | — |
| R1 | chefmao | 2/5 | — | — | — | — |
| R1 合计 | 2 关 | 3/10 | 233 | 0 | 83.2 s | 25.795 |
| R2 | blanche | 2/5 | — | — | — | — |
| R2 | chefmao | 1/5 | — | — | — | — |
| R2 合计 | 2 关 | 3/10 | 213 | 0 | 91.2 s | 22.973 |

### 2.2 抽取

两轮都是 2 次调用（每关一次）、0 errors、4 条候选、写副本 `history/v12.json`：

| 轮 | 候选 | credits | 日志要点 |
|---|---|---|---|
| R1 | blanche×2 + chefmao×2 | 6.3899 | `chefmao` 重复 id，自动改名 `_2`；4 条均 `replaces` 同关 stage_specific |
| R2 | blanche×2 + chefmao×2 | 6.2800 | 同样 1 次重复 id；R2 chefmao 两条 322/369 字符 |

未出现截断、未知 `replaces`、跨关 `conditions.stages` 或全局 strategy 改写；
候选库仍是 40 条（10 strategy + 30 stage_specific）。

### 2.3 逐包门禁（精确 McNemar，单侧 α=0.025）

| 轮 | 关 | 评测 seeds | n | base | candidate | Δ | d10/d01 | p | 结论 |
|---|---|---|---|---|---|---|---|---|---|
| R1 | blanche | 21–40 | 20 | 6/20 | 7/20 | +0.05 | 1/2 | 0.500 | 拒绝 |
| R1 | chefmao | 21–40 | 20 | 7/20 | 1/20 | **−0.30** | 7/1 | 0.996 | 拒绝（方向为负） |
| R2 | blanche | 41–60 | 20 | 5/20 | 6/20 | +0.05 | 3/4 | 0.500 | 拒绝 |
| R2 | chefmao | 41–60 | 20 | 1/20 | 5/20 | **+0.20** | 1/5 | 0.109 | 拒绝 |
| R2 | chefmao | 41–80 | 40 | 7/40 | 12/40 | **+0.125** | 3/8 | 0.113 | 拒绝 |

R2 chefmao 的 +20pp 在 40 seeds 上缩到 +12.5pp；近似 95% CI ≈ [−0.03, +0.28]，
仍跨 0。**没有包被采纳**；这与 `failures/007` 的「20 seeds 高估」同型。

## 3. 进化 prompt 检查

| 检查项 | 结果 |
|---|---|
| JSON 契约 | 两轮均 2/2 次成功解析，0 errors；无截断重试 |
| 候选数量 | 每关 2 条，符合「最多 2 条」 |
| `replaces` | 全部命中同关、同 layer 的现有 id；未改写全局 strategy |
| `conditions.stages` | blanche/chefmao 各自正确，无跨关泄漏 |
| 库结构 | 40 条不变；10 strategy + 30 stage_specific |
| **重复 skill_id** | 每轮 1 次：同关两条候选落到同一个基础 id，代码改名 `_2`；prompt 只要求 `skill_name` 唯一，未要求 `skill_id` 唯一 |
| **长度** | R1 217–269 字符；R2 有 322/369 字符，超过注入侧 300 字符的常用截断；prompt 的「1–3 句」没有被硬约束 |

建议（未在本轮实施，避免改变已跑候选的 prompt）：在抽取 system 里加
「同关两条候选的 `skill_id` 必须不同；新 id 不得复用 existing_ids（除非 `replaces`）；
description ≤300 字符」。然后用同一 rows 做候选文本 A/B。

## 4. 污染检查

实验前对真实库做了哈希快照；两轮后逐项校验：

```
sha256sum -c dyn_before.sha  → 10/10 OK
data/skills/dyn_v4/library.json      OK
data/skills/dyn_v4/admission.json    OK (current=6, transitions=5)
data/skills/dyn_v4/history/v3..v11   OK
git status --short data/skills reports/loadouts → 空
```

实验写入只在：

- `data/qoder/evolution/`（副本库、训练行、loadout 副本、package gate 报告）
- `data/gate/r1_blanche`、`data/gate/r1_chefmao` 等（`package_gate` 的临时 rows/logs）

两者都在 `data/*`（gitignored）。Qoder 抽取只拿到副本库路径；
`extract_skills --out` 没有指向真实 `data/skills/dyn_v4`。结论：**没有污染真实库、
ledger 或 loadout**。

## 5. 结论

1. Qoder 可以作为 `llm_empty`/`static`/`dynamic` 的 provider；8 workers 下
   20 局约 2 分钟，0 client errors。
2. 小规模自进化能跑通「训练→抽取→逐包门禁」，但两轮 0 采纳：
   R1 chefmao 有害，R2 chefmao +12.5pp 不显著（p=0.113，40 seeds）。
3. 抽取 prompt 可用，但有两条可修：重复 `skill_id`、候选过长；
   修完要用同一 rows 做 A/B，不能直接假设更好。
4. 真实库与 ledger 未被污染；所有实验产物在 gitignored 的 `data/` 下。

## 6. 复现

```bash
source scripts/qoder_env.sh

# baselines
python -m skillloop.run --group llm_empty --stages blanche,chefmao,shitou,timmie \
  --seeds 11,12,13,14,15 --workers 8 --stage-decks configs/stage_decks.json \
  --stage-rules --model DeepSeek-Flash --out data/runs/qoder_llm_empty_4x5.jsonl
python -m skillloop.run --group static --library data/skills/static_v1 \
  --loadout reports/loadouts/v2 --stages blanche,chefmao,shitou,timmie \
  --seeds 11,12,13,14,15 --workers 8 --stage-decks configs/stage_decks.json \
  --stage-rules --model DeepSeek-Flash --out data/runs/qoder_static_4x5.jsonl

# one dynamic round (copy library; never the real one)
cp -a data/skills/dyn_v4 data/qoder/evolution/lib_r3
python -m skillloop.run --group dynamic --stages blanche,chefmao \
  --seeds 21,22,23,24,25 --workers 8 --stage-decks configs/stage_decks.json \
  --stage-rules --library data/qoder/evolution/lib_r3 \
  --loadout reports/loadouts/v4 --trace --model DeepSeek-Flash \
  --out data/qoder/evolution/r3_train.jsonl
python -m scripts.extract_skills --rows data/qoder/evolution/r3_train.jsonl \
  --base data/qoder/evolution/lib_r3 --out data/qoder/evolution/lib_r3 \
  --only-stages blanche,chefmao --effort high --max-tokens 32768
# package gate: base v6 vs the new history/vN.json, fixed loadout copy, 100 seeds/package
```

逐包报告：`data/qoder/evolution/gate_r1/*/package.md`、`gate_r2/*/package.md`。
