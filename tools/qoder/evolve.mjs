#!/usr/bin/env node
/**
 * Qoder self-evolution analyst, v2 (two phases).
 *
 * Phase 1 "explore": read raw games (list_games/read_row/read_trace/
 * board_at_step), optionally run one scripted experiment, and write a
 * validated diagnosis. Phase 2 "propose": turn that diagnosis into at most
 * three schema-validated stage_specific candidates. The two jobs no longer
 * share one prompt, and every candidate must cite real stage/seed/step
 * evidence.
 *
 * Built-in Bash/Read/Write/Edit/Web tools are disabled; the agent only sees the
 * in-process MCP tools. The PAT is used by the daemon, never passed to tools.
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
  runInspect,
  searchWorkspace,
} from "./sandbox.mjs";
import { formatIssues, loadRows, validateDiagnosis, validateProposal } from "./schema.mjs";
import { explorePrompt, proposePrompt } from "./prompts.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const readTraceSeeds = new Set();

function arg(name, fallback) {
  const index = process.argv.indexOf(`--${name}`);
  if (index >= 0 && process.argv[index + 1] !== undefined) return process.argv[index + 1];
  return fallback;
}
function has(name) {
  return process.argv.includes(`--${name}`);
}

const MODEL = arg("model", process.env.QODER_MODEL || "DeepSeek-Flash");
const EFFORT = arg("effort", process.env.QODER_EVOLVE_EFFORT || "high");
const CONTEXT_WINDOW = arg("context-window", process.env.QODER_CONTEXT_WINDOW || "400000");
if (Number(CONTEXT_WINDOW) < 400000) {
  throw new Error(`context window ${CONTEXT_WINDOW} is below the 400000-token minimum`);
}
const MAX_TURNS_EXPLORE = Math.max(1, Number(arg("max-turns", 24)));
const MAX_TURNS_PROPOSE = Math.max(1, Number(arg("propose-turns", 8)));
const TIMEOUT_MS = Math.max(60_000, Number(arg("timeout", process.env.QODER_EVOLVE_TIMEOUT_MS || 1_800_000)));
const PHASE = arg("phase", "all");
const PAT_FILE = arg("pat-file", process.env.QODER_PAT_FILE || path.join(REPO, ".secrets/qoder_pat"));
const CLI_BIN = arg("cli", process.env.QODER_CLI_BIN || path.join(here, "node_modules/.bin/qoderclicn"));
const TASK = arg("task", "");

const bundleArg = arg("bundle", "");
if (!bundleArg) {
  console.error("usage: node tools/qoder/evolve.mjs --bundle <json> [--rows <jsonl>] [--library <dir>] [--out <dir>]");
  process.exit(2);
}
const bundle = resolveInside(bundleArg);
if (!fs.existsSync(bundle.absolute)) throw new Error(`bundle not found: ${bundle.relative}`);
const bundleData = JSON.parse(fs.readFileSync(bundle.absolute, "utf8"));
const rowsPath = arg("rows", bundleData.rows_path || bundleData.source || "");
const libraryPath = arg("library", bundleData.library?.root || "data/skills/dyn_v4");
if (!rowsPath) throw new Error("--rows is required (bundle has no rows_path)");

const stamp = new Date().toISOString().replace(/[:.]/g, "-");
const out = resolveInside(arg("out", `data/qoder/proposals/${stamp}`));
fs.mkdirSync(out.absolute, { recursive: true });
const diagnosisPath = path.join(out.absolute, "diagnosis.json");
const proposalPath = path.join(out.absolute, "proposal.json");

const diagnosisArg = arg("diagnosis", "");
let diagnosis = null;
if (diagnosisArg) {
  const resolved = resolveInside(diagnosisArg);
  diagnosis = JSON.parse(fs.readFileSync(resolved.absolute, "utf8"));
} else if (fs.existsSync(diagnosisPath)) {
  diagnosis = JSON.parse(fs.readFileSync(diagnosisPath, "utf8"));
}

function cleanEnv() {
  const env = { ...process.env };
  for (const key of Object.keys(env)) {
    if (
      key.startsWith("QODER") ||
      key.startsWith("GITCG_LLM") ||
      key.startsWith("DEEPSEEK") ||
      key.startsWith("OPENAI") ||
      key === "SKKEY"
    ) {
      delete env[key];
    }
  }
  return env;
}

function recordTo(file, event) {
  try {
    fs.appendFileSync(file, `${JSON.stringify(event)}\n`);
  } catch {
    // transcript is diagnostic only
  }
}

function parseJsonObject(text) {
  const raw = String(text || "").trim();
  if (!raw) return null;
  const start = raw.indexOf("{");
  const end = raw.lastIndexOf("}");
  if (start < 0 || end <= start) return null;
  try {
    return JSON.parse(raw.slice(start, end + 1));
  } catch {
    return null;
  }
}

function inspectResult(result) {
  if (result.exit !== 0) {
    return {
      content: [{ type: "text", text: `inspect failed: ${result.stderr || result.stdout}` }],
      isError: true,
    };
  }
  return { content: [{ type: "text", text: result.stdout }] };
}

function commonTools() {
  return [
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
          return { content: [{ type: "text", text: readWorkspaceFile(relative, { offset, limit }) }] };
        } catch (error) {
          return { content: [{ type: "text", text: `ERROR: ${error.message}` }], isError: true };
        }
      },
    ),
    tool(
      "workspace_list",
      "List a directory inside the repository (denied entries omitted).",
      {
        path: z.string().optional(),
        limit: z.number().int().min(1).max(200).optional(),
      },
      async ({ path: relative, limit }) => {
        try {
          return { content: [{ type: "text", text: listWorkspace(relative || ".", { limit }) }] };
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
        glob: z.string().optional(),
        path: z.string().optional(),
        max_results: z.number().int().min(1).max(80).optional(),
      },
      async ({ query: needle, glob, path: root, max_results }) => {
        try {
          return {
            content: [
              {
                type: "text",
                text: searchWorkspace(needle, { glob, path: root, maxResults: max_results }),
              },
            ],
          };
        } catch (error) {
          return { content: [{ type: "text", text: `ERROR: ${error.message}` }], isError: true };
        }
      },
    ),
  ];
}

function inspectTools() {
  const rows = z.string().optional().describe(`JSONL rows path (default ${rowsPath})`);
  return [
    tool(
      "list_games",
      "List compact cases in a rows JSONL. Use it first to find failing games.",
      {
        rows_path: rows,
        stage: z.string().optional(),
        seed: z.number().int().positive().optional(),
        limit: z.number().int().min(1).max(80).optional(),
      },
      async ({ rows_path, stage, seed, limit }) => {
        if (rows_path && path.resolve(REPO, rows_path) !== path.resolve(REPO, rowsPath)) {
          return {
            content: [
              {
                type: "text",
                text: `ERROR: list_games is restricted to the training rows (${rowsPath}); validation/eval rows are withheld.`,
              },
            ],
            isError: true,
          };
        }
        const args = ["list", "--rows", rowsPath];
        if (stage) args.push("--stage", stage);
        if (seed) args.push("--seed", String(seed));
        if (limit) args.push("--limit", String(limit));
        return inspectResult(await runInspect(args));
      },
    ),
    tool(
      "read_row",
      "Read one game's metadata/objectives (no trace/views).",
      { rows_path: rows, stage: z.string(), seed: z.number().int().positive() },
      async ({ rows_path, stage, seed }) => {
        if (rows_path && path.resolve(REPO, rows_path) !== path.resolve(REPO, rowsPath)) {
          return {
            content: [
              {
                type: "text",
                text: `ERROR: read_row is restricted to the training rows (${rowsPath}); validation/eval rows are withheld.`,
              },
            ],
            isError: true,
          };
        }
        return inspectResult(
          await runInspect(["row", "--rows", rowsPath, "--stage", stage, "--seed", String(seed)]),
        );
      },
    ),
    tool(
      "read_trace",
      "Read the rendered replay lines of one game (paginated).",
      {
        rows_path: rows,
        stage: z.string(),
        seed: z.number().int().positive(),
        offset: z.number().int().min(0).optional(),
        limit: z.number().int().min(1).max(120).optional(),
      },
      async ({ rows_path, stage, seed, offset, limit }) => {
        if (rows_path && path.resolve(REPO, rows_path) !== path.resolve(REPO, rowsPath)) {
          return {
            content: [
              {
                type: "text",
                text: `ERROR: read_trace is restricted to the training rows (${rowsPath}); validation/eval traces are withheld.`,
              },
            ],
            isError: true,
          };
        }
        const args = [
          "trace", "--rows", rowsPath,
          "--stage", stage, "--seed", String(seed),
        ];
        if (offset !== undefined) args.push("--offset", String(offset));
        if (limit !== undefined) args.push("--limit", String(limit));
        const result = await runInspect(args);
        if (result.exit === 0) readTraceSeeds.add(`${stage}:${Number(seed)}`);
        return inspectResult(result);
      },
    ),
    tool(
      "board_at_step",
      "Exact stored board + legal actions at decision index step (0-based global index). Requires rows written with skillloop.run --trace-views.",
      {
        rows_path: rows,
        stage: z.string(),
        seed: z.number().int().positive(),
        step: z.number().int().min(0),
      },
      async ({ rows_path, stage, seed, step }) => {
        if (rows_path && path.resolve(REPO, rows_path) !== path.resolve(REPO, rowsPath)) {
          return {
            content: [
              {
                type: "text",
                text: `ERROR: board_at_step is restricted to the training rows (${rowsPath}); validation/eval boards are withheld.`,
              },
            ],
            isError: true,
          };
        }
        return inspectResult(
          await runInspect([
            "board", "--rows", rowsPath,
            "--stage", stage, "--seed", String(seed), "--step", String(step),
          ]),
        );
      },
    ),
  ];
}

function gitcgTool() {
  return tool(
    "gitcg_run",
    "Run one allowlisted scripted-policy gitcg command. args is the argv after python, e.g. ['-m','npc.eval','--stages','timmie','--deck','superconduct_aggro','--seeds','11','--policy','expert:superconduct_aggro','--workers','1','--raw','data/qoder/workspace/probe.jsonl'].",
    {
      args: z.array(z.string()).min(2).max(40),
      timeout_s: z.number().int().min(10).max(600).optional(),
    },
    async ({ args, timeout_s }) => {
      try {
        const result = await runGitcg(args, { timeoutSeconds: timeout_s });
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
  );
}

function writeDiagnosisTool() {
  return tool(
    "write_diagnosis",
    "Validate and write diagnosis.json. Requires read_trace for more than half of the traceable training cases.",
    { diagnosis: z.record(z.string(), z.any()) },
    async ({ diagnosis: value }) => {
      const traceable = [...loadRows(rowsPath).entries()]
        .filter(([, row]) => (row.trace?.length || row.decision_views?.length))
        .map(([key]) => key);
      const required = Math.floor(traceable.length / 2) + 1;
      const read = traceable.filter((key) => readTraceSeeds.has(key));
      if (traceable.length && read.length < required) {
        const missing = traceable.filter((key) => !readTraceSeeds.has(key));
        return {
          content: [
            {
              type: "text",
              text: `read_trace covered ${read.length}/${traceable.length}; need more than half (>=${required}). Unread: ${missing.join(", ")}.`,
            },
          ],
          isError: true,
        };
      }
      const checked = validateDiagnosis(value, { rowsPath });
      if (!checked.ok) {
        return {
          content: [{ type: "text", text: `diagnosis rejected: ${formatIssues(checked.issues)}` }],
          isError: true,
        };
      }
      fs.writeFileSync(diagnosisPath, `${JSON.stringify(checked.value, null, 2)}\n`, "utf8");
      return { content: [{ type: "text", text: `wrote ${path.relative(REPO, diagnosisPath)}` }] };
    },
  );
}

function writeProposalTool() {
  return tool(
    "write_proposal",
    "Validate and write proposal.json. Returns the exact issue list if the schema/evidence/replaces is invalid.",
    { proposal: z.record(z.string(), z.any()) },
    async ({ proposal: value }) => {
      const checked = validateProposal(value, { rowsPath, libraryPath });
      if (!checked.ok) {
        return {
          content: [{ type: "text", text: `proposal rejected: ${formatIssues(checked.issues)}` }],
          isError: true,
        };
      }
      fs.writeFileSync(proposalPath, `${JSON.stringify(checked.value, null, 2)}\n`, "utf8");
      return { content: [{ type: "text", text: `wrote ${path.relative(REPO, proposalPath)}` }] };
    },
  );
}

function builtinDisallow() {
  return [
    "Bash", "Read", "Write", "Edit", "MultiEdit", "Glob", "Grep",
    "WebFetch", "WebSearch", "Task", "NotebookEdit", "TodoWrite",
    "Skill", "AskUserQuestion", "Sleep", "mcp_get", "mcp_list",
  ];
}

const daemon = await startDaemon({
  pathToQoderCLIExecutable: CLI_BIN,
  auth: accessToken(fs.readFileSync(PAT_FILE, "utf8").trim()),
  launchMode: "process",
  env: cleanEnv(),
  stderr: (data) => {
    const line = String(data).trim();
    if (line) recordTo(path.join(out.absolute, "cli_stderr.log"), { line: line.slice(0, 500) });
  },
});

async function runPhase(phase, system, user, tools, maxTurns) {
  const server = createSdkMcpServer({ name: "gitcg", version: "2.0.0", tools });
  const transcript = path.join(out.absolute, `transcript.${phase}.jsonl`);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  const started = Date.now();
  let finalMessage = null;
  let lastText = "";
  const allowed = [
    "mcp_call",
    ...tools.map((item) => `mcp__gitcg__${item.name}`),
  ];
  try {
    const stream = query({
      prompt: user,
      options: {
        daemon,
        model: MODEL,
        systemPrompt: system,
        maxTurns,
        persistSession: false,
        tools: [],
        settingSources: [],
        cwd: REPO,
        mcpServers: { gitcg: server },
        allowedTools: allowed,
        disallowedTools: builtinDisallow(),
        permissionMode: "default",
        extraArgs: { "reasoning-effort": EFFORT, "context-window": CONTEXT_WINDOW },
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
            recordTo(transcript, { type: "assistant", text: part.text.slice(0, 30_000) });
          } else if (part.type === "tool_use") {
            recordTo(transcript, { type: "tool_use", name: part.name, input: part.input });
          }
        }
      } else if (message.type === "user") {
        for (const part of (message.message?.content ?? []).filter(Boolean)) {
          if (part.type === "tool_result") {
            recordTo(transcript, {
              type: "tool_result",
              is_error: Boolean(part.is_error),
              chars: JSON.stringify(part.content ?? "").length,
            });
          }
        }
      } else if (message.type === "result") {
        finalMessage = message;
        if (typeof message.result === "string" && message.result.trim()) lastText = message.result;
        recordTo(transcript, {
          type: "result",
          subtype: message.subtype,
          is_error: message.is_error,
          result: String(message.result ?? "").slice(0, 40_000),
          total_credits: message.total_credits,
          stop_reason: message.stop_reason,
          num_turns: message.num_turns,
        });
      } else if (message.type === "system") {
        recordTo(transcript, { type: "system", subtype: message.subtype });
      }
    }
  } catch (error) {
    recordTo(transcript, { type: "error", error: String(error?.message || error).slice(0, 1000) });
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
  return {
    seconds: Number(seconds),
    credits: Number(credits.toFixed(9)),
    num_turns: finalMessage?.num_turns ?? null,
    subtype: finalMessage?.subtype ?? null,
    is_error: finalMessage?.is_error ?? null,
    text: lastText,
  };
}

const bundlePath = bundle.relative;
const perStage = Object.fromEntries(
  Object.entries(bundleData.per_stage || {}).map(([stage, item]) => [
    stage,
    {
      n: item.n,
      three_star: item.three_star,
      rate: item.three_star_rate,
      failures: item.objective_failures,
      example_seeds: item.example_seeds,
    },
  ]),
);
const libraryIndex = (bundleData.library?.skills || []).map((skill) => ({
  id: skill.skill_id,
  layer: skill.layer,
  stages: skill.stages || [],
  skill_name: skill.skill_name,
  description: skill.description,
}));
const stageObjectives = bundleData.stage_objectives || Object.fromEntries(
  Object.entries(bundleData.per_stage || {}).map(([stage, item]) => [
    stage,
    Object.keys(item.objective_n || {}).map((type) => ({ type, text: "" })),
  ]),
);
const sharedContext = {
  validationSummary: bundleData.validation?.per_stage || {},
  validationCount: bundleData.validation?.n_cases || 0,
  validationAccepted: bundleData.validation?.accepted ?? null,
  skillHistory: bundleData.skill_history || [],
  contextWindow: bundleData.context_window || Number(CONTEXT_WINDOW),
  gameRules: bundleData.game_rules || "",
  deckFacts: bundleData.deck_facts || {},
  specialRulesText: bundleData.special_rules_text || {},
  stageDecks: bundleData.stage_decks || {},
  specialRules: bundleData.special_rules || {},
  perStage,
  cases: bundleData.cases || [],
  stageObjectives,
  libraryIndex,
};
const explore = explorePrompt({
  bundlePath,
  rowsPath,
  viewsAvailable: Boolean(bundleData.views_available),
  ...sharedContext,
  task: TASK,
});

if (has("dry-run")) {
  const placeholder = {
    summary: "dry-run placeholder",
    stage_findings: [],
    experiments: [],
    open_questions: [],
  };
  const propose = proposePrompt({
    rowsPath,
    libraryPath,
    diagnosis: diagnosis || placeholder,
    ...sharedContext,
  });
  console.log(JSON.stringify({ explore, propose, rowsPath, libraryPath, out: path.relative(REPO, out.absolute) }, null, 2));
  await shutdownDaemon();
  process.exit(0);
}

const summary = {
  bundle: bundlePath,
  rows: rowsPath,
  library: libraryPath,
  out: path.relative(REPO, out.absolute),
  context_window: Number(CONTEXT_WINDOW),
  validation_outcomes: bundleData.validation?.n_cases || 0,
  validation_accepted: bundleData.validation?.accepted ?? null,
  skill_history_versions: (bundleData.skill_history || []).length,
  phases: {},
};

if (PHASE === "explore" || PHASE === "all") {
  const result = await runPhase(
    "explore",
    explore.system,
    explore.user,
    [...inspectTools(), writeDiagnosisTool()],
    MAX_TURNS_EXPLORE,
  );
  summary.phases.explore = result;
  if (!fs.existsSync(diagnosisPath)) {
    const parsed = parseJsonObject(result.text);
    if (parsed) {
      const checked = validateDiagnosis(parsed, { rowsPath });
      if (checked.ok) {
        fs.writeFileSync(diagnosisPath, `${JSON.stringify(checked.value, null, 2)}\n`, "utf8");
        diagnosis = checked.value;
      }
    }
  } else {
    diagnosis = JSON.parse(fs.readFileSync(diagnosisPath, "utf8"));
  }
  if (!diagnosis) {
    console.error("[qoder-evolve] phase explore produced no valid diagnosis");
    await shutdownDaemon();
    process.exit(1);
  }
}

if (PHASE === "propose" || PHASE === "all") {
  if (!diagnosis) {
    console.error("[qoder-evolve] phase propose needs --diagnosis or an existing diagnosis.json");
    await shutdownDaemon();
    process.exit(2);
  }
  const propose = proposePrompt({
    rowsPath,
    libraryPath,
    diagnosis,
    ...sharedContext,
  });
  const result = await runPhase(
    "propose",
    propose.system,
    propose.user,
    [commonTools()[0], writeProposalTool()],
    MAX_TURNS_PROPOSE,
  );
  summary.phases.propose = result;
  if (!fs.existsSync(proposalPath)) {
    const parsed = parseJsonObject(result.text);
    if (parsed) {
      const checked = validateProposal(parsed, { rowsPath, libraryPath });
      if (checked.ok) {
        fs.writeFileSync(proposalPath, `${JSON.stringify(checked.value, null, 2)}\n`, "utf8");
      }
    }
  }
  if (!fs.existsSync(proposalPath)) {
    console.error("[qoder-evolve] phase propose produced no valid proposal");
    await shutdownDaemon();
    process.exit(1);
  }
  const checked = validateProposal(
    JSON.parse(fs.readFileSync(proposalPath, "utf8")),
    { rowsPath, libraryPath },
  );
  summary.validation = { ok: checked.ok, issues: checked.issues };
  if (!checked.ok) {
    console.error(`[qoder-evolve] final proposal invalid: ${formatIssues(checked.issues)}`);
    fs.writeFileSync(path.join(out.absolute, "result.json"), `${JSON.stringify(summary, null, 2)}\n`, "utf8");
    await shutdownDaemon();
    process.exit(1);
  }
}

fs.writeFileSync(path.join(out.absolute, "result.json"), `${JSON.stringify(summary, null, 2)}\n`, "utf8");
console.log(
  JSON.stringify({
    out: summary.out,
    explore: summary.phases.explore
      ? { seconds: summary.phases.explore.seconds, credits: summary.phases.explore.credits, subtype: summary.phases.explore.subtype }
      : null,
    propose: summary.phases.propose
      ? { seconds: summary.phases.propose.seconds, credits: summary.phases.propose.credits, subtype: summary.phases.propose.subtype }
      : null,
    validation: summary.validation || null,
  }),
);
await shutdownDaemon();
