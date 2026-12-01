# Qoder 自进化候选扩样确认（chefmao，100 seeds）

- 日期：2026-12-03
- 关：`chefmao`；候选：`cand_v12_r2`（v12，R2 抽取）；基线：`base_v6`（v6）
- seeds：41–140（100 个，两臂各 100 局），8 workers，固定 loadout
- 模型：Qoder `DeepSeek-Flash`，`provider=qoder_sdk`，对局 `effort=none`，
  `temperature_control=false`
- prompt：`prompt_version=2026-11-25`，`system_hash=c54f2c04b8d4`
- 预注册：`data/qoder/evolution/large_sample_plan.json`（H1；单侧 α=0.025，
  3 测试 Holm 阈值 0.00833）
- 产物：`data/qoder/evolution/gate_r2/r2_chefmao_100/`（`package.json` / `package.md`，
  rows 在 `data/gate/r2_chefmao_100/`；均 gitignored）

## 结论

**不采纳。** 100 seeds 下 base 13/100（13.0%）vs candidate 14/100（14.0%），
Δ=+0.010，d10=11、d01=12，单侧 p=0.5000。R2 早先的 +20pp（20 seeds）→
+12.5pp（40 seeds，p=0.113）没有扩样复现；同一 40 seeds 重跑后 candidate 从
12/40 回到 7/40。

## 复现命令

```sh
cd ~/projects/gitcg-skills
source scripts/qoder_env.sh
SEEDS=$(seq -s, 41 140)
"$PY" -m scripts.package_gate \
  --base-lib data/qoder/evolution/base_v6 \
  --candidate-lib data/qoder/evolution/cand_v12_r2 \
  --stage chefmao --seeds "$SEEDS" \
  --loadout data/qoder/evolution/loadouts --workers 8 --no-trace \
  --out data/qoder/evolution/gate_r2 --tag r2_chefmao_100
```

## 结果

| 子集 | n | base 3★ | candidate 3★ | Δ | d10 | d01 |
|---|---:|---:|---:|---:|---:|---:|
| 41–80（旧 40-seed 口径） | 40 | 7（17.5%） | 7（17.5%） | 0.000 | 6 | 6 |
| 81–140（新增） | 60 | 6（10.0%） | 7（11.7%） | +0.017 | 5 | 6 |
| **41–140** | **100** | **13（13.0%）** | **14（14.0%）** | **+0.010** | **11** | **12** |

- 单侧 p=0.5000，双侧 p=1.0000；95% CI（配对近似）≈ [−0.084, +0.104]。
- 分目标也没有一致方向：`win` 78→73、`win_within_rounds` 76→72、
  `defeated_less_than` 13→14；平均回合 4.43→4.49。
- 两臂各 100 局，行内 `error` 仅 1 行有 `llm_errors=1`（seed 124），无整局失败。

## 同种子重跑：配对假设失效

把 100-seed 结果限制到旧的 41–80（同一 base/candidate 库、同一 loadout、同一
prompt），candidate 是 **7/40**，而旧 40-seed 包是 **12/40**。逐 seed 对比：

| 臂 | 旧 40 seeds | 新 100-seed 的 41–80 | 3★ 翻转 |
|---|---:|---:|---:|
| base v6 | 7/40 | 7/40 | 10/40 |
| candidate v12 | 12/40 | 7/40 | 11/40 |

翻转的 seed 没有配置漂移：`prompt_version`、`system_hash`、`skill_loadout_hash`、
`library_version`、`deck` 都相同；变的是 `llm_calls`、`credits`、`rounds`。
说明同一 seed 并不锁定对局轨迹——Qoder 没有 `temperature`，LLM 每局会做不同决策，
洗牌相同也不等于同一盘棋。

因此：

- 旧的 +12.5pp / `p=0.113` 是一次噪声抽样，不是「接近显著」的效应；
- seed 配对的精确 McNemar 只能对齐洗牌，不能对齐 LLM 的决策随机性；
  本实验实际上更接近两臂各 100 局的独立抽样。

## 统计解释

按 13% 的基线 3★ 率，100 seeds/臂对常见效应的近似功效（单侧 α=0.025）：

| 真实提升 | 近似功效 | 约需 seeds/臂 |
|---|---:|---:|
| +5pp | 0.16 | ~850 |
| +10pp | 0.45 | ~250 |
| +15pp | 0.75 | ~150 |

也就是说，100 seeds 只能可靠检出 ≥15pp 的提升；观测到的 +1pp 既不是「显著提升」，
也不能排除 ±9pp 以内的中小效应。结合同种子重跑 25% 左右的翻转率，**当前证据不支持
这个候选，且旧的小样本正信号应撤回**。

## 处置

- chefmao 候选不进入真实库；`data/skills/dyn_v4` 的 `library.json`、`admission.json`、
  `history/*` 哈希逐一未变（10/10 OK），`current=6`。
- 预注册的 timmie/blanche 两组按用户要求暂停，尚未执行；Holm 的 3 个测试只消耗 1 个。
- 以后 Qoder 包级检验先处理随机性：每臂每 seed 重跑 k 次取平均，或改用非配对
  两样本检验并显著增大 n；不要再用单次 seed 配对当确定性 A/B。

## 后续

legacy 候选证伪后，两阶段 agent 的上下文修复与对比式候选（chefmao seeds 16–20，
40 seeds 3/40 vs 5/40，p=0.3438，未采纳）见
[`qoder_agent_contrastive_20261203.md`](./qoder_agent_contrastive_20261203.md)。
