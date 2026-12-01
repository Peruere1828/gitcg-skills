#!/usr/bin/env node
/**
 * OpenAI-compatible localhost bridge over the Qoder Agent SDK daemon.
 *
 * One daemon process serves many independent queries. Every request gets its
 * own system prompt, maxTurns=1, persistSession=false and no built-in tools,
 * which is exactly the in-game decision shape: short, stateless, one system
 * prompt per call.
 *
 * The bridge is single-user and binds to 127.0.0.1 only. It is not a relay:
 * it shells the official SDK/CLI with the account's own PAT. Do not expose it
 * to other machines or users.
 *
 * Usage:
 *   node tools/qoder/bridge.mjs --port 8791 --model DeepSeek-Flash
 *
 * The PAT is read from .secrets/qoder_pat (gitignored) or QODER_PAT_FILE.
 * It is never logged and never put into the daemon's environment.
 */
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  accessToken,
  query,
  shutdownDaemon,
  startDaemon,
} from "@qoder-ai/qoder-agent-sdk";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "../..");

function arg(name, fallback) {
  const index = process.argv.indexOf(`--${name}`);
  if (index >= 0 && process.argv[index + 1] !== undefined) return process.argv[index + 1];
  return fallback;
}

const HOST = arg("host", process.env.QODER_BRIDGE_HOST || "127.0.0.1");
const PORT = Number(arg("port", process.env.QODER_BRIDGE_PORT || 8791));
const MODEL = arg("model", process.env.QODER_MODEL || "DeepSeek-Flash");
const CONCURRENCY = Math.max(
  1,
  Number(arg("concurrency", process.env.QODER_BRIDGE_CONCURRENCY || 8)),
);
const TIMEOUT_MS = Math.max(
  10_000,
  Number(arg("timeout", process.env.QODER_BRIDGE_TIMEOUT_MS || 180_000)),
);
// Qoder's default effort is high/max; in-game decisions are short, so low is
// both faster and cheaper. Extraction can still request high per call.
const DEFAULT_EFFORT = arg("effort", process.env.QODER_BRIDGE_EFFORT || "none");
const MAX_BODY = 4 * 1024 * 1024;
const PAT_FILE = arg(
  "pat-file",
  process.env.QODER_PAT_FILE || path.join(repo, ".secrets/qoder_pat"),
);
const CLI_BIN = arg(
  "cli",
  process.env.QODER_CLI_BIN || path.join(here, "node_modules/.bin/qoderclicn"),
);
const WORKDIR = arg(
  "workdir",
  process.env.QODER_WORKDIR || path.join(repo, "data/qoder/tmp"),
);
const PROVIDER = "qoder_sdk";
let SECRET = "";

function redact(text) {
  const value = String(text ?? "");
  return SECRET ? value.split(SECRET).join("pt-***") : value;
}

function log(event, fields = {}) {
  const record = { ts: new Date().toISOString(), event, ...fields };
  process.stderr.write(`${redact(JSON.stringify(record))}\n`);
}

function number(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function readPat() {
  const value = fs.readFileSync(PAT_FILE, "utf8").trim();
  if (!value) throw new Error(`empty PAT file: ${PAT_FILE}`);
  return value;
}

function textOf(content) {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) {
    return content
      .map((part) => (part && typeof part.text === "string" ? part.text : ""))
      .join("");
  }
  if (content && typeof content === "object") return JSON.stringify(content);
  return "";
}

function splitMessages(messages) {
  if (!Array.isArray(messages)) throw new Error("messages must be an array");
  const systems = [];
  const users = [];
  for (const message of messages) {
    if (!message || typeof message !== "object") continue;
    const text = textOf(message.content);
    if (message.role === "system") systems.push(text);
    else if (message.role === "user") users.push(text);
  }
  if (!users.length) throw new Error("messages must contain at least one user message");
  return { system: systems.join("\n\n").trim(), user: users[users.length - 1] };
}

function mapFinishReason(reason) {
  switch (reason) {
    case "end_turn":
    case "stop":
      return "stop";
    case "max_tokens":
    case "length":
      return "length";
    case "refusal":
      return "content_filter";
    case "tool_use":
      return "tool_calls";
    default:
      return reason || "stop";
  }
}

