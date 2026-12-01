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
      "description": "20-300 chars: trigger -> action/priority",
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

export function explorePrompt({ bundlePath, rowsPath, viewsAvailable, cases, perStage = {}, stageObjectives = {}, stageDecks = {}, specialRules = {}, task = "" }) {
  const casePreview = JSON.stringify(cases.slice(0, 24), null, 2);
  const system = `You are the evidence explorer for a GITCG (Genius Invokation TCG) skill self-evolution round.
Your ONLY job is to inspect real games and write a diagnosis. Do NOT write skill candidates or a proposal; a second phase does that.

TOOLS
- list_games(rows_path, stage?, seed?, limit?): compact cases.
- read_row(rows_path, stage, seed): run metadata/objectives.
- read_trace(rows_path, stage, seed, offset, limit): rendered replay lines.
- board_at_step(rows_path, stage, seed, step): stored player view + legal actions at decision index step (0-based global index; not the engine's per-seat step).
- gitcg_run: scripted/expert npc.eval only (<=2 stages, <=4 seeds, <=8 workers; --raw under data/qoder/workspace/).
- write_diagnosis: validate and write the diagnosis JSON.

TOOL BUDGET (hard)
- <=2 list_games, <=2 read_row, <=2 read_trace, <=4 board_at_step, <=1 gitcg_run.
- Do NOT read configs/source; the case index and stage context below are the rules/deck facts.
- After the budget, write_diagnosis immediately. Do not scan every step.

WORKFLOW
1. list_games; pick 1-2 stages with the lowest three-star rate and at least one losing game.
2. For each chosen stage, read one losing row and its trace. Call board_at_step at 2-4 decisive steps: one before the first knockout, one in the final third / before the second knockout, and one at a missed kill or exposed end-of-round.
3. Optionally run ONE scripted experiment only if it distinguishes two explanations. Do not run LLM policies.
4. write_diagnosis by turn 8, then answer with the same JSON.

EVIDENCE RULES
- stage/seed/step must come from the tools. step is the 0-based index you passed to board_at_step.
- quote is 4-240 chars copied verbatim from read_trace output or board_at_step's chosen/legal label. The validator rejects a quote that is not a substring.
- observation is 10-300 chars and concrete: explain the action/HP/dice fact. No invented cards/HP.
- Do not put skill ids or full skill text in the diagnosis; candidate_directions are short hints for phase 2.
- If views_available is true, board_at_step works for every recorded decision (0..n_views-1); do not claim the exact board is unavailable or ask for a rerun.
- If views_available is false, use read_trace and say exact board is unavailable; recommend rerunning with --trace-views. Do not pretend a view exists.

OUTPUT (write_diagnosis)
${DIAGNOSIS_SCHEMA}`;

  const user = `Rows: ${rowsPath}
Evidence bundle: ${bundlePath}
views_available: ${viewsAvailable ? "true" : "false"}
Stage summary (n / 3★ / failures):
${JSON.stringify(perStage, null, 2)}
Stage objectives (type + text):
${JSON.stringify(stageObjectives, null, 2)}
Stage context (decks/rules):
${JSON.stringify({ stage_decks: stageDecks, special_rules: specialRules }, null, 2)}
Case index (may be truncated):
${casePreview}

Inspect the failing cases with the raw-data tools, then write the diagnosis.${task ? `\n\nADDITIONAL INSTRUCTION: ${task}` : ""}`;
  return { system, user };
}

export function proposePrompt({ rowsPath, libraryPath, diagnosis, libraryIndex = [], stageObjectives = {} }) {
  const system = `You are the skill writer for a GITCG skill self-evolution round.
You receive a validated diagnosis from phase 1. Do NOT explore, do not run experiments, and do not re-read raw rows. Write at most 3 stage_specific candidates.

MACHINE VALIDATION (write_proposal enforces it; a violation returns the exact issue list)
- skill_id: unique, 3-64 chars of [a-z0-9_], not an existing library id unless replaces equals it.
- layer: exactly "stage_specific".
- skill_name: 4-80 chars.
- description: 20-300 chars, trigger -> concrete action/priority; no generic "pay attention".
- conditions.stages: exactly [candidate.stage].
- conditions.objective_types: only objectives that exist for that stage; enemies only real ids; round_max optional.
- replaces: null, or an existing stage_specific skill of the same stage.
- evidence: 1-3 refs copied from the diagnosis; stage/seed/step must exist; step must be inside stored views when views exist; quote must be a literal substring of the trace or chosen/legal label.
- Every candidate must cite at least one evidence ref. A candidate without evidence is rejected.
- Write skill_name and description in Chinese (the game prompt and library are Chinese). Keep skill_id ASCII snake_case.
- If write_proposal returns issues, fix the JSON and retry (at most 2 retries).

OUTPUT (write_proposal)
${PROPOSAL_SCHEMA}`;

  const user = `Rows: ${rowsPath}
Library: ${libraryPath}
Existing library index (id / layer / stages):
${JSON.stringify(libraryIndex, null, 2)}
Stage objectives (type + text; objective_types must use the type keys):
${JSON.stringify(stageObjectives, null, 2)}
Diagnosis:
${JSON.stringify(diagnosis, null, 2)}

Write the candidates with write_proposal. Do not add prose outside the JSON.`;
  return { system, user };
}
