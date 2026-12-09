# failures — 负结果索引

> 每条失败必须回答：**为什么失败**、**什么条件下才重开**。
> 成功方法见 [`../PLAYBOOK.md`](../PLAYBOOK.md)；一次性证据（JSON/表格）放 `reports/`。

| # | 主题 | 结论 | 状态 | 重开条件 |
|---|---|---|---|---|
| 001 | [对局内思考模式成本 10×](./thinking-in-game-cost-blowup.md) | 无质量证据、成本约 10×，t5 中止且部分结果作废 | negative | 成对 A/B 质量 Δ 的 CI 下界 > 0，并通过成本门禁 |
| 002 | [判定看不到出牌：3 关恒为 0](./record-decisions-judge-blind.md) | `record_decisions=False` 让装备/事件目标恒 false；修复后 scripted 0.3812→0.4250、contestant 0.4062→0.4813 | invalid（2026-11-02 已修复，待重跑） | 用修复后的 runner 重跑全链，且 `timaeus`/`uncletian` 至少一组出现非零目标 |
| 003 | [抽取覆盖全局 strategy](./extract-overwrote-global-strategy.md) | 单关候选以 `layer=strategy` 覆盖 `strat_burst_timing`/`strat_equipment_timing`，无 stage pin 污染所有关卡；已改为降级 `stage_specific` 且拒绝全局改写 | invalid（2026-11-25 已修复，v3 废弃） | 需要跨关配对证据才允许进全局层 |
| 004 | [手写策略注入越多越差](./strategy-pins-hurt.md) | loadout 修好后每关注入 5 条策略，`static` 58.75%→47.50%（配对 −9，p=0.035）；同批 `llm_empty` 不变，指向策略本身 | open（2026-11-25 实测，待逐条消融） | 逐条消融后至少一条策略的配对 CI 下界 > 0 |
| 005 | [dynamic 第二轮改写把收益改没](./dynamic-round2-regression.md) | v6 样本外 72.5%（对 static 22/4，p=0.0005）；第二轮 12 条改写 + 2 条新增后 v7 掉回 63.75%（对 v6 5/12）；2026-11-29 门禁判拒绝并回滚到 v6 | open（2026-11-29 门禁拒绝，待逐技能门禁） | 逐条门禁下改写与「保留旧文本」配对 CI 下界 > 0 |
| 006 | [端点过期让 A/B 静默退化成脚本对局](./gate-zero-cost-run.md) | key 过期（401 `api_key_expired`）时每次决策回落 expert：两臂注入文本不同但 32 局结果逐局相同、`cost=$0`；门禁现判为 `invalid` 而非拒绝 | invalid（2026-11-29 已修复，待换 key 重跑） | 换有效 key 后两臂 token>0、`llm_errors=0`，`--workers 2` 重跑通过 |
| 007 | [20 seeds 的定向候选会严重高估效应](./small-sample-targeted-candidate.md) | 同一 v12 候选在 20 seeds 上两次 +0.30（p=0.035/0.016），100 seeds 上只有 +0.06（p=0.14）；四段 20-seed Δ 为 0/+1/−3/+6 | invalid（2026-12-01 实测，已改 100-seed 包级检验） | 包级结论 ≥100 seeds 且预注册、Holm 校正 |
| 008 | [Qoder 小规模自进化包：一轮有害、一轮信号证伪](./008-qoder-small-evolution-package.md) | R1 chefmao −0.30（p=0.996，有害）；R2 chefmao 40 seeds +0.125（p=0.113），100 seeds 13 vs 14（Δ+1pp，p=0.5），同 40 seeds 重跑 candidate 12/40→7/40；真实库未动、`current=6` | closed（2026-12-03） | 训练 ≥20 seeds/关、评测 ≥100 seeds/包 + 预注册/Holm；Qoder 无 temperature，需每臂重跑或非配对 |
| 009 | [自进化作为一般结论不是正面结果](./009-self-evolution-not-positive.md) | 库消融（三臂 + placebo，Qoder none，16 关 × 192 局/臂）：empty 118/192 vs dynamic v6 121/192，Δ+1.6pp（p=0.39/0.78），有 stage_specific 的 12 关 +0.7pp（p=1.0）；DeepSeek 的 +10.6pp/+15pp 不跨 provider 复现；11 个 Qoder 包 0 采纳 | negative（2026-12-09） | 按 provider 分别建库；逐技能增量门禁（每臂 ≥100–250 seeds，预注册 + Holm）；只对仍有 headroom 的关进化 |

## 沿用的上游教训（只作设计约束，不作为本项目结论）

来自环境层上游 `genshin-GITCG` 的 `docs/failures/`（详见 `docs/PROVENANCE.md`）：

| 主题 | 对我们的约束 |
|---|---|
| matchup 重加权 / 胜局筛选无效（−0.14） | 技能筛选不能只看整局胜负，必须同种子配对 |
| LLM 自评/搜索 teacher 无增益 | 技能去留不交给 LLM 判断，交给配对证据 |
| compact fp16 破坏 definition id | 轨迹日志必须存 exact id + 名字 |
| 20-deck 单模型退化 | 不作为技能库的组织方式（本项目按关卡/目标分层，不是按 deck 混训） |

## 模板

```markdown
## NNN — <主题>
- status: negative | invalid | limited
- 证据: reports/<file>.json（口径：stage/seeds/n/group/library_version/model/date）
- 为什么失败: ...
- 重开条件: ...
```
