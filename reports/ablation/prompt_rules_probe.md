# Prompt 规则理解探针（2026-12-10）

- 问题：负结果是否来自 prompt 不足以让 LLM 理解游戏规则？
- 方法：`scripts/probe_rules.py`，25 道四选一规则题，全部从
  `skillloop/prompt_v2.GAME_RULES_V2`（4031 字符，游戏内 system 的同一份文本）
  可唯一确定；选项顺序用固定随机种子打乱，避免“总选 B”。
- 三个臂：
  1. `with / none`：system = `GAME_RULES_V2`，对局 effort=`none`；
  2. `without / none`：system 不含规则文本，同一套题；
  3. `with / low`：system 含规则，effort=`low`。
- 一次调用输出 25 个字母；每个臂 1 次（Qoder 无 temperature，但题目是确定性的）。

## 结果

| 臂 | 正确 | 准确率 | credits | 秒 |
|---|---:|---:|---:|---:|
| `with / none` | 25/25 | **100%** | 0.223 | 3.3 |
| `without / none` | 25/25 | **100%** | 0.093 | 3.0 |
| `with / low` | 25/25 | **100%** | 0.250 | 3.3 |

答案序列三臂完全相同（D C D C D D C C A C D D C D A B D C D A A A D C B）。

## 解释

- **规则文本足够，且不是瓶颈**：模型在有规则文本时 25/25；把规则文本整个拿掉
  仍然 25/25，说明它对七圣召唤的基础规则有很强的先验。规则块不是负结果的原因。
- 这不等于“模型会做多步规划”：题库测的是规则事实（费用、反应、区域上限、
  击倒/穿透/重击/下落攻击），不是局面评估。但结合对局侧的证据——192 局
  `llm_empty` 0 error / 0 truncated、`dynamic` 308 次 stage_specific 引用、
  `effort=low` 8/8——prompt 的可读性足以排除“模型看不懂规则”这一解释。
- 反过来说，`GAME_RULES_V2` 在 Qoder 上可能是**冗余**的（去掉不影响规则题）；
  这解释了为什么“再加技能文本”很难带来边际收益：模型已经知道规则，缺的是
  局面/节奏判断，而不是规则事实。

## 复现

```sh
cd ~/projects/gitcg-skills
source scripts/qoder_env.sh
export PY=/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python
"$PY" -m scripts.probe_rules --rules with    --reasoning none
"$PY" -m scripts.probe_rules --rules without --reasoning none
"$PY" -m scripts.probe_rules --rules with    --reasoning low
```
