#!/usr/bin/env node
/**
 * Minimal probe: project-local global SDK + CN CLI + PAT.
 *
 * Prints only model names, timings and usage/credits. The PAT is read from
 * `.secrets/qoder_pat` (gitignored) and never logged.
 */
import fs from "node:fs";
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
const patFile = process.env.QODER_PAT_FILE || path.join(repo, ".secrets/qoder_pat");
const cli =
  process.env.QODER_CLI_BIN ||
  "/home/ubuntuaaa/projects/tmp/qoder-research/qoder-cli/node_modules/.bin/qoderclicn";

const pat = fs.readFileSync(patFile, "utf8").trim();
if (!pat) throw new Error(`empty PAT file: ${patFile}`);

const model = process.env.QODER_MODEL || "DeepSeek-Flash";
const t0 = Date.now();
const daemon = await startDaemon({
  pathToQoderCLIExecutable: cli,
  auth: accessToken(pat),
  launchMode: "process",
  stderr: (data) => {
    const line = String(data).trim();
    if (line) console.error(`[cli] ${line.slice(0, 300)}`);
  },
});
console.log(`[probe] daemon=${daemon.state} start=${Date.now() - t0}ms model=${model}`);

const t1 = Date.now();
const q = query({
  prompt: "21",
  options: {
    daemon,
    model,
    systemPrompt:
      '你是只输出 JSON 的助手。用户给 n，只输出 {"double": 2n}。',
    maxTurns: 1,
    persistSession: false,
    tools: [],
    settingSources: [],
    cwd: path.join(repo, "data/qoder/tmp"),
    includePartialMessages: false,
  },
});

let final = null;
for await (const msg of q) {
  if (msg.type === "result") final = msg;
  else if (msg.type === "system") {
    console.log(`[probe] system/${msg.subtype ?? "?"}`);
  } else if (msg.type === "assistant") {
    const text = (msg.message?.content ?? [])
      .filter((part) => part.type === "text")
      .map((part) => part.text)
      .join("");
    console.log(`[probe] assistant=${JSON.stringify(text).slice(0, 120)}`);
  }
}

const out = {
  seconds: ((Date.now() - t1) / 1000).toFixed(2),
  subtype: final?.subtype,
  is_error: final?.is_error,
  result: final?.result,
  num_turns: final?.num_turns,
  stop_reason: final?.stop_reason,
  usage: final?.usage,
  total_credits: final?.total_credits,
  total_cost_usd: final?.total_cost_usd,
  modelUsage: final?.modelUsage,
};
console.log(`[probe] result=${JSON.stringify(out)}`);
await shutdownDaemon();
