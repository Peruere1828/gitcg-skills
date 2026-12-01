# Qoder 迁移方案（提案）— 2026-12-01

> 状态：**提案，未改代码**。基于 `/home/ubuntuaaa/projects/tmp/qoder-research/` 的研究与本日实测。
> 目标：用 Qoder 的额度降低推理成本，并把省下的钱转成**更多 seeds / 更多复现**，而不是期待更大的效应量。

## 0. 先说合规

Qoder 的 ToS/文档明确禁止「未经授权转接、转售或向第三方提供共享访问」，并禁止逆向工程与用代理抓取服务数据
（研究文档 §5 引用了 `docs.qoder.com/qoder/model-selector` 与产品协议 3.2.9–3.2.12）。
因此有两条路线，性质完全不同：

| 路线 | 机制 | 合规 | 速度 | 建议 |
|---|---|---|---|---|
| **A. 官方 CN CLI 适配器** | 每条请求 shell 调用一次 `qoderclicn -p ... --max-turns 1 --tools ""` | ✅ 官方支持的方式 | 每次 1–7 s（进程启动） | **推荐**；抽取/离线批处理首选 |
| **B. 内部网关反代** | 本地 `qoder-proxy` 暴露 OpenAI `/chat/completions` | ❌ 违反 relay/逆向条款，可能限流/封号 | ~1 s，256 并发实测 | 仅本地个人研究；不对外、不共享、不进生产 |

本提案默认按 **A** 设计，B 作为「你明确接受风险时的本地加速选项」。若选 B，建议至少：只绑 `127.0.0.1`、
不提交任何代理配置、不在报告/日志里出现 PAT、所有 Qoder 结果标注 `provider=qoder_proxy` 以便随时作废。

## 1. 本日实测（可复现）

### 1.1 官方 CLI 单次调用

```bash
cd /home/ubuntuaaa/projects/tmp/qoder-research
SYSTEM='你是只输出 JSON 的助手。用户给 n，只输出 {"double": 2n}。' \
  MODEL=DeepSeek-Flash EFFORT=high ./oneshot.sh "21"
```

结果（1.18 s）：

```json
{"subtype":"success","is_error":false,"num_turns":1,"result":"{\"double\": 42}",
 "total_credits":0.0832,"usage":{"input_tokens":0,"output_tokens":0}}
```

### 1.2 官方 CLI 的 localhost 适配器 + 本项目客户端

启动 `python3 qoder_oneshot_server.py`（127.0.0.1:8790），把本项目 `common/llm.py` 指过去：

```bash
GITCG_LLM_BASE_URL=http://127.0.0.1:8790/v1 \
GITCG_LLM_API_KEY=dummy GITCG_LLM_MODEL=DeepSeek-Flash \
GITCG_LLM_TIMEOUT=120 python -c "from common.llm import build_llm_client; ..."
```

结果：`content='{"double": 42}'`，`finish_reason=stop`，**5.03 s/次**；但
`usage={calls:1, prompt_tokens:0, completion_tokens:0, cost_usd:0}`。

**关键缺口**：Qoder CLI 不返回 token 数，只返回 credits；适配器也只暴露 `usage.credits`。
本项目的成本/预算/有效性护栏都按 token 与 `$` 设计，直接迁移会出现：
`cost=$0`、`tokens=0`，而门禁的「无模型用量 = invalid」会把整轮判无效。

### 1.3 反代（研究文档实测，本次未复跑）

OpenAI 兼容（system 需打补丁，否则被丢弃）、`max_tokens=32768` 不截断、返回 usage/finish_reason、
256 并发 p95≈1 s；短请求建议留 64–128 并发。模型 `DeepSeek-Flash` 的实际上游是
**DeepSeek-V4.1-Flash-1017**，与本项目当前 `deepseek-v4.1-flash` 同系，但**服务栈不同，不能直接配对历史数字**。

## 2. 迁移架构（路线 A）

### 2.1 进程与配置

```
.env（gitignored）
  GITCG_LLM_PROVIDER=qoder_cli
  GITCG_LLM_BASE_URL=http://127.0.0.1:8790/v1
  GITCG_LLM_API_KEY=local-only          # 适配器不校验；真实 PAT 在 ../key.txt
  GITCG_LLM_MODEL=DeepSeek-Flash
  GITCG_LLM_TIMEOUT=180
  GITCG_LLM_REASONING=none              # 对局；抽取用脚本参数 effort=high
```

