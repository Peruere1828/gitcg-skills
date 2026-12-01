# prompt 样本索引

| 文件 | 内容 | 生成方式 |
|---|---|---|
| [`decision_prompt.md`](./decision_prompt.md) | 旧端点（`deepseek-v4.1-flash`）对局决策 prompt，23 次调用 | `python -m scripts.prompt_samples decision` |
| [`reflection_prompt.md`](./reflection_prompt.md) | 旧端点技能抽取 prompt，1 次调用 | `python -m scripts.prompt_samples reflection` |
| [`decision_prompt_qoder.md`](./decision_prompt_qoder.md) | **Qoder** 对局决策 prompt，34 次调用 | 真实 `GITCG_LLM_TRACE` → `prompt_samples decision` |
| [`reflection_prompt_qoder.md`](./reflection_prompt_qoder.md) | **Qoder** 技能抽取 prompt，1 次调用（high） | 真实 `GITCG_LLM_TRACE` → `prompt_samples reflection` |
| [`self_evolution_agent.md`](./self_evolution_agent.md) | 自进化 v2：结构化抽取（A）+ 两阶段 Qoder 分析 agent（B）的 system/user、索引、工具面、schema | B 的 system/user 来自 `evolve.mjs --dry-run`；A 引用真实抽取样本 |
| [`../qoder_evolution_agent_v2_20261203.md`](../qoder_evolution_agent_v2_20261203.md) | v2 设计：分阶段、raw tools、board@step、schema/证据校验、实测与权衡 | oracle/designer 设计输入 + 实现记录 |

约定：

- `decision_prompt*` / `reflection_prompt*` 的 fence 内容是 `common/llm.py` 送进
  client 的 `messages[k].content` 原文，只应用 `redact()`；生成器不会二次渲染。
- Qoder 没有 `temperature`，样本头写「temperature 未发送」；`max_tokens` 只是
  Python 客户端字段，Qoder CLI 不强制执行。
- 会话事实（stage/seed/deck/library/model/usage）写在每个文件开头的元数据里。
- 自进化 agent 的证据包/工具面在 `self_evolution_agent.md`；真实运行与负结果见
  [`../qoder_evolution_smoke_20261203.md`](../qoder_evolution_smoke_20261203.md)。
