/**
 * Phase prompts for the Qoder evolution agent.
 *
 * Phase 1 explores raw games and writes a diagnosis. Phase 2 only turns that
 * diagnosis into schema-validated candidates. Keeping the two jobs in separate
 * queries is the fix for the old "read stats + read traces + quantify + write
 * skills + fill replaces" monolith.
 */

const DIAGNOSIS_SCHEMA = `{
  "summary": "one paragraph, max 1200 chars",
  "stage_findings": [
    {
      "stage": "timmie",
      "diagnosis": "root cause, max 1500 chars",
      "quantitative": {"dice": "...", "hand": "...", "reactions": "...", "opponent": "..."},
      "winning_line": {
        "stage": "timmie", "seed": 11, "step": 29,
        "quote": "4-240 chars copied verbatim from the 3★ game",
        "observation": "10-300 chars: the action/HP/dice that worked",
        "contrast": "10-500 chars: what the failure did at the analogous step and the condition that separates them"
      },
      "evidence": [
        {"stage": "timmie", "seed": 12, "step": 10,
         "quote": "4-240 chars copied verbatim from read_trace or the chosen/legal label",
         "observation": "10-300 chars, concrete action/HP/dice from the board"}
      ],
      "candidate_directions": ["short direction, no full skill text"]
    }
  ],
  "experiments": [{"args": ["..."], "exit": 0, "takeaway": "..."}],
  "open_questions": ["..."]
}`;

const PROPOSAL_SCHEMA = `{
  "summary": "one paragraph, max 1200 chars",
  "stage_findings": [
    {"stage": "timmie", "diagnosis": "copied/condensed from the diagnosis",
     "evidence": [{"stage": "timmie", "seed": 12, "step": 10, "observation": "..."}]}
  ],
  "candidates": [
    {
      "stage": "timmie",
      "skill_id": "unique_lower_snake_case_3_64",
      "layer": "stage_specific",
      "skill_name": "4-80 chars",
      "description": "20-16000 chars / <=4096 estimated tokens: trigger -> action/priority; long playbooks allowed",
      "replaces": null,
      "conditions": {"stages": ["timmie"], "objective_types": ["defeated_less_than"],
                     "enemies": ["hilichurl"], "round_max": 5},
      "evidence": [{"stage": "timmie", "seed": 12, "step": 10,
                    "quote": "verbatim trace line or chosen/legal label",
                    "observation": "concrete observation"}]
    }
  ],
  "experiments": [{"args": ["..."], "exit": 0, "takeaway": "..."}],
  "next_actions": ["..."]
}`;

