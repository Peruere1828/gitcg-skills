/**
 * Workspace-only tools for the Qoder self-evolution agent.
 *
 * The agent never gets Bash/Read/Write. It can only call these functions, and
 * every path is resolved with realpath and rejected unless it stays inside the
 * repository and outside the secret/tool directories. `gitcg_run` is a fixed
 * allowlist of scripted-policy commands with no shell, no LLM provider and a
 * write directory under `data/qoder/workspace/`.
 */
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

export const REPO = path.resolve(
  process.env.GITCG_REPO || path.resolve(new URL(".", import.meta.url).pathname, "../.."),
);

const DENY_PREFIXES = [
  ".secrets",
  ".git",
  "node_modules",
  "tools/qoder/node_modules",
  "data/qoder/secrets",
  "data/gate",
  "data/pilot",
  "reports/raw",
];
const DENY_BASENAMES = new Set([".env"]);
const MAX_READ_BYTES = 256 * 1024;
const MAX_LIST_ENTRIES = 200;
const MAX_SEARCH_FILES = 4000;
const MAX_SEARCH_RESULTS = 80;
const MAX_SEARCH_FILE_BYTES = 2 * 1024 * 1024;
const MAX_OUTPUT_BYTES = 64 * 1024;

function normalizeRel(relative) {
  return String(relative || ".").replaceAll("\\", "/").replace(/^\.\//, "");
}

function isDenied(rel) {
  if (DENY_BASENAMES.has(path.posix.basename(rel))) return true;
  return DENY_PREFIXES.some(
    (prefix) => rel === prefix || rel.startsWith(`${prefix}/`),
  );
}

export function resolveInside(relative) {
  const requested = path.resolve(REPO, String(relative || "."));
  let resolved;
  try {
    resolved = fs.realpathSync(requested);
  } catch {
    // Walk up to the nearest existing ancestor, then re-append the missing tail
    // so a not-yet-created output directory can still be validated.
    const tail = [];
    let current = requested;
    while (!fs.existsSync(current)) {
      tail.unshift(path.basename(current));
      const parent = path.dirname(current);
      if (parent === current) break;
      current = parent;
    }
    resolved = path.join(fs.realpathSync(current), ...tail);
  }
  if (resolved !== REPO && !resolved.startsWith(`${REPO}${path.sep}`)) {
    throw new Error(`path escapes the workspace: ${relative}`);
  }
  const rel = normalizeRel(path.relative(REPO, resolved));
  if (isDenied(rel)) throw new Error(`path is blocked: ${rel}`);
  return { absolute: resolved, relative: rel };
}

export function readWorkspaceFile(relative, { offset = 0, limit = 0 } = {}) {
  const { absolute, relative: rel } = resolveInside(relative);
  const stat = fs.statSync(absolute);
  if (!stat.isFile()) throw new Error(`not a file: ${rel}`);
  const hardMax = 8 * 1024 * 1024;
  if (stat.size > hardMax) {
    throw new Error(`file is ${stat.size} bytes; the tool limit is ${hardMax}`);
  }
  if (stat.size > MAX_READ_BYTES && !(Number(limit) > 0)) {
    throw new Error(
      `file is ${stat.size} bytes; pass a line limit (e.g. {"path":"${rel}","offset":0,"limit":200})`,
    );
  }
  const text = fs.readFileSync(absolute, "utf8");
  if (text.includes("\u0000")) throw new Error(`binary file: ${rel}`);
  const lines = text.split(/\r?\n/);
  const start = Math.max(0, Number(offset) || 0);
  const end = limit > 0 ? Math.min(lines.length, start + Number(limit)) : lines.length;
  const body = lines.slice(start, end).join("\n");
  const suffix = end < lines.length ? `\n… (${lines.length - end} more lines)` : "";
  return `# ${rel} (${lines.length} lines)\n${body}${suffix}`;
}

export function listWorkspace(relative = ".", { limit = MAX_LIST_ENTRIES } = {}) {
  const { absolute, relative: rel } = resolveInside(relative);
  const stat = fs.statSync(absolute);
  if (!stat.isDirectory()) throw new Error(`not a directory: ${rel}`);
  const entries = fs
    .readdirSync(absolute, { withFileTypes: true })
    .map((entry) => {
      const child = normalizeRel(path.posix.join(rel, entry.name));
      if (isDenied(child)) return null;
      const info = fs.statSync(path.join(absolute, entry.name));
      return {
        name: entry.name,
        type: entry.isDirectory() ? "dir" : "file",
        bytes: entry.isDirectory() ? null : info.size,
      };
    })
    .filter(Boolean)
    .sort((a, b) => (a.type === b.type ? a.name.localeCompare(b.name) : a.type === "dir" ? -1 : 1));
  const cap = Math.min(MAX_LIST_ENTRIES, Math.max(1, Number(limit) || MAX_LIST_ENTRIES));
  return JSON.stringify(
    { path: rel, entries: entries.slice(0, cap), truncated: entries.length > cap },
    null,
    2,
  );
}

function walk(dir, out) {
  if (out.length >= MAX_SEARCH_FILES) return;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const absolute = path.join(dir, entry.name);
    const rel = normalizeRel(path.relative(REPO, absolute));
    if (isDenied(rel)) continue;
    if (entry.isDirectory()) {
      walk(absolute, out);
    } else if (entry.isFile()) {
      out.push({ absolute, rel });
    }
    if (out.length >= MAX_SEARCH_FILES) return;
  }
}