- 适配器从 `../key.txt` 读 PAT，**不写进 `.env`、不进日志**；`scripts/qoder_serve.sh` 负责启动/健康检查/退出。
- 适配器只绑 `127.0.0.1`；每次调用一个 `qoderclicn` 进程（临时空目录，禁用工具与会话持久化）。

### 2.2 代码改动（约 1 天）

| 文件 | 改动 |
|---|---|
| `common/llm.py` | `LLMConfig.provider`；`LLMUsage.credits`；`_record_usage` 解析 `usage.credits`；无 token 时仍记 `calls` 与 `credits`；`build_llm_client` 按 provider 校验配置 |
| `skillloop/run.py` | 逐局行与 meta 增加 `provider`、`credits`；`GITCG_LLM_BUDGET_USD` 之外增加 `GITCG_LLM_BUDGET_CREDITS`（若额度无限可只记录不设限） |
| `skillloop/admission.py` | `require_model_usage` 接受「tokens>0 **或** credits>0」；否则 Qoder 轮次会被误判 invalid |
| `scripts/probe_llm.py` | 打印 provider/model/credits；3 次调用的健康检查同时验证 system prompt 与 JSON |
| `scripts/qoder_serve.sh`（新） | 启动适配器、`/health`、失败即退出；可选 `--proxy` 分支（仅本地研究） |
| 文档 | `EVAL_PROTOCOL §6` 成本门禁改为「$ 或 credits」；`PROVENANCE` 记录 provider/endpoint；`STATUS` 标注当前 provider |
| 测试 | credits 解析、无 token 时的 usage、admission guard、provider 写入 meta |

### 2.3 配置映射的坑

| 项 | 现状 | Qoder CLI |
|---|---|---|
| `reasoning_effort=none` | 本项目对局默认 | Qoder 模型没有 `none` 档（DeepSeek-Flash 是 low/high/max）→ 映射为空（不加 `--reasoning-effort`）或 `low`；要 A/B |
| `max_tokens=64` | 对局输出很短 | CLI 不支持 `max_tokens`，适配器会忽略；输出长度靠 prompt 与 effort 控制。抽取的 32768 不受影响 |
| `temperature=0` | 降低采样方差 | CLI 未暴露 temperature；只能靠 prompt 约束 + 校验重试 |
| 模型名 | `deepseek-v4.1-flash` | CN 显示名 `DeepSeek-Flash`（上游 `dfmodel`）；写进 meta，不能与旧 run 混跑 |

## 3. 校准计划（迁移前必须做）

新 provider = 新配置，**旧数字全部不可配对**（`EVAL_PROTOCOL` 已规定）。顺序：

1. **健康检查**：`scripts/probe_llm` 3/3 有回复、system prompt 生效、JSON 可解析、credits 有值。
2. **同模型小基线**：`llm_empty`，4 关 × 2 seeds（8 局），Qoder 与当前端点**各跑一遍**
   （同一 prompt/seed）；比 3★、`llm_errors`、每局秒数、credits。8 局只够看「是否可用」，不够比质量。
3. **抽取 A/B（离线，最省）**：用同一份 `data/runs/evo_r3_train_s11-15.jsonl`，
   两个 provider 各抽一次，比较候选数量、`replaces` 命中、文本相似度；抽取不需要对局，适合先迁移。
4. **决策校准**：若第 2 步 `llm_errors≈0` 且 3★ 不低于当前端点，再在 4 关 × 3 seeds 上跑
   `llm_empty` + `scripted` 配对；否则 Qoder 只用于抽取，对局继续用现端点。
5. **复跑试点**：用 Qoder 重跑 P0-E（lan，100 seeds）看 v12 的 +0.06 是否复现；
   这是「换 provider 后结论是否稳定」的直接检验。

## 4. 对自进化的实际影响

- **省钱**：试点 $2.94 里推理占 ~$2.5；改 Qoder 后接近 $0，$15 预算可全部变成对局/复现。
- **但不提高效应量**：试点已测到真实效应 ~+6pp、τ≈0.10、16 关门禁 10–11pp；
  免费推理不会让 +6pp 变成 +15pp，只会让我们**有能力做 100–200 seeds 的确认与重复**。