export function explorePrompt({
  bundlePath,
  rowsPath,
  viewsAvailable,
  cases,
  perStage = {},
  stageObjectives = {},
  stageDecks = {},
  specialRules = {},
  gameRules = "",
  deckFacts = {},
  specialRulesText = {},
  libraryIndex = [],
  validationSummary = {},
  validationCount = 0,
  validationAccepted = null,
  skillHistory = [],
  contextWindow = 400000,
  task = "",
}) {
  const casePreview = JSON.stringify(cases.slice(0, 24), null, 2);
  const system = `You are the evidence explorer for a GITCG (Genius Invokation TCG) skill self-evolution round.
Your ONLY job is to inspect real games and write a diagnosis. Do NOT write skill candidates or a proposal; a second phase does that.

TOOLS
- list_games(rows_path, stage?, seed?, limit?): compact cases.
- read_row(rows_path, stage, seed): run metadata/objectives.
- read_trace(rows_path, stage, seed, offset, limit): rendered replay lines.
- board_at_step(rows_path, stage, seed, step): stored player view + legal actions at decision index step (0-based global index; not the engine's per-seat step).
- write_diagnosis: validate and write the diagnosis JSON.

TOOL BUDGET (hard)
- <=4 list_games, <=16 read_row, <=14 read_trace, <=16 board_at_step.
- Do NOT read configs/source; the game rules, deck facts and stage context below are authoritative.
- After the budget, write_diagnosis immediately. Do not scan every step.

CONTEXT WINDOW
- This session runs with a ${contextWindow}-token context window. You can read many traces without compaction; do not stop early out of context fear.

LIBRARY STATE AND HISTORY
- validation.accepted=false means the previous candidate was rejected and the library did NOT update; the current library is still the last accepted version. Do not describe rejected text as active.
- skill_history is oldest -> newest, with full descriptions. Use it to avoid re-proposing rejected rules and to extend the accepted line; a rejected rule can only return if the new traces explain why it now works.

WORKFLOW (contrast first, not failure-only)
1. list_games; the case index mixes traceable cases (trace_lines>0 or views>0) with outcome-only cases (trace_lines=0). Use the full index and per-stage stats for prevalence; never call read_trace on an outcome-only case.
2. For each chosen stage, identify the traceable training cases. Read at least MORE THAN HALF of them with read_trace (for 20 traces that means >=11) and mix failures with 3★ games. For each losing game, call board_at_step at 2-3 decisive steps; one step MUST be AFTER the action you suspect, so the actual death/outcome is visible. If views_available is false, use read_trace for the same purpose.
3. Write a winning_line for each stage: the 3★ seed/step, the quoted action, what it did, and the condition that distinguishes it from the failure at the analogous step. If no 3★ game exists, say so in open_questions; do not invent one.
4. Candidate directions must preserve the winning_line. Do not propose a blanket rule that would forbid the 3★ action; say which condition separates the winning trade from the losing one.
5. write_diagnosis by turn 30, then answer with the same JSON.

EVIDENCE RULES
- stage/seed/step must come from the tools. step is the 0-based index you passed to board_at_step, or the 0-based offset used in read_trace when views are unavailable.
- quote is 4-240 chars copied verbatim from read_trace output or board_at_step's chosen/legal label. The validator rejects a quote that is not a substring.
- observation is 10-300 chars and concrete: explain the action/HP/dice fact. No invented cards/HP.
- Do not put skill ids or full skill text in the diagnosis; candidate_directions are short hints for phase 2.
- If a case index row has views>0, board_at_step works for 0..views-1 decisions; do not claim its exact board is unavailable. For rows with views=0, use read_trace (the global views_available flag only means at least one row has views).
- If views_available is false, use read_trace and say exact board is unavailable; recommend rerunning with --trace-views. Do not pretend a view exists.

OUTPUT (write_diagnosis)
${DIAGNOSIS_SCHEMA}`;

  const user = `Rows: ${rowsPath}
Evidence bundle: ${bundlePath}
views_available: ${viewsAvailable ? "true" : "false"}
The case index mixes traceable and outcome-only cases. trace_lines=0 or views=0 means outcome-only: use it for prevalence, never for trace reading. The source field shows which rollout produced the row; prefer qoder_traced_* for policy-specific evidence.
Game rules (authoritative; the same text the player sees):
${gameRules}

Stage summary (n / 3★ / failures):
${JSON.stringify(perStage, null, 2)}
Previous fixed-seed validation results (AGGREGATE ONLY; traces and per-seed outcomes are withheld; do not cite any validation seed/step as evidence):
${JSON.stringify({ n: validationCount, accepted: validationAccepted, per_stage: validationSummary }, null, 2)}
Skill modification history (oldest -> newest; full descriptions; accepted=false means that candidate was rejected and the library did NOT change):
${JSON.stringify(skillHistory, null, 2)}
Stage objectives (type + text):
${JSON.stringify(stageObjectives, null, 2)}
Stage context (deck slug/notes, actual deck facts, special rules):
${JSON.stringify({ stage_decks: stageDecks, deck_facts: deckFacts, special_rules: specialRules, special_rules_text: specialRulesText }, null, 2)}
Existing library index (id / layer / stages / skill_name / description):
${JSON.stringify(libraryIndex, null, 2)}
Case index (may be truncated):
${casePreview}

Inspect one losing and one 3★ case per stage with the raw-data tools, then write the diagnosis.${task ? `\n\nADDITIONAL INSTRUCTION: ${task}` : ""}`;
  return { system, user };
}

