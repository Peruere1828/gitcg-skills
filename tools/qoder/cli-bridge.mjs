#!/usr/bin/env node
/**
 * OpenAI-compatible localhost bridge over the official Qoder CN CLI.
 *
 * This is the CLI route: one `qoderclicn -p ... --max-turns 1 --tools ""`
 * process per request. It is slower than the SDK daemon (the CLI parses a
 * ~35 MB bundle on every start) but it is the simplest officially supported
 * path and is useful for extraction/self-evolution and as an SDK fallback.
 *
 * Single-user, 127.0.0.1 only. The PAT is read from .secrets/qoder_pat and is
 * passed to the child through QODERCN_PERSONAL_ACCESS_TOKEN; it is never
 * logged and never placed in the request/response.
 *
 * Usage:
 *   node tools/qoder/cli-bridge.mjs --port 8792 --model DeepSeek-Flash
 */
import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "../..");

function arg(name, fallback) {
  const index = process.argv.indexOf(`--${name}`);
  if (index >= 0 && process.argv[index + 1] !== undefined) return process.argv[index + 1];
  return fallback;
}

const HOST = arg("host", process.env.QODER_BRIDGE_HOST || "127.0.0.1");
const PORT = Number(arg("port", process.env.QODER_CLI_PORT || 8792));
const MODEL = arg("model", process.env.QODER_MODEL || "DeepSeek-Flash");
const CONCURRENCY = Math.max(
  1,
  Number(arg("concurrency", process.env.QODER_CLI_CONCURRENCY || 8)),
);
const TIMEOUT_MS = Math.max(
  10_000,
  Number(arg("timeout", process.env.QODER_CLI_TIMEOUT_MS || 300_000)),
);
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
const PROVIDER = "qoder_cli";
let SECRET = "";

function redact(text) {
  const value = String(text ?? "");
  return SECRET ? value.split(SECRET).join("pt-***") : value;
}

function log(event, fields = {}) {
  process.stderr.write(
    `${redact(JSON.stringify({ ts: new Date().toISOString(), event, ...fields }))}\n`,
  );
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

function parseCliJson(stdout) {
  const text = String(stdout || "").trim();
  if (!text) throw new Error("Qoder CLI returned empty output");
  try {
    return JSON.parse(text);
  } catch {
    const lines = text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
    for (let index = lines.length - 1; index >= 0; index -= 1) {
      if (!lines[index].startsWith("{")) continue;
      try {
        return JSON.parse(lines[index]);
      } catch {
        // keep looking
      }
    }
  }
  throw new Error(`could not parse Qoder CLI JSON: ${text.slice(0, 300)}`);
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
    default:
      return reason || "stop";
  }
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
};

function runCli({ system, user, model, effort }) {
  return new Promise((resolve) => {
    const started = Date.now();
    const args = [
      "-p",
      user,
      "--output-format",
      "json",
      "--max-turns",
      "1",
      "--tools",
      "",
      "--no-session-persistence",
      "--model",
      model,
    ];
    if (system) args.push("--system-prompt", system);
    if (effort && effort !== "none" && effort !== "off") {
      args.push("--reasoning-effort", effort);
    }
    const env = { ...process.env, QODERCN_PERSONAL_ACCESS_TOKEN: pat };
    for (const key of Object.keys(env)) {
      if (key === "QODER_PERSONAL_ACCESS_TOKEN" || key.startsWith("GITCG_LLM") || key.startsWith("DEEPSEEK") || key.startsWith("OPENAI") || key === "SKKEY") {
        delete env[key];
      }
    }
    const child = spawn(CLI_BIN, args, {
      cwd: WORKDIR,
      env,
      stdio: ["ignore", "pipe", "pipe"],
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
        ok: false,
        text: "",
        finish: "error",
        credits: 0,
        seconds: (Date.now() - started) / 1000,
        error: `timeout after ${TIMEOUT_MS} ms`,
      });
    }, TIMEOUT_MS);
    child.stdout.on("data", (chunk) => {
      stdout += chunk.toString("utf8");
      if (stdout.length > 8 * 1024 * 1024) child.kill("SIGTERM");
    });
    child.stderr.on("data", (chunk) => {
      stderr += chunk.toString("utf8");
      if (stderr.length > 8 * 1024 * 1024) child.kill("SIGTERM");
    });
    child.on("error", (error) => {
      finish({
        ok: false,
        text: "",
        finish: "error",
        credits: 0,
        seconds: (Date.now() - started) / 1000,
        error: String(error?.message || error).slice(0, 500),
      });
    });
    child.on("close", (code) => {
      if (settled) return;
      const seconds = (Date.now() - started) / 1000;
      try {
        const body = parseCliJson(stdout);
        const credits = Number(body.total_credits || 0);
        const isError = Boolean(body.is_error) || body.subtype !== "success";
        finish({
          ok: !isError && code === 0,
          text: typeof body.result === "string" ? body.result : "",
          finish: isError ? "error" : mapFinishReason(body.stop_reason),
          credits: Number.isFinite(credits) ? credits : 0,
          seconds,
          error: isError
            ? `cli subtype=${body.subtype} is_error=${body.is_error} code=${code}`
            : code === 0
              ? ""
              : `cli exit ${code}: ${stderr.trim().slice(0, 300)}`,
        });
      } catch (error) {
        finish({
          ok: false,
          text: "",
          finish: "error",
          credits: 0,
          seconds,
          error: `${String(error?.message || error).slice(0, 400)} (exit ${code})`,
        });
      }
    });
  });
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
    id: `chatcmpl-qoder-cli-${Date.now()}`,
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
    qoder: { seconds: Number(result.seconds.toFixed(3)), error: result.error || null },
  };
}

const server = http.createServer((request, response) => {
  const url = new URL(request.url || "/", `http://${request.headers.host || "localhost"}`);
  if (request.method === "GET" && (url.pathname === "/health" || url.pathname === "/")) {
    return sendJson(response, 200, {
      status: "ok",
      provider: PROVIDER,
      model: MODEL,
      cli: CLI_BIN,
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
    try {
      const { system, user } = splitMessages(body.messages);
      const model = body.model || MODEL;
      const effort = body.reasoning_effort || body.reasoning?.effort || "";
      await semaphore.acquire();
      stats.inflight += 1;
      let result;
      try {
        result = await runCli({ system, user, model, effort });
      } finally {
        stats.inflight -= 1;
        semaphore.release();
      }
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
      return sendJson(response, 200, completionBody(result, model));
    } catch (error) {
      stats.errors += 1;
      log("request_error", { error: String(error?.message || error).slice(0, 500) });
      return sendJson(response, 200, {
        id: `chatcmpl-qoder-cli-error-${Date.now()}`,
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
  log("listening", { host: HOST, port: PORT, pid: process.pid, cli: CLI_BIN });
});

function stop(signal) {
  log("shutdown", { signal });
  server.close();
  process.exit(0);
}
process.on("SIGINT", () => stop("SIGINT"));
process.on("SIGTERM", () => stop("SIGTERM"));