- **瓶颈变成 CPU**：一局约 70 s、2 并发 ≈ 36 s/局墙钟；100-seed 包级测试（200 局）≈ 2 h。
  Qoder 反代能到 256 并发，但引擎跑不动那么快；4–8 并发是合理上限。
- **具体能做的事**（按价值排序）：
  1. 对 v10 的 blanche/timmie 包做 100-seed 复现（补齐 4 个包）；
  2. 对任何 p<0.05 的候选做 200-seed 确认（400 局，~4 h）；
  3. 抽取训练块从 10 seeds 提到 20–50，看候选质量是否提升；
  4. 多次独立复现同一候选，估计「首次显著」的虚高幅度。
- **不要做**：把 Qoder 的对局结果与 `deepseek-v4.1-flash` 的历史表直接比较；不要因为免费就把并发拉到 64+ 去跑对局（CPU 会拖死，且偏离 2 并发口径）。

## 5. 风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| ToS/账号 | 反代可能限流/封号；官方也不允许 relay | 默认走 CLI；反代仅本地、不共享、随时可撤 |
| 额度 | 研究记录 3000 credits（~2027-01-01）；每次 ~0.07 credits | 若你确认无限则只记录；否则设 credits 预算 |
| 端点/模型漂移 | Qoder 可能改 `dfmodel` 映射或限流 | 每轮记录 model/credits/时间；关键结论换 provider 复跑 |
| 非确定性 | 研究观察到偶发不按格式（“OK”→“好的”） | 现有 JSON 解析 + 重试；抽取加严格校验 |
| 延迟 | CLI 5 s/次；对局 1600 次调用 → +2 h/run | 抽选用 CLI；对局若走 CLI 需接受变慢 |
| 数据 | prompt 会离开本机到 Qoder | 只发游戏状态/技能文本，不含 key/个人信息 |
| 密钥 | PAT 等价账号权限 | `key.txt`/`.env` 均在 gitignore；日志只打印模型名 |

## 6. 建议的落地顺序

1. 你确认路线：**A（官方 CLI，推荐）** 还是 B（本地反代，接受风险）；
2. 实现 provider/credits/admission guard + 测试（1 天）；
3. 健康检查 + 抽取 A/B（半天，几乎不耗对局）；
4. 8 局 `llm_empty` 校准；决定「只抽选」还是「对局也用」；
5. 用 Qoder 重跑 P0-E（100 seeds）核对结论；
6. 再决定是否恢复 Phase 1，以及是否把训练块加到 20–50 seeds。

## 7. 复现（本日证据）

```sh
cd /home/ubuntuaaa/projects/tmp/qoder-research
SYSTEM='你是只输出 JSON 的助手。用户给 n，只输出 {"double": 2n}。' \
  MODEL=DeepSeek-Flash EFFORT=high ./oneshot.sh "21"

python3 qoder_oneshot_server.py &        # 127.0.0.1:8790
curl -s http://127.0.0.1:8790/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"DeepSeek-Flash","reasoning_effort":"high","messages":[{"role":"system","content":"只输出 JSON"},{"role":"user","content":"21"}]}'
```

## 8. 常驻与 Agent SDK 调研（explorer，2026-12-01）

> 只读调研：本地 CLI 包、npm 缓存、`--help/--version`；未做真实 Qoder 补全。

### 8.1 裁决表

| 选项 | 合规 | 启动/次 | 能否服务 1600 次独立请求 | 结论 |
|---|---|---|---|---|
| 官方 CLI 单次 `-p` | ✅ 允许 | 实测 ~5 s（其中 ~1.3 s 是 Node 解析 34 MB bundle） | 能，但慢 | 抽取首选 |
| 裸 `--input-format stream-json` 常驻 | ⚠️ 未文档化 | 省进程启动 | **不能**：一个进程=一个会话，system prompt 启动时固定，无“新会话/改 system”控制项 | 不采用 |
| **Agent SDK（`--sdk` daemon）** | ✅ 文档点名 Agent SDK | **daemon 复用，不每次起 CLI** | **能**：每请求独立 `systemPrompt`、`maxTurns:1`、`persistSession:false` | **对局首选** |
| Cloud Agents API | ✅ 生产推荐 | 多步 HTTP | 能 | 生产路线 |
| 内部反代 | ❌ 禁止 | ~1 s | 能 | 不采用 |

