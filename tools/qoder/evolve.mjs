#!/usr/bin/env node
/**
 * Qoder self-evolution analyst.
 *
 * Runs one Qoder Agent SDK query with a workspace-only MCP toolset:
 *   workspace_read / workspace_list / workspace_search
 *   gitcg_run    (scripted-policy `python -m npc.eval` experiments only)
 *   write_proposal
 *
 * Built-in tools (Bash/Read/Write/Edit/Web/...) are disabled. The agent can
 * only touch files through the guarded tools in sandbox.mjs. It never receives
 * the PAT; the daemon authenticates in this host process and the tool
 * subprocesses get a scrubbed environment.
 *
 * Usage:
 *   node tools/qoder/evolve.mjs --bundle data/qoder/bundles/<id>.json \
 *     --out data/qoder/proposals/<id> [--max-turns 8]
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  accessToken,
  createSdkMcpServer,
  query,
  shutdownDaemon,
  startDaemon,
  tool,
} from "@qoder-ai/qoder-agent-sdk";
import { z } from "zod";
import {
  REPO,
  SANDBOX_SUMMARY,
  listWorkspace,
  readWorkspaceFile,
  resolveInside,
  runGitcg,
  searchWorkspace,
} from "./sandbox.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));

function arg(name, fallback) {
  const index = process.argv.indexOf(`--${name}`);
  if (index >= 0 && process.argv[index + 1] !== undefined) return process.argv[index + 1];
  return fallback;
}
function has(name) {
  return process.argv.includes(`--${name}`);
}

const MODEL = arg("model", process.env.QODER_MODEL || "DeepSeek-Flash");
const MAX_TURNS = Math.max(1, Number(arg("max-turns", 16)));
const TASK = arg("task", "");
const EFFORT = arg("effort", process.env.QODER_EVOLVE_EFFORT || "high");
const TIMEOUT_MS = Math.max(30_000, Number(arg("timeout", process.env.QODER_EVOLVE_TIMEOUT_MS || 900_000)));
const PAT_FILE = arg(
  "pat-file",
  process.env.QODER_PAT_FILE || path.join(REPO, ".secrets/qoder_pat"),
);
const CLI_BIN = arg(
  "cli",
  process.env.QODER_CLI_BIN || path.join(here, "node_modules/.bin/qoderclicn"),
);
const bundleArg = arg("bundle", "");
if (!bundleArg) {
  console.error("usage: node tools/qoder/evolve.mjs --bundle <json> --out <dir>");
  process.exit(2);
}
const bundle = resolveInside(bundleArg);
if (!fs.existsSync(bundle.absolute)) throw new Error(`bundle not found: ${bundle.relative}`);
const stamp = new Date().toISOString().replace(/[:.]/g, "-");
const outArg = arg("out", `data/qoder/proposals/${stamp}`);
const out = resolveInside(outArg);
fs.mkdirSync(out.absolute, { recursive: true });
const transcriptPath = path.join(out.absolute, "transcript.jsonl");

const summary = JSON.parse(fs.readFileSync(bundle.absolute, "utf8"));
const perStage = Object.fromEntries(
  Object.entries(summary.per_stage || {}).map(([stage, item]) => [
    stage,
    {
      n: item.n,
      three_star: item.three_star,
      rate: item.three_star_rate,
      mean_stars: item.mean_stars,
      failures: item.objective_failures,
    },
  ]),
);
const compact = {
  rows: summary.rows ?? summary.n_rows ?? null,
  stages: summary.stages ?? null,
  seeds: summary.seeds ?? null,
  library_version: summary.library?.library_version ?? summary.library_version ?? null,
  run_model: summary.model ?? null,
  per_stage: perStage,
  stage_decks: Object.fromEntries(
    Object.entries(summary.stage_decks || {}).map(([stage, item]) => [stage, item.deck || item]),
  ),
};

const SYSTEM = `You are the analysis agent for a GITCG (Genius Invokation TCG) skill self-evolution project.
You receive one evidence bundle built from a training run and the current skill library.
Your job is diagnostic: find why specific stages fail, propose concrete skill candidates,
and optionally run scripted-policy experiments to test a hypothesis.

TOOL PROTOCOL (important, saves turns)
- The tools are exposed through mcp_call. Do NOT call mcp_get or mcp_list; you already have the schemas below.
- Read a file: mcp_call({"toolName":"mcp__gitcg__workspace_read","arguments":{"path":"...","limit":120}})
- List a dir:  mcp_call({"toolName":"mcp__gitcg__workspace_list","arguments":{"path":"..."}})
- Search:      mcp_call({"toolName":"mcp__gitcg__workspace_search","arguments":{"query":"...","glob":"*.json"}})
- Experiment:  mcp_call({"toolName":"mcp__gitcg__gitcg_run","arguments":{"args":["-m","npc.eval",...],"timeout_s":300}})
- Write final: mcp_call({"toolName":"mcp__gitcg__write_proposal","arguments":{"proposal":{...}}})
- Do not inspect npc/eval.py or other source code. The bundle and the command template are enough.

HARD RULES
- The only readable paths are inside this repository.
- Never attempt to read .secrets, .env, .git, node_modules, or any path outside the repo.
- The only command runner is gitcg_run. It allows only scripted/expert npc.eval (<=2 stages, <=4 seeds, <=8 workers, --raw under data/qoder/workspace/), scripts.estimate_tau, scripts.compare_eval_runs.
- Do NOT run LLM policies, do NOT modify the library or admission ledger, do NOT run the gate.
- A deterministic paired gate decides admission. You produce evidence and candidates; you never admit a skill.
- Budget: at most ONE experiment. If the bundle is enough, skip experiments and write the proposal immediately.
- Do NOT list or search data/runs; the bundle already contains the per-stage statistics and representative traces. Do not inspect source code.
- Aim to write the proposal by turn 10 and answer by turn 14.

EXPERIMENT TEMPLATE (use a deck from bundle.expert_decks; stage_decks may name a non-expert deck):
["-m","npc.eval","--stages","<stage>","--deck","<expert_deck>","--seeds","<one seed>","--policy","expert:<expert_deck>","--workers","1","--raw","data/qoder/workspace/qoder_probe.jsonl"]

Evidence bundle: ${bundle.relative}
Bundle summary: ${JSON.stringify(compact)}
Sandbox: ${JSON.stringify(SANDBOX_SUMMARY)}

Final answer: output exactly one JSON object with this shape:
{
  "summary": "one paragraph",
  "stage_findings": [{"stage": "...", "diagnosis": "...", "evidence": ["..."]}],
  "candidates": [{"stage": "...", "skill_id": "...", "layer": "stage_specific", "skill_name": "...", "description": "...", "replaces": "optional-existing-id"}],
  "experiments": [{"args": ["..."], "exit": 0, "takeaway": "..."}],
  "next_actions": ["..."]
}
Write the same object to write_proposal before you finish.`;

const USER = `Analyze the training run in ${bundle.relative}. Read the bundle first (it is compact JSON; use limit=400 if your reader needs it), then the current library (data/skills/dyn_v4/library.json) and the stage rules (configs/npc/special_rules.json). Focus on the stages with the lowest three-star rate and the failed objectives. Propose at most 3 candidates. Run at most one experiment, only if it distinguishes two explanations. Write the final proposal JSON and then answer with the same JSON.${TASK ? `

ADDITIONAL INSTRUCTION: ${TASK}` : ""}`;

if (has("dry-run")) {
  console.log(JSON.stringify({ system: SYSTEM, user: USER, bundle: bundle.relative, out: out.relative }, null, 2));
  process.exit(0);
}

const pat = fs.readFileSync(PAT_FILE, "utf8").trim();
if (!pat) throw new Error(`empty PAT file: ${PAT_FILE}`);
const SECRET = pat;
function redact(text) {
  const value = String(text ?? "");
  return SECRET ? value.split(SECRET).join("pt-***") : value;
}

const transcript = fs.createWriteStream(transcriptPath, { flags: "a" });
function record(event) {
  try {
    transcript.write(`${redact(JSON.stringify(event))}\n`);
  } catch {
    // transcript is diagnostic only
  }
}

const server = createSdkMcpServer({
  name: "gitcg",
  version: "1.0.0",
  tools: [
    tool(
      "workspace_read",
      "Read a UTF-8 text file inside the repository. Optional line offset/limit.",
      {
        path: z.string().describe("repo-relative path"),
        offset: z.number().int().min(0).optional(),
        limit: z.number().int().min(0).optional(),
      },
      async ({ path: relative, offset, limit }) => {
        try {
          const text = readWorkspaceFile(relative, { offset, limit });
          record({ type: "tool", name: "workspace_read", path: relative, chars: text.length });
          return { content: [{ type: "text", text }] };
        } catch (error) {
          return { content: [{ type: "text", text: `ERROR: ${error.message}` }], isError: true };
        }
      },
    ),
    tool(
      "workspace_list",
      "List a directory inside the repository (hidden/denied entries are omitted).",
      {
        path: z.string().optional().describe("repo-relative directory (default .)"),
        limit: z.number().int().min(1).max(200).optional(),
      },
      async ({ path: relative, limit }) => {
        try {
          const text = listWorkspace(relative || ".", { limit });
          record({ type: "tool", name: "workspace_list", path: relative || ".", chars: text.length });
          return { content: [{ type: "text", text }] };
        } catch (error) {
          return { content: [{ type: "text", text: `ERROR: ${error.message}` }], isError: true };
        }
      },
    ),
    tool(
      "workspace_search",
      "Literal substring search over text files inside the repository.",
      {
        query: z.string(),
        glob: z.string().optional().describe("simple glob, e.g. *.py or data/skills/*.json"),
        path: z.string().optional().describe("repo-relative directory to search (default .)"),
        max_results: z.number().int().min(1).max(80).optional(),
      },
      async ({ query: needle, glob, path: root, max_results }) => {
        try {
          const text = searchWorkspace(needle, { glob, path: root, maxResults: max_results });
          record({ type: "tool", name: "workspace_search", query: needle, chars: text.length });
          return { content: [{ type: "text", text }] };
        } catch (error) {
          return { content: [{ type: "text", text: `ERROR: ${error.message}` }], isError: true };
        }
      },
    ),
    tool(
      "gitcg_run",
      "Run one allowlisted scripted-policy gitcg command. args is the argv after the python executable, e.g. ['-m','npc.eval','--stages','lan','--deck','superconduct_aggro','--seeds','1','--policy','expert:superconduct_aggro','--workers','1','--raw','data/qoder/workspace/probe.jsonl'].",
      {
        args: z.array(z.string()).min(2).max(40),
        timeout_s: z.number().int().min(10).max(600).optional(),
      },
      async ({ args, timeout_s }) => {
        try {
          const result = await runGitcg(args, { timeoutSeconds: timeout_s });
          record({
            type: "tool",
            name: "gitcg_run",
            args,
            exit: result.exit,
            seconds: result.seconds,
          });
          return {
            content: [
              {
                type: "text",
                text: JSON.stringify({
                  command: ["python", ...args],
                  exit: result.exit,
                  seconds: result.seconds,
                  stdout: result.stdout,
                  stderr: result.stderr,
                }),
              },
            ],
          };
        } catch (error) {
          return { content: [{ type: "text", text: `ERROR: ${error.message}` }], isError: true };
        }
      },
    ),
    tool(
      "write_proposal",
      "Write the final proposal JSON under the run's proposal directory (the only write path).",
      { proposal: z.record(z.string(), z.any()) },
      async ({ proposal }) => {
        try {
          const raw = JSON.stringify(proposal, null, 2);
          if (Buffer.byteLength(raw) > 256 * 1024) throw new Error("proposal too large");
          const target = path.join(out.absolute, "proposal.json");
          fs.writeFileSync(target, `${raw}\n`, "utf8");
          record({ type: "tool", name: "write_proposal", bytes: Buffer.byteLength(raw) });
          return { content: [{ type: "text", text: `wrote ${path.relative(REPO, target)}` }] };
        } catch (error) {
          return { content: [{ type: "text", text: `ERROR: ${error.message}` }], isError: true };
        }
      },
    ),
  ],
});

function cleanEnv() {
  const env = { ...process.env };
  for (const key of Object.keys(env)) {
    if (key.startsWith("QODER") || key.startsWith("GITCG_LLM") || key.startsWith("DEEPSEEK") || key.startsWith("OPENAI") || key === "SKKEY") {
      delete env[key];
    }
  }
  return env;
}

const daemon = await startDaemon({
  pathToQoderCLIExecutable: CLI_BIN,
  auth: accessToken(pat),
  launchMode: "process",
  env: cleanEnv(),
  stderr: (data) => {
    const line = String(data).trim();
    if (line) record({ type: "cli_stderr", line: line.slice(0, 400) });
  },
});

const controller = new AbortController();
const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
let finalMessage = null;
let lastText = "";
let started = Date.now();
try {
  const stream = query({
    prompt: USER,
    options: {
      daemon,
      model: MODEL,
      systemPrompt: SYSTEM,
      extraArgs: { "reasoning-effort": EFFORT },
      maxTurns: MAX_TURNS,
      persistSession: false,
      tools: [],
      settingSources: [],
      cwd: REPO,
      mcpServers: { gitcg: server },
      allowedTools: [
        "mcp__gitcg__workspace_read",
        "mcp__gitcg__workspace_list",
        "mcp__gitcg__workspace_search",
        "mcp__gitcg__gitcg_run",
        "mcp__gitcg__write_proposal",
        "mcp_call",
        "mcp_list",
        "mcp_get",
      ],
      disallowedTools: [
        "Bash",
        "Read",
        "Write",
        "Edit",
        "MultiEdit",
        "Glob",
        "Grep",
        "WebFetch",
        "WebSearch",
        "Task",
        "NotebookEdit",
        "TodoWrite",
        "Skill",
        "AskUserQuestion",
        "Sleep",
      ],
      permissionMode: "default",
      abortController: controller,
      includePartialMessages: false,
    },
  });
  for await (const message of stream) {
    if (message.type === "assistant") {
      const parts = (message.message?.content ?? []).filter(Boolean);
      for (const part of parts) {
        if (part.type === "text" && part.text.trim()) {
          lastText = part.text;
          record({ type: "assistant", text: part.text.slice(0, 20_000) });
        } else if (part.type === "tool_use") {
          record({ type: "tool_use", name: part.name, input: part.input });
        }
      }
    } else if (message.type === "user") {
      const parts = (message.message?.content ?? []).filter(Boolean);
      for (const part of parts) {
        if (part.type === "tool_result") {
          record({
            type: "tool_result",
            is_error: Boolean(part.is_error),
            chars: JSON.stringify(part.content ?? "").length,
          });
        }
      }
    } else if (message.type === "result") {
      finalMessage = message;
      if (typeof message.result === "string" && message.result.trim()) lastText = message.result;
      record({
        type: "result",
        subtype: message.subtype,
        is_error: message.is_error,
        result: String(message.result ?? "").slice(0, 40_000),
        total_credits: message.total_credits,
        stop_reason: message.stop_reason,
        num_turns: message.num_turns,
      });
    } else if (message.type === "system") {
      record({ type: "system", subtype: message.subtype, session_id: message.session_id });
    }
  }
} catch (error) {
  record({ type: "error", error: String(error?.message || error).slice(0, 1000) });
} finally {
  clearTimeout(timer);
}

const seconds = ((Date.now() - started) / 1000).toFixed(2);
const credits =
  Number(finalMessage?.total_credits || 0) ||
  Object.values(finalMessage?.modelUsage || {}).reduce(
    (sum, item) => sum + Number(item?.credits || 0),
    0,
  );

fs.writeFileSync(
  path.join(out.absolute, "result.json"),
  `${JSON.stringify(
    {
      bundle: bundle.relative,
      model: MODEL,
      seconds: Number(seconds),
      credits: Number(credits.toFixed(9)),
      num_turns: finalMessage?.num_turns ?? null,
      subtype: finalMessage?.subtype ?? null,
      is_error: finalMessage?.is_error ?? null,
      stop_reason: finalMessage?.stop_reason ?? null,
      result: lastText,
    },
    null,
    2,
  )}\n`,
  "utf8",
);
transcript.end();
await shutdownDaemon();
console.log(
  JSON.stringify({
    out: path.relative(REPO, out.absolute),
    seconds: Number(seconds),
    credits: Number(credits.toFixed(9)),
    subtype: finalMessage?.subtype ?? null,
    is_error: finalMessage?.is_error ?? null,
  }),
);
if (finalMessage?.is_error || finalMessage?.subtype !== "success") process.exitCode = 1;