export function proposePrompt({
  rowsPath,
  libraryPath,
  diagnosis,
  libraryIndex = [],
  stageObjectives = {},
  stageDecks = {},
  specialRules = {},
  gameRules = "",
  deckFacts = {},
  specialRulesText = {},
  perStage = {},
  cases = [],
  validationSummary = {},
  validationCount = 0,
  validationAccepted = null,
  skillHistory = [],
  contextWindow = 400000,
}) {
  const casePreview = JSON.stringify(cases.slice(0, 24), null, 2);
  const system = `You are the skill writer for a GITCG skill self-evolution round.
You receive a validated diagnosis from phase 1. Do NOT explore, do not run experiments, and do not re-read raw rows. You have the same fixed game rules, deck facts, special rules, stage stats, case index, previous-round validation aggregates (no traces/per-seed outcomes), the full skill modification history, and existing skills as phase 1; use them. Do not re-propose a rule that history marks rejected unless the new trace evidence explains why it now works. This session runs with a ${contextWindow}-token context window.

MACHINE VALIDATION (write_proposal enforces it; a violation returns the exact issue list)
- skill_id: unique, 3-64 chars of [a-z0-9_], not an existing library id unless replaces equals it.
- layer: exactly "stage_specific".
- skill_name: 4-80 chars.
- description: 20-16000 chars and <=4096 estimated tokens (CJK ~1 token/char; ASCII ~1 token/4 chars). Long structured playbooks are allowed and encouraged when the fix has several branches (HP/energy/hand/round): use numbered priorities and exact card/skill names, up to ~4k tokens. Still start with trigger -> concrete action, no generic "pay attention" and no training statistics. Do not pad with repeated advice.
- conditions.stages: exactly [candidate.stage].
- conditions.objective_types: only objectives that exist for that stage; enemies only real ids; round_max optional.
- replaces: null, or an existing stage_specific skill of the same stage. Prefer replacing an existing skill whose text you are correcting; a new id is only injected if the loadout includes it.
- At most 2 candidates per stage (the total is at most 3 only when stages differ).
- Every candidate must cite at least one 3★ evidence ref and one non-3★ (failure) evidence ref. The description must name the condition that distinguishes them; a candidate that only cites the failure is rejected.
- Evidence refs are copied from the diagnosis; stage/seed/step must exist; step must be inside stored views when views exist; quote must be a literal substring of the trace or chosen/legal label.
- Do not contradict diagnosis.winning_line. State how the rule preserves the winning line while fixing the failure.
- Do NOT put training statistics ("5局", "73%", "81张") or single-game replay narration in description; those belong in the diagnosis.
- Write skill_name and description in Chinese (the game prompt and library are Chinese). Keep skill_id ASCII snake_case.
- If write_proposal returns issues, fix the JSON and retry (at most 2 retries).

OUTPUT (write_proposal)
${PROPOSAL_SCHEMA}`;

  const user = `Rows: ${rowsPath}
Library: ${libraryPath}
Game rules (authoritative; the same text the player sees):
${gameRules}

Stage summary (n / 3★ / failures):
${JSON.stringify(perStage, null, 2)}
Previous fixed-seed validation results (AGGREGATE ONLY; traces and per-seed outcomes are withheld, so never cite a validation seed/step/quote as evidence):
${JSON.stringify({ n: validationCount, accepted: validationAccepted, per_stage: validationSummary }, null, 2)}
Skill modification history (oldest -> newest; full descriptions; accepted=false means that candidate was rejected and the library did NOT change):
${JSON.stringify(skillHistory, null, 2)}
Stage context (deck slug/notes, actual deck facts, special rules):
${JSON.stringify({ stage_decks: stageDecks, deck_facts: deckFacts, special_rules: specialRules, special_rules_text: specialRulesText }, null, 2)}
Stage objectives (type + text; objective_types must use the type keys):
${JSON.stringify(stageObjectives, null, 2)}
Existing library index (id / layer / stages / skill_name / description):
${JSON.stringify(libraryIndex, null, 2)}
Case index (for contrast; do not re-read raw rows):
${casePreview}
Diagnosis:
${JSON.stringify(diagnosis, null, 2)}

Write the candidates with write_proposal. Do not add prose outside the JSON.`;
  return { system, user };
}
