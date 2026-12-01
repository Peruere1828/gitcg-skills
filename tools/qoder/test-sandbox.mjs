#!/usr/bin/env node
/**
 * Self-test for the workspace sandbox used by the Qoder evolution agent.
 * Runs one real scripted-policy game (no LLM) and checks the denials.
 */
import assert from "node:assert/strict";
import {
  listWorkspace,
  readWorkspaceFile,
  resolveInside,
  runGitcg,
  searchWorkspace,
} from "./sandbox.mjs";

const checks = [];
function ok(name, fn) {
  try {
    const value = fn();
    checks.push({ name, ok: true, value });
    console.log(`PASS ${name}${value ? `: ${value}` : ""}`);
  } catch (error) {
    checks.push({ name, ok: false, error: String(error.message || error) });
    console.log(`FAIL ${name}: ${error.message || error}`);
  }
}
function okAsync(name, fn) {
  return fn().then(
    (value) => {
      checks.push({ name, ok: true, value });
      console.log(`PASS ${name}`);
    },
    (error) => {
      checks.push({ name, ok: false, error: String(error.message || error) });
      console.log(`FAIL ${name}: ${error.message || error}`);
    },
  );
}
async function rejects(name, fn) {
  try {
    await fn();
    checks.push({ name, ok: false, error: "expected rejection" });
    console.log(`FAIL ${name}: expected rejection`);
  } catch (error) {
    checks.push({ name, ok: true, error: String(error.message || error) });
    console.log(`PASS ${name}: ${error.message || error}`);
  }
}

ok("read library", () => {
  const text = readWorkspaceFile("data/skills/dyn_v4/library.json", { offset: 0, limit: 3 });
  assert.match(text, /library_version/);
  return `${text.split("\n").length} lines`;
});
ok("list repo", () => {
  const text = listWorkspace(".", { limit: 8 });
  assert.match(text, /"entries"/);
  return "entries";
});
ok("search bundle", () => {
  const text = searchWorkspace("defeated_less_than", {
    path: "data/qoder/bundles",
    maxResults: 3,
  });
  assert.match(text, /defeated_less_than/);
  return "match";
});
ok("reject .secrets", () => {
  assert.throws(() => readWorkspaceFile(".secrets/qoder_pat"), /blocked|escapes/);
  return "denied";
});
ok("reject .env", () => {
  assert.throws(() => readWorkspaceFile(".env"), /blocked|does not exist/);
  return "denied";
});
ok("reject parent escape", () => {
  assert.throws(() => readWorkspaceFile("../key.txt"), /escapes|blocked|does not exist/);
  return "denied";
});
ok("reject write outside workspace", () => {
  assert.throws(() => resolveInside("/tmp/opencode/outside.json"), /escapes/);
  return "denied";
});

await rejects("reject llm policy", () =>
  runGitcg([
    "-m", "npc.eval",
    "--stages", "timmie",
    "--deck", "superconduct_aggro",
    "--seeds", "11",
    "--policy", "llm:dynamic",
    "--workers", "1",
  ]),
);
await rejects("reject raw outside workspace", () =>
  runGitcg([
    "-m", "npc.eval",
    "--stages", "timmie",
    "--deck", "superconduct_aggro",
    "--seeds", "11",
    "--policy", "expert:superconduct_aggro",
    "--workers", "1",
    "--raw", "data/runs/outside.jsonl",
  ]),
);
await rejects("reject too many workers", () =>
  runGitcg([
    "-m", "npc.eval",
    "--stages", "timmie",
    "--deck", "superconduct_aggro",
    "--seeds", "11",
    "--policy", "expert:superconduct_aggro",
    "--workers", "9",
  ]),
);

const result = await runGitcg(
  [
    "-m", "npc.eval",
    "--stages", "timmie",
    "--deck", "superconduct_aggro",
    "--seeds", "11",
    "--policy", "expert:superconduct_aggro",
    "--workers", "1",
    "--raw", "data/qoder/workspace/sandbox_selftest.jsonl",
  ],
  { timeoutSeconds: 240 },
);
checks.push({ name: "run npc.eval", ok: result.exit === 0, value: result });
console.log(
  `${result.exit === 0 ? "PASS" : "FAIL"} run npc.eval: exit=${result.exit} seconds=${result.seconds}`,
);
if (result.exit !== 0) {
  console.log(result.stderr.slice(-1000));
}

const failed = checks.filter((check) => !check.ok);
console.log(JSON.stringify({ checks: checks.length, failed: failed.length }));
process.exit(failed.length ? 1 : 0);