function creditsOf(message) {
  if (!message || typeof message !== "object") return 0;
  const direct = number(message.total_credits);
  if (direct) return direct;
  const usage = message.usage && typeof message.usage === "object" ? message.usage : {};
  const fromUsage = number(usage.credits ?? usage.total_credits);
  if (fromUsage) return fromUsage;
  let total = 0;
  for (const value of Object.values(message.modelUsage || {})) {
    if (value && typeof value === "object") total += number(value.credits);
  }
  return total;
}

class Semaphore {
  constructor(limit) {
    this.limit = limit;
    this.active = 0;
    this.queue = [];
  }

  async acquire() {
    if (this.active < this.limit) {
      this.active += 1;
      return;
    }
    await new Promise((resolve) => this.queue.push(resolve));
    this.active += 1;
  }

  release() {
    this.active -= 1;
    const next = this.queue.shift();
    if (next) next();
  }
}

fs.mkdirSync(WORKDIR, { recursive: true });
const pat = readPat();
SECRET = pat;
const semaphore = new Semaphore(CONCURRENCY);
const stats = {
  started_at: new Date().toISOString(),
  calls: 0,
  errors: 0,
  credits: 0,
  seconds: 0,
  inflight: 0,
  queued: 0,
};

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
    if (line) log("cli_stderr", { line: line.slice(0, 400) });
  },
});
log("daemon_ready", { state: daemon.state, model: MODEL, concurrency: CONCURRENCY });

async function runQuery({ system, user, model, effort }) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  const started = Date.now();
  const wanted = !effort || effort === "off" ? DEFAULT_EFFORT : effort;
  const extraArgs = { "reasoning-effort": wanted };
  const options = {
    daemon,
    model,
    systemPrompt: system || undefined,
    maxTurns: 1,
    persistSession: false,
    tools: [],
    settingSources: [],
    cwd: WORKDIR,
    includePartialMessages: false,
    abortController: controller,
    disallowedTools: [
      "Bash", "Read", "Write", "Edit", "MultiEdit", "Glob", "Grep",
      "WebFetch", "WebSearch", "Task", "NotebookEdit", "Skill",
      "mcp_call", "mcp_get", "mcp_list",
    ],
  };
  if (Object.keys(extraArgs).length) options.extraArgs = extraArgs;

  let finalMessage = null;
  let lastText = "";
  let init = null;
  try {
    const stream = query({ prompt: user, options });
    for await (const message of stream) {
      if (message.type === "system" && message.subtype === "init") init = message;
      if (message.type === "assistant") {
        const text = (message.message?.content ?? [])
          .filter((part) => part && part.type === "text")
          .map((part) => part.text)
          .join("");
        if (text.trim()) lastText = text;
      }
      if (message.type === "result") {
        finalMessage = message;
        if (typeof message.result === "string" && message.result.trim()) {
          lastText = message.result;
        }
      }
    }
  } catch (error) {
    const seconds = (Date.now() - started) / 1000;
    return {
      ok: false,
      text: "",
      finish: "error",
      credits: 0,
      seconds,
      error: String(error?.message || error).slice(0, 500),
      init,
    };
  } finally {
    clearTimeout(timer);
  }

  const seconds = (Date.now() - started) / 1000;
  const credits = creditsOf(finalMessage);
  const subtype = finalMessage?.subtype;
  const isError = Boolean(finalMessage?.is_error) || (subtype && subtype !== "success");
  return {
    ok: !isError,
    text: lastText,
    finish: isError ? "error" : mapFinishReason(finalMessage?.stop_reason),
    credits,
    seconds,
    error: isError ? `qoder result subtype=${subtype} is_error=${finalMessage?.is_error}` : "",
    init,
    result: finalMessage,
  };
}

function sendJson(response, status, payload) {
  const raw = Buffer.from(JSON.stringify(payload), "utf8");
  response.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": raw.length,
  });
  response.end(raw);
}

function completionBody(result, model) {
  return {
    id: `chatcmpl-qoder-${Date.now()}`,
    object: "chat.completion",
    created: Math.floor(Date.now() / 1000),
    model,
    provider: PROVIDER,
    choices: [
      {
        index: 0,
        message: { role: "assistant", content: result.text || "" },
        finish_reason: result.finish,
      },
    ],
    usage: {
      prompt_tokens: 0,
      completion_tokens: 0,
      total_tokens: 0,
      credits: Number(result.credits.toFixed(9)),
      total_credits: Number(result.credits.toFixed(9)),
      calls: 1,
    },
    qoder: {
      seconds: Number(result.seconds.toFixed(3)),
      session_id: result.init?.session_id || null,
      stop_reason: result.result?.stop_reason || null,
      error: result.error || null,
    },
  };
}

