# Qoder 集成（2026-12-03）

> 口径：Qoder CN PAT，模型 `DeepSeek-Flash`（上游 `dfmodel`）。所有 run 记录
> `provider=qoder_sdk|qoder_cli`、`credits`、`temperature_control=false`。
> Qoder 没有 `temperature`，**不能与 `deepseek-v4.1-flash` 的历史数字配对**。

## 1. 交付

| 路径 | 作用 |
|---|---|
| `tools/qoder/bridge.mjs` | 对局/抽取：OpenAI 兼容 localhost 桥，Agent SDK daemon，`query()` 每请求独立 `systemPrompt`、`maxTurns=1`、`tools:[]`、`persistSession:false` |
| `tools/qoder/cli-bridge.mjs` | 官方 CN CLI 路线：每请求一次 `qoderclicn -p ... --max-turns 1 --tools ""` |
| `tools/qoder/evolve.mjs` | 自进化分析：SDK agent + workspace-only MCP 工具（读/搜/`gitcg_run`/`write_proposal`） |
| `tools/qoder/sandbox.mjs` | realpath 路径边界、命令白名单、子进程 env 清洗 |
| `tools/qoder/test-sandbox.mjs` | 沙箱自测（真实脚本化 `npc.eval` + 拒绝用例） |
| `scripts/qoder_setup.sh` | 从 research 区域复制 PAT 到 `.secrets/qoder_pat`（0600），`npm ci --offline` |
| `scripts/qoder_serve.sh` | start/start-cli/stop/status；两个桥都只绑 `127.0.0.1` |
| `scripts/qoder_env.sh` | 导出 `GITCG_LLM_*`（provider、credits、effort=none、workers=8） |
| `scripts/qoder_evolve.py` | 构建证据包（逐关统计、代表 trace、当前库、规则/牌组、门禁历史）并调用 `evolve.mjs` |
| `common/llm.py` | `provider`、`LLMUsage.credits`、`temperature` 不可用时完全省略 |
| `skillloop/admission.py` | `tokens>0 或 credits>0` 才算模型用量；两者皆 0 仍判 `invalid` |
| `skillloop/run.py` / `skillloop/parked.py` | 行/meta 记录 `provider`、`credits`、`temperature_control` |
| `tests/test_common_llm.py` / `tests/test_skill_admission.py` | credits 解析、无 temperature、credit-only 用量 |

npm 全部在 `tools/qoder/node_modules`（gitignored），安装命令
`QODER_SKIP_DOWNLOAD=1 npm ci --offline`；CN CLI 1.1.102 也在同一目录。
PAT 只从 `.secrets/qoder_pat` 读取，`accessToken(PAT)` 直传 SDK，不进入 daemon env；
日志只打印模型名、时长、credits。

## 2. 实测

### 2.1 对局：effort=none，8 并发

8 个并发请求（7 KB system + 2 KB user）：

```
wall 2.76 s；单请求 2.65–2.76 s；8/8 stop；0 error；1.159 credits
```

`skillloop.run --group llm_empty --stages timmie --seeds 11,12 --workers 8`：

```
2 games, 38 llm_calls, 0 llm_errors, 30.9 s
three_star 1/2；3★ seed 11，2★ seed 12
provider=qoder_sdk，credits=5.976851437，cost_usd=0
temperature_control=false
```

行级样例（`data/runs/qoder_smoke.jsonl`）：

```json
{"stage":"timmie","seed":11,"three_star":true,"llm_calls":21,"llm_errors":0,
 "provider":"qoder_sdk","credits":2.867249358,"temperature_control":false,
 "model":"DeepSeek-Flash","cost_usd":0.0}
```

更大的吞吐检查（`--seeds 13` 是 1–13，不是单 seed）：

```
13 games, 244 llm_calls, 1 llm_error, 5/13 3★, 30.217 credits, 80.4 s wall
```

即 8 并发下 13 局约 80 s；单局 11–28 次调用。**注意**：同一 seed 11 在
2 局 run 是 3★、在 13 局 run 是 2★——Qoder 没有 `temperature`，逐局决策会变；
绝对 3★ 率不能与旧端点或小样本互比，配对实验要按同 provider 重跑并加大 n。
244 次调用里 1 次解析失败（`llm_errors=1`，policy 回落 expert），说明
Qoder 的输出偶发不合 JSON；gate 会因此判 `invalid`，跑门禁前要先看该字段。

### 2.2 抽取：同一 bridge，effort=high

