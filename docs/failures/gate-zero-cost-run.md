# 006 — 端点过期让整轮 A/B 静默退化成脚本对局（cost = $0）

- status: invalid（2026-11-29 实测并修复；同日换 key 后 2-worker 重跑通过，见 §修复后的验证）
- 证据：`data/gate/dyn_v4_v6_vs_v7_2w/rows/{a,b}.jsonl`（每臂 32 局；
  `llm_calls` ≈ 28/局，但 `prompt_tokens=0`、`completion_tokens=0`、`cost_usd=0`、`llm_errors≈28/局`）；
  `python -m scripts.probe_llm` 复现 `HTTP 401 api_key_expired`。

## 现象

用 `scripts/skill_gate.py --workers 2 --seeds 11,12` 跑 v6→v7 的端到端门禁时：

- 两臂 loadout 规划 `fallbacks=16`（真实 client 每次调用都失败，回落 BM25）；
- 两臂的注入技能在 6 个关卡上**不同**，但 32 个 `(stage, seed)` 的三星/星数/回合数**逐局完全相同**；
- 门禁（修复前）报 `REJECT mean Δ=+0.0000 CI [+0.0000, +0.0000]`，看起来像一个正常结论。

原因不是技能库，而是 `.env` 里的 key 已过期：`skillloop.run` 的 LLM 策略在每次调用失败后
静默回落到 expert 脚本，所以两臂实际上都是 `scripted`，技能文本不参与决策。

## 为什么危险

- `error=0`、`truncated=0` 的「有效局」标准**不检查模型是否真的被调用**；
- 一轮 $0 的对局可以产出结构完整的门禁结论（16 关、32 对、CI 可算），
  如果直接写进 ledger，就会把「未验证」当成「已拒绝/已采纳」；
- 与 `005` 同源：门禁必须拒绝**无效证据**，而不是只拒绝负结果。

## 修复

`skillloop/admission.py::evaluate(require_model_usage=True)`（CLI 默认对
`dynamic/static` 开启）：

- 两臂 `prompt_tokens + completion_tokens <= 0` → `invalid`；
- 两臂 `llm_errors > 0` → `invalid`（掉回 expert 的局不是被门禁的策略打出来的）；
- `invalid` 时 CLI 退出码 **2**，**不写 ledger、不回滚**，报告仍写出并标注「无效运行」；
- `--allow-zero-cost` 只用于明确知道是脚本化的诊断。

## 修复后的验证（2026-11-29，换 key 后）

`scripts/skill_gate.py --seeds 11,12 --workers 2 --no-record`，两臂 loadout `fallbacks=0`：

| 臂 | tokens | llm_calls | llm_errors | cost | 三星 |
|---|---|---|---|---|---|
| v6 | 3,622,150 | 552 | 0 | $0.166 | 24/32 |
| v7 | 3,660,398 | 559 | 0 | $0.106 | 22/32 |

门禁 `REJECT`：Δ=−0.0625，95% CI [−0.1535, +0.0285]，32/32 对、16 关——与 n=80 的
Δ=−0.0875 同向。报告
[`../../reports/gate/dyn_v4_v6_vs_v7_seed11_12/gate.md`](../../reports/gate/dyn_v4_v6_vs_v7_seed11_12/gate.md)。
守卫本身在该轮未触发（token>0、errors=0），即上一轮的 `invalid` 只是端点问题，不是门禁误报。

## 重开条件

1. ~~换一把有效 key~~ 已完成（2026-11-29，probe 3/3）；
2. ~~重跑 `scripts/skill_gate.py --seeds 11,12 --workers 2`~~ 已完成：两臂 token > 0、
   `llm_errors=0`（见 §修复后的验证）；
3. v6→v7 的正式结论仍以归档 n=80（9.4M tokens、0 client error）为准，见
   [`../../reports/gate/dyn_v4_v6_vs_v7_archived/gate.md`](../../reports/gate/dyn_v4_v6_vs_v7_archived/gate.md)。