### 8.2 关键证据

- CLI 帮助确有 `--input-format/--output-format/-p/--resume/--session-id/--system-prompt`；
  bundle 里有隐藏 `--sdk`、`--acp`、`remote-control`、`mcp`。
- `--sdk` 对应 `createSdkServer` + `daemon.create_server`（bundle @11857000）；
  入口守卫强制 `--print --input-format stream-json --output-format stream-json`。
- SDK：本机 npm 缓存里有 `@qoder-ai/qoder-agent-sdk@1.0.61`（201 KB，已解包到 `/tmp/opencode/qoder-sdk/`，未安装）。
  `query()` 走进程级 daemon，不每次 spawn CLI；`Options` 有 `systemPrompt`、`model`、`maxTurns`、
  `persistSession`、`tools`、`includePartialMessages`，**没有 `temperature`**；
  返回 `usage`（input/output tokens、cache）、`total_credits`、`modelUsage`。
- **CN 风险**：缓存里是 global 版（`QODER_PERSONAL_ACCESS_TOKEN`、下载 global CLI）；
  CN 版包名 `@qodercn-ai/qodercn-agent-sdk` 只出现在 bundle 字符串里，本地缓存没有。
  wire protocol 1.5.0 与 CN CLI 1.1.102 匹配；global SDK + `pathToQoderCLIExecutable=<CN CLI>` +
  `accessToken(PAT)` 的组合**未验证**。
- `--input-format` 是登记在内部配置键 `input_format` 上的一等参数（不是实验残留），另有隐藏别名 `-f <format>`；
  `--prompt/--prompt-interactive/--input-format/--print/--acp` 在部分路由下互斥，说明这些属于内部路由而非稳定公共接口。
- `--input-format stream-json` 必须同时给 `--output-format stream-json`（bundle `initInput()` 直接抛错）；
  流式输入走独立的 `headlessStreamJson` 分支（与 `--print` 同路径），输出格式枚举为 `text|json|stream-json`。
  这进一步确认：它只能做「单会话 + 启动期固定 system prompt」，不能服务每请求不同 system 的批量调用。
- 启动成本：`qoderclicn --version` 1.26–1.29 s（34 MB JS 解析），`--list-sessions` 1.77 s；
  `-p` 的 5 s 还包含初始化、PAT→jobToken、推理与适配器开销。4–8 并发时启动 CPU 会互抢。

### 8.3 修订后的架构

```
抽取（16 次/轮）：官方 CLI -p（简单、~82 s/轮，常驻化收益 < 复杂度）
对局（若校准通过）：Python common/llm.py → 本地 Node 桥(127.0.0.1)
    桥: startDaemon({ pathToQoderCLIExecutable: qoderclicn, auth: accessToken(PAT) })
    query({ prompt: user, options: { systemPrompt, model, maxTurns:1,
            persistSession:false, settingSources:[], tools:[] } })
```

Python 侧仍走 OpenAI 兼容（只需改 `base_url` + provider/credits 记账）。桥约 150–250 行 Node，
只绑 127.0.0.1、单账号、不共享；PAT 只从 `key.txt` 读。

### 8.4 待验证（需要账号/联网）

1. `@qodercn-ai/qodercn-agent-sdk` 是否发布、与 CN CLI 1.1.102 是否匹配；
2. global SDK + CN CLI + 显式 PAT 是否可用；
3. daemon 的 session open 延迟与并发上限；
4. CN 上 SDK 的 `usage` 是否返回非零 tokens（现有 `-p json` 返回 0）；
5. 每进程是否重复 PAT→jobToken 交换（决定 5 s 里认证占比）；
6. 隐藏参数 `--fake-responses` 能否离线跑 headless（无密钥测启动/多会话）。

### 8.5 对提案 §6 的修订

落地顺序改为：**先验证 SDK 的 CN 可用性**（用本地缓存离线安装 + `--fake-responses`），
再决定对局是否走 SDK；抽取可以直接用现有 CLI 适配器，不必等 SDK。
