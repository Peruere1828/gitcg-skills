#!/usr/bin/env node
/**
 * Unit test for the proposal/diagnosis schema. Builds a tiny synthetic run and
 * library under data/qoder/ (gitignored), then checks the exact failure modes
 * seen in failures/008: duplicate ids, >300 chars, bad replaces, bad quote.
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { REPO } from "./sandbox.mjs";
import { MAX_DESCRIPTION_CHARS, validateDiagnosis, validateProposal } from "./schema.mjs";

const root = fs.mkdtempSync(path.join(REPO, "data/qoder/schema-test-"));
const rows = path.join(root, "rows.jsonl");
const library = path.join(root, "library");
fs.mkdirSync(library, { recursive: true });

const view = {
  phase: "action",
  round_number: 1,
  current_turn: 0,
  winner: 0,
  players: [
    {
      active_character_id: 1,
      characters: [
        {
          id: 1,
          definition_id: 1403,
          health: 7,
          max_health: 10,
          energy: 2,
          max_energy: 3,
          aura: 0,
          is_active: true,
          defeated: false,
          entities: [],
        },
      ],
      hand_cards: [],
      pile_cards: [],
      supports: [],
      summons: [],
      combat_statuses: [],
      dice: [8, 4],
      declared_end: false,
    },
    {
      active_character_id: 2,
      characters: [],
      hand_cards: [],
      pile_cards: [],
      supports: [],
      summons: [],
      combat_statuses: [],
      dice: [],
      declared_end: false,
    },
  ],
};
const row = {
  stage: "timmie",
  seed: 12,
  three_star: false,
  stars: 2,
  objectives: { win: true, defeated_less_than: false },
  trace: ["R1 P0 技能 星斗归位", "R2 P0 技能 天街巡游"],
  decision_views: [view],
  decision_meta: [
    {
      player: 0,
      seat_step_index: 1,
      request_type: "action",
      chosen: "use_skill:0:1",
      legal: ["use_skill:0:1", "declare_end:7:none"],
      used_dice: [4],
      decider: "llm",
    },
  ],
};
fs.writeFileSync(rows, `${JSON.stringify(row)}\n`);
fs.writeFileSync(
  path.join(library, "library.json"),
  JSON.stringify({
    library_version: 6,
    skills: [
      {
        skill_id: "timmie_old",
        layer: "stage_specific",
        skill_name: "old",
        description: "old skill",
        conditions: { stages: ["timmie"] },
      },
      {
        skill_id: "chefmao_old",
        layer: "stage_specific",
        skill_name: "old chefmao",
        description: "old chefmao skill",
        conditions: { stages: ["chefmao"] },
      },
    ],
  }),
);

const evidence = [
  {
    stage: "timmie",
    seed: 12,
    step: 0,
    quote: "use_skill:0:1",
    observation: "The agent used the skill at this decision.",
  },
];
const valid = {
  summary: "A valid summary for the synthetic test.",
  stage_findings: [
    {
      stage: "timmie",
      diagnosis: "The carry was exposed at low HP.",
      evidence,
    },
  ],
  candidates: [
    {
      stage: "timmie",
      skill_id: "timmie_guard",
      layer: "stage_specific",
      skill_name: "低血保命",
      description: "当出战角色低于 5 血时，先换人再输出，不要先铺场。",
      replaces: "timmie_old",
      conditions: { stages: ["timmie"], objective_types: ["defeated_less_than"] },
      evidence,
    },
  ],
  experiments: [],
  next_actions: [],
};

const checks = [];
function check(name, fn) {
  try {
    fn();
    checks.push({ name, ok: true });
    console.log(`PASS ${name}`);
  } catch (error) {
    checks.push({ name, ok: false, error: String(error.message || error) });
    console.log(`FAIL ${name}: ${error.message || error}`);
  }
}

const opts = { rowsPath: rows, libraryPath: library };
check("valid proposal", () => {
  const result = validateProposal(valid, opts);
  assert.equal(result.ok, true, JSON.stringify(result.issues));
});
check("duplicate id", () => {
  const bad = structuredClone(valid);
  bad.candidates.push({ ...bad.candidates[0], skill_name: "第二个技能" });
  const result = validateProposal(bad, opts);
  assert.equal(result.ok, false);
  assert.match(result.issues.join(" "), /duplicated/);
});
check("description over char cap", () => {
  const bad = structuredClone(valid);
  bad.candidates[0].description = "长".repeat(MAX_DESCRIPTION_CHARS + 1);
  const result = validateProposal(bad, opts);
  assert.equal(result.ok, false);
  assert.match(result.issues.join(" "), /16000/);
});
check("description over token cap", () => {
  const bad = structuredClone(valid);
  bad.candidates[0].description = "长".repeat(4200);
  const result = validateProposal(bad, opts);
  assert.equal(result.ok, false);
  assert.match(result.issues.join(" "), /estimated tokens/);
});
check("bad quote", () => {
  const bad = structuredClone(valid);
  bad.candidates[0].evidence[0].quote = "not in the trace";
  const result = validateProposal(bad, opts);
  assert.equal(result.ok, false);
  assert.match(result.issues.join(" "), /quote/);
});
check("cross-stage replaces", () => {
  const bad = structuredClone(valid);
  bad.candidates[0].replaces = "chefmao_old";
  const result = validateProposal(bad, opts);
  assert.equal(result.ok, false);
  assert.match(result.issues.join(" "), /stage_specific skill of timmie/);
});
check("wrong conditions.stages", () => {
  const bad = structuredClone(valid);
  bad.candidates[0].conditions.stages = ["chefmao"];
  const result = validateProposal(bad, opts);
  assert.equal(result.ok, false);
  assert.match(result.issues.join(" "), /conditions.stages/);
});
check("valid diagnosis", () => {
  const result = validateDiagnosis(
    {
      summary: "A valid diagnosis for the synthetic test.",
      stage_findings: [
        {
          stage: "timmie",
          diagnosis: "The carry was exposed.",
          evidence,
          candidate_directions: ["guard the low-HP carry"],
        },
      ],
      experiments: [],
      open_questions: [],
    },
    { rowsPath: rows },
  );
  assert.equal(result.ok, true, JSON.stringify(result.issues));
});
check("diagnosis bad evidence", () => {
  const result = validateDiagnosis(
    {
      summary: "A valid diagnosis for the synthetic test.",
      stage_findings: [
        {
          stage: "timmie",
          diagnosis: "The carry was exposed.",
          evidence: [{ ...evidence[0], seed: 999 }],
          candidate_directions: ["guard the low-HP carry"],
        },
      ],
      experiments: [],
      open_questions: [],
    },
    { rowsPath: rows },
  );
  assert.equal(result.ok, false);
  assert.match(result.issues.join(" "), /not a game/);
});

fs.rmSync(root, { recursive: true, force: true });
const failed = checks.filter((item) => !item.ok);
console.log(JSON.stringify({ checks: checks.length, failed: failed.length }));
process.exit(failed.length ? 1 : 0);