export function searchWorkspace(query, { glob = "", path: root = ".", maxResults = 30 } = {}) {
  const needle = String(query || "");
  if (!needle) throw new Error("query is required");
  const start = resolveInside(root).absolute;
  if (!fs.statSync(start).isDirectory()) throw new Error(`not a directory: ${root}`);
  const files = [];
  walk(start, files);
  const pattern = glob ? new RegExp(String(glob).replaceAll(".", "\\.").replaceAll("*", ".*")) : null;
  const results = [];
  for (const file of files) {
    if (pattern && !pattern.test(file.rel)) continue;
    const stat = fs.statSync(file.absolute);
    if (stat.size > MAX_SEARCH_FILE_BYTES) continue;
    let text;
    try {
      text = fs.readFileSync(file.absolute, "utf8");
    } catch {
      continue;
    }
    if (text.includes("\u0000")) continue;
    const lines = text.split(/\r?\n/);
    for (let index = 0; index < lines.length; index += 1) {
      const at = lines[index].indexOf(needle);
      if (at < 0) continue;
      results.push({
        path: file.rel,
        line: index + 1,
        text: lines[index].slice(Math.max(0, at - 120), at + 240),
      });
      if (results.length >= Math.min(MAX_SEARCH_RESULTS, Number(maxResults) || 30)) {
        return JSON.stringify({ query: needle, results, truncated: true }, null, 2);
      }
    }
  }
  return JSON.stringify({ query: needle, results, truncated: false }, null, 2);
}

function allowedPrefix(args) {
  if (args[0] !== "-m" || args.length < 2) return false;
  return ["npc.eval", "scripts.estimate_tau", "scripts.compare_eval_runs"].includes(args[1]);
}

function valueOf(args, flag) {
  const index = args.indexOf(flag);
  return index >= 0 ? args[index + 1] : undefined;
}

function validateEval(args) {
  const policy = valueOf(args, "--policy");
  if (!policy) throw new Error("npc.eval requires --policy");
  if (policy.startsWith("llm:") || policy === "contestant") {
    throw new Error("LLM policies are not allowed in the evolution sandbox");
  }
  if (!(policy.startsWith("expert:") || ["heuristic", "legal_random", "random"].includes(policy))) {
    throw new Error(`policy not allowed: ${policy}`);
  }
  const stages = valueOf(args, "--stages");
  if (!stages) throw new Error("npc.eval requires --stages");
  const stageList = stages.split(",").filter(Boolean);
  if (stageList.length > 2 || stageList.includes("all")) {
    throw new Error("experiments may use at most 2 explicit stages");
  }
  const seeds = valueOf(args, "--seeds");
  if (!seeds) throw new Error("npc.eval requires --seeds");
  const seedList = seeds.split(",").filter(Boolean);
  if (seedList.length > 4) throw new Error("experiments may use at most 4 seeds");
  for (const seed of seedList) {
    const value = Number(seed);
    if (!Number.isInteger(value) || value <= 0) throw new Error(`invalid seed: ${seed}`);
  }
  const workers = Number(valueOf(args, "--workers") || "1");
  if (workers > 8) throw new Error("at most 8 workers (machine capacity)");
  const raw = valueOf(args, "--raw");
  if (raw) {
    const { relative } = resolveInside(raw);
    if (!relative.startsWith("data/qoder/workspace/")) {
      throw new Error("--raw must stay under data/qoder/workspace/");
    }
  }
  const deck = valueOf(args, "--deck");
  if (!deck) throw new Error("npc.eval requires --deck (a deck slug from configs/stage_decks.json)");
}

function validate(args) {
  if (!Array.isArray(args) || !args.length) throw new Error("args must be a non-empty array");
  if (args.length > 40) throw new Error("too many arguments");
  for (const item of args) {
    if (typeof item !== "string" || /[\u0000\n\r]/.test(item)) {
      throw new Error("arguments must be single-line strings");
    }
  }
  if (!allowedPrefix(args)) {
    throw new Error(
      "only `python -m npc.eval`, `python -m scripts.estimate_tau` and " +
        "`python -m scripts.compare_eval_runs` are allowed",
    );
  }
  if (args[1] === "npc.eval") validateEval(args);
}

