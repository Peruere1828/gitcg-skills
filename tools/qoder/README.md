# tools/qoder — project-local Qoder bridge

Two localhost processes over the official Qoder CN CLI / Agent SDK:

| Entry | Port | Used for | Driver |
|---|---|---|---|
| `bridge.mjs` | 8791 | in-game decisions, skill extraction | Agent SDK daemon (`query()`) |
| `cli-bridge.mjs` | 8792 | official-CLI fallback / comparison | one `qoderclicn -p` process per request |
| `evolve.mjs` | — | two-phase self-evolution analyst (explore → propose) | Agent SDK + in-process MCP tools |

Everything is project-local: `node_modules/` lives here and is gitignored, and
the CN CLI is `tools/qoder/node_modules/.bin/qoderclicn`. Nothing is installed
globally and the npm install is offline (`QODER_SKIP_DOWNLOAD=1 npm ci --offline`).

## Compliance

The bridges only wrap the official Qoder CN CLI / Agent SDK with this account's
PAT. They bind to `127.0.0.1`, are single-user, do not relay or resell Qoder's
service, and are not exposed to other machines or users. The internal reverse
proxy is deliberately not used (its relay/ToS risk is documented in
`reports/qoder_migration_20261201.md`).

## Setup

```bash
bash scripts/qoder_setup.sh      # copies the PAT (0600) + npm ci --offline
bash scripts/qoder_serve.sh start        # SDK bridge, 127.0.0.1:8791
bash scripts/qoder_serve.sh start-cli    # optional CLI bridge, 127.0.0.1:8792
bash scripts/qoder_serve.sh status
```

The PAT is read from `<repo>/.secrets/qoder_pat`, which is gitignored. It is
never printed, never placed in the daemon environment, and never written to a
run row or a log.

## In-game / extraction

```bash
source scripts/qoder_env.sh
python -m scripts.probe_llm --repeats 2

# in-game: effort=none, concurrency 8
python -m skillloop.run --group llm_empty --stages timmie --seeds 11,12 \
  --workers 8 --model DeepSeek-Flash --out data/runs/qoder_smoke.jsonl

# extraction: scripts.extract_skills requests effort=high itself
python -m scripts.extract_skills --rows data/runs/evo_r6_train_s26-30.jsonl \
  --base data/skills/dyn_v4 --out data/skills/dyn_v4 --only-stages auto

# official-CLI route (slower, one process per call)
GITCG_LLM_BASE_URL=http://127.0.0.1:8792/v1 GITCG_LLM_PROVIDER=qoder_cli \
  python -m scripts.probe_llm --repeats 2
```

The bridge returns an OpenAI-shaped completion with
`usage.credits` / `usage.total_credits`; token counts are honestly zero because
Qoder does not expose them. `common/llm.py` records credits, the admission gate
accepts `credits > 0` as model usage, and rows/meta carry
`provider`, `credits` and `temperature_control=false` (Qoder has no
`temperature`; do not pair these runs with `deepseek-v4.1-flash` runs).

## Self-evolution analyst (v2, two phases)

```bash
python -m scripts.qoder_evolve --rows data/runs/evo_r6_train_s26-30.jsonl \
  --library data/skills/dyn_v4 --tag evo_r6 --max-turns 12
```

It builds a compact **index** (`data/qoder/bundles/<tag>.json`: per-stage stats,
case list, library index, admission, stage decks/rules; no embedded traces), then
runs two Qoder queries:

1. **explore**: `list_games` / `read_row` / `read_trace` / `board_at_step`
   (raw rows written with `skillloop.run --trace-views`), optional one scripted
   `gitcg_run`, then a schema-validated `diagnosis.json`. Tool budget: ≤2/2/2/3
   calls, diagnosis by turn 8.
2. **propose**: only `workspace_read` + `write_proposal`; writes at most 3
   Chinese `stage_specific` candidates with evidence refs. `write_proposal`
   rejects duplicate ids, descriptions >300, bad replaces, wrong stage pins,
   and quotes that are not literal trace/action substrings.

The phase prompts live in `tools/qoder/prompts.mjs`; validation in
`tools/qoder/schema.mjs`. Built-in Bash/Read/Write/Edit/Web tools are disabled.
The deterministic `skillloop.gate` remains the only admission path.

### Raw-data / board inspector

```bash
python -m scripts.qoder_inspect list  --rows data/runs/evo_r6_train_s26-30.jsonl
python -m scripts.qoder_inspect row   --rows ... --stage timmie --seed 12
python -m scripts.qoder_inspect trace --rows ... --stage timmie --seed 12 --limit 40
python -m scripts.qoder_inspect board --rows ... --stage timmie --seed 12 --step 10
```

`board` reads `decision_views` / `decision_meta` written by
`skillloop.run --trace-views`; older rows return the rendered trace and an
explicit "exact view unavailable" marker instead of inventing a board. The
views include the masked player view (opponent hand/dice hidden), so the agent
sees exactly the public information the in-game prompt used.

## Verification

```bash
node tools/qoder/test-sandbox.mjs   # real scripted npc.eval + denial checks
node tools/qoder/probe-sdk.mjs      # one SDK daemon query (uses credits)
```

See `reports/qoder_integration_20261203.md` for the measured results.