async function handleCompletion(body) {
  const { system, user } = splitMessages(body.messages);
  const model = body.model || MODEL;
  const effort = body.reasoning_effort || body.reasoning?.effort || "";
  await semaphore.acquire();
  stats.inflight += 1;
  try {
    const result = await runQuery({ system, user, model, effort });
    stats.calls += 1;
    stats.credits += result.credits;
    stats.seconds += result.seconds;
    if (!result.ok || !result.text.trim()) stats.errors += 1;
    log("completion", {
      model,
      system_chars: system.length,
      user_chars: user.length,
      seconds: Number(result.seconds.toFixed(3)),
      credits: Number(result.credits.toFixed(9)),
      finish: result.finish,
      error: result.error,
    });
    return completionBody(result, model);
  } finally {
    stats.inflight -= 1;
    semaphore.release();
  }
}

const server = http.createServer((request, response) => {
  const url = new URL(request.url || "/", `http://${request.headers.host || "localhost"}`);
  if (request.method === "GET" && (url.pathname === "/health" || url.pathname === "/")) {
    return sendJson(response, 200, {
      status: daemon.state === "ready" ? "ok" : "degraded",
      provider: PROVIDER,
      model: MODEL,
      daemon: daemon.state,
      concurrency: CONCURRENCY,
      inflight: stats.inflight,
      queued: semaphore.queue.length,
      calls: stats.calls,
      errors: stats.errors,
      credits: Number(stats.credits.toFixed(9)),
      seconds: Number(stats.seconds.toFixed(3)),
      started_at: stats.started_at,
    });
  }
  if (request.method === "GET" && url.pathname === "/v1/models") {
    return sendJson(response, 200, {
      object: "list",
      data: [{ id: MODEL, object: "model", owned_by: "qoder" }],
    });
  }
  if (request.method !== "POST" || url.pathname !== "/v1/chat/completions") {
    return sendJson(response, 404, { error: { message: "not found", type: "not_found" } });
  }

  let size = 0;
  const chunks = [];
  request.on("data", (chunk) => {
    size += chunk.length;
    if (size > MAX_BODY) {
      request.destroy(new Error("request body too large"));
      return;
    }
    chunks.push(chunk);
  });
  request.on("end", async () => {
    let body;
    try {
      body = JSON.parse(Buffer.concat(chunks).toString("utf8"));
    } catch (error) {
      return sendJson(response, 400, {
        error: { message: `invalid JSON: ${error.message}`, type: "invalid_request_error" },
      });
    }
    if (daemon.state !== "ready") {
      return sendJson(response, 503, {
        error: { message: `qoder daemon state=${daemon.state}`, type: "daemon_unavailable" },
      });
    }
    try {
      const payload = await handleCompletion(body);
      return sendJson(response, 200, payload);
    } catch (error) {
      stats.errors += 1;
      log("request_error", { error: String(error?.message || error).slice(0, 500) });
      return sendJson(response, 200, {
        id: `chatcmpl-qoder-error-${Date.now()}`,
        object: "chat.completion",
        created: Math.floor(Date.now() / 1000),
        model: body.model || MODEL,
        provider: PROVIDER,
        choices: [
          {
            index: 0,
            message: { role: "assistant", content: "" },
            finish_reason: "error",
          },
        ],
        usage: { prompt_tokens: 0, completion_tokens: 0, total_tokens: 0, credits: 0, calls: 1 },
        qoder: { error: String(error?.message || error).slice(0, 500) },
      });
    }
  });
});

server.listen(PORT, HOST, () => {
  log("listening", { host: HOST, port: PORT, pid: process.pid });
});

async function stop(signal) {
  log("shutdown", { signal });
  server.close();
  try {
    await shutdownDaemon();
  } catch (error) {
    log("shutdown_error", { error: String(error?.message || error) });
  }
  process.exit(0);
}

process.on("SIGINT", () => stop("SIGINT"));
process.on("SIGTERM", () => stop("SIGTERM"));