export async function runGitcg(args, { timeoutSeconds = 300 } = {}) {
  validate(args);
  const timeout = Math.min(600, Math.max(10, Number(timeoutSeconds) || 300));
  const python =
    process.env.GITCG_PY || "/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python";
  const workspace = path.join(REPO, "data/qoder/workspace");
  fs.mkdirSync(workspace, { recursive: true });
  const env = { ...process.env, PYTHONPATH: REPO, OMP_NUM_THREADS: "1" };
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
  const started = Date.now();
  return await new Promise((resolve) => {
    const child = spawn(python, args, {
      cwd: REPO,
      env,
      stdio: ["ignore", "pipe", "pipe"],
      shell: false,
    });
    let stdout = "";
    let stderr = "";
    let settled = false;
    const finish = (payload) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(payload);
    };
    const timer = setTimeout(() => {
      child.kill("SIGTERM");
      setTimeout(() => child.kill("SIGKILL"), 5_000).unref();
      finish({
        exit: null,
        seconds: Number(((Date.now() - started) / 1000).toFixed(2)),
        stdout: stdout.slice(-MAX_OUTPUT_BYTES),
        stderr: `${stderr.slice(-MAX_OUTPUT_BYTES)}\n[timeout after ${timeout}s]`,
      });
    }, timeout * 1000);
    child.stdout.on("data", (chunk) => {
      stdout += chunk.toString("utf8");
      if (stdout.length > MAX_OUTPUT_BYTES * 2) child.kill("SIGTERM");
    });
    child.stderr.on("data", (chunk) => {
      stderr += chunk.toString("utf8");
      if (stderr.length > MAX_OUTPUT_BYTES * 2) child.kill("SIGTERM");
    });
    child.on("error", (error) => {
      finish({ exit: null, seconds: 0, stdout: "", stderr: String(error?.message || error) });
    });
    child.on("close", (code) => {
      finish({
        exit: code,
        seconds: Number(((Date.now() - started) / 1000).toFixed(2)),
        stdout: stdout.slice(-MAX_OUTPUT_BYTES),
        stderr: stderr.slice(-MAX_OUTPUT_BYTES),
      });
    });
  });
}

export const SANDBOX_SUMMARY = {
  workspace: REPO,
  denied: [...DENY_PREFIXES, ...[...DENY_BASENAMES]],
  commands: ["python -m npc.eval", "python -m scripts.estimate_tau", "python -m scripts.compare_eval_runs"],
};

/**
 * Run the read-only JSON/board inspector. The subcommand and paths are checked
 * here and again in the Python script; no shell is involved.
 */
export async function runInspect(args, { timeoutSeconds = 60 } = {}) {
  if (!Array.isArray(args) || !args.length) throw new Error("inspect args are required");
  if (!["list", "row", "trace", "board"].includes(args[0])) {
    throw new Error(`inspect subcommand not allowed: ${args[0]}`);
  }
  for (const item of args) {
    if (typeof item !== "string" || /[\u0000\n\r]/.test(item)) {
      throw new Error("inspect arguments must be single-line strings");
    }
  }
  const python =
    process.env.GITCG_PY || "/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python";
  const env = { ...process.env, PYTHONPATH: REPO, OMP_NUM_THREADS: "1" };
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
  const timeout = Math.min(120, Math.max(5, Number(timeoutSeconds) || 60));
  return await new Promise((resolve) => {
    const child = spawn(python, ["-m", "scripts.qoder_inspect", ...args], {
      cwd: REPO,
      env,
      stdio: ["ignore", "pipe", "pipe"],
      shell: false,
    });
    let stdout = "";
    let stderr = "";
    let settled = false;
    const finish = (payload) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(payload);
    };
    const timer = setTimeout(() => {
      child.kill("SIGTERM");
      setTimeout(() => child.kill("SIGKILL"), 5_000).unref();
      finish({ exit: null, stdout: "", stderr: `[timeout after ${timeout}s]` });
    }, timeout * 1000);
    child.stdout.on("data", (chunk) => {
      stdout += chunk.toString("utf8");
      if (stdout.length > 512 * 1024) child.kill("SIGTERM");
    });
    child.stderr.on("data", (chunk) => {
      stderr += chunk.toString("utf8");
      if (stderr.length > 64 * 1024) child.kill("SIGTERM");
    });
    child.on("error", (error) => {
      finish({ exit: null, stdout: "", stderr: String(error?.message || error) });
    });
    child.on("close", (code) => {
      finish({
        exit: code,
        stdout: stdout.slice(-256 * 1024),
        stderr: stderr.slice(-16 * 1024),
      });
    });
  });
}