```
python -m scripts.extract_skills --rows data/runs/qoder_smoke.jsonl \
  --base data/skills/dyn_v4 --out data/qoder/extract_test \
  --only-stages timmie --dry-run
→ 1 stage profile -> 2 candidates (1 call, 0 errors, $0.0000, 4.1019 credits)
```

### 2.3 自进化 agent：工作区工具 + 真实 gitcg 实验

证据包：`data/qoder/bundles/smoke_timmie.json`（timmie 5 局、逐关统计、2 条 trace、
当前 40 条技能、规则/牌组、门禁历史）。一次 16-turn 运行：

```
232.48 s，11.9865 credits，subtype=success，proposal.json 11.8 KB
```

强制实验的 8-turn 运行：

```
85.62 s，5.7968 credits，8/8 turns
gitcg_run args=[-m npc.eval --stages timmie --deck superconduct_aggro --seeds 11
                --policy expert:superconduct_aggro --workers 1
                --raw data/qoder/workspace/qoder_probe.jsonl]
exit=0，2.75 s
```

工具调用：`workspace_read`、`workspace_list`、`workspace_search`、`gitcg_run`、
`write_proposal`；内置 `Bash/Read/Write/Edit/Web` 均被 `tools:[]` + `disallowedTools` 禁用。

### 2.4 沙箱

`node tools/qoder/test-sandbox.mjs`：11/11 通过，包含

- 读取 `data/skills/dyn_v4/library.json`；
- 拒绝 `.secrets/qoder_pat`、`.env`、`../key.txt`、`/tmp/...`；
- 拒绝 `--policy llm:*`、`--raw` 写出 `data/qoder/workspace`、`--workers 8`；
- 真实 `npc.eval`（`expert:superconduct_aggro`，seed 11，1 worker）exit 0，2.79 s。

### 2.5 官方 CLI 路线

`cli-bridge.mjs` 单次请求：`content='{"double": 2n}'`，6.695 s，0.2321 credits。
CLI 每次启动约 1.3 s（34 MB bundle）+ 认证/推理；适合抽取/兜底，不适合 1600 次对局。

## 3. 限制与注意事项

1. **没有 `temperature`**：Qoder CLI/SDK 都不暴露。`temperature_control=false` 写进行/meta；
   新 provider 的结果不能与旧端点结果配对。
2. **tokens=0**：Qoder 只返回 credits。admission 已改成「tokens 或 credits」；报告里的
   成本口径用 credits，不伪造 token。
3. **effort 默认值**：Qoder 默认 effort 很高（7 KB prompt 实测 50–180 s）。对局桥默认
   `--effort none`，抽取传 `high`，自进化 agent 传 `high`；不要用默认 effort 跑对局。
4. **max_tokens 不生效**：CLI 不强制 `max_tokens`；输出长度靠 prompt/effort。
5. **并发**：Qoder 桥默认 8；引擎侧用 `--workers 8`（本机 6C/12T 实测可用）。
   项目原有的「LLM 并发 ≤2」规则只适用于旧端点；Qoder 的 8 并发是显式例外。
6. **合规**：只使用官方 CLI / Agent SDK；桥仅 `127.0.0.1`、单账号、不共享、不对外。
   内部反代未使用。

## 4. 复现

```bash
bash scripts/qoder_setup.sh
bash scripts/qoder_serve.sh start          # 8791, effort=none, concurrency=8
source scripts/qoder_env.sh
python -m scripts.probe_llm --repeats 2

python -m skillloop.run --group llm_empty --stages timmie --seeds 11,12 \
  --workers 8 --model DeepSeek-Flash --out data/runs/qoder_smoke.jsonl

python -m scripts.extract_skills --rows data/runs/qoder_smoke.jsonl \
  --base data/skills/dyn_v4 --out data/qoder/extract_test \
  --only-stages timmie --dry-run

python -m scripts.qoder_evolve --rows data/runs/evo_r3_train_s11-12-13-14-15.jsonl \
  --stages timmie --tag qoder_demo --max-turns 16

node tools/qoder/test-sandbox.mjs
```

## 5. 验证命令与结果

| 命令 | 结果 |
|---|---|
| `pytest -q -m "not slow"` | exit 0；8 个既有 skip（deck corpus / arena 矩阵） |
| `node tools/qoder/test-sandbox.mjs` | 11/11 pass，真实 `npc.eval` exit 0 |
| `python -m scripts.qoder_evolve ... --bundle-only` | bundle 生成，`expert_decks` 20 个 |
| `python -m scripts.qoder_evolve ...` | Qoder 16-turn 成功，proposal + transcript + result |
| `curl /health` | `provider=qoder_sdk`，daemon ready，calls/credits 计数 |
