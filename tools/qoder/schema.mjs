/**
 * Strict schemas and cross-checks for the Qoder evolution agent.
 *
 * The prompt alone cannot keep skill ids unique or descriptions short; this
 * module is the machine boundary. `write_proposal` and the final check both
 * call it, so a candidate that violates the contract never reaches disk.
 */
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { REPO, resolveInside } from "./sandbox.mjs";

export const MAX_DESCRIPTION_CHARS = 16000;
export const MAX_DESCRIPTION_TOKENS = 4096;

function estimateTokens(text) {
  const value = String(text || "");
  const cjk = (value.match(/[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]/g) || []).length;
  const asciiRuns = value.match(/[A-Za-z0-9_]+/g) || [];
  const asciiTokens = asciiRuns.reduce((sum, run) => sum + Math.max(1, Math.ceil(run.length / 4)), 0);
  const rest = value.replace(/[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]/g, "").replace(/[A-Za-z0-9_]+/g, "");
  const other = [...rest].filter((char) => !/\s/.test(char)).length;
  return cjk + asciiTokens + Math.ceil(other / 2);
}

const SkillId = z
  .string()
  .regex(/^[a-z0-9][a-z0-9_]{2,63}$/, "skill_id must be 3-64 chars of [a-z0-9_]");

const EvidenceRef = z
  .object({
    stage: z.string().min(1).max(40),
    seed: z.number().int().positive(),
    step: z.number().int().min(0).max(500),
    quote: z.string().min(4).max(240),
    observation: z.string().min(10).max(300),
  })
  .strict();

const WinningLine = z
  .object({
    stage: z.string().min(1).max(40),
    seed: z.number().int().positive(),
    step: z.number().int().min(0).max(500),
    quote: z.string().min(4).max(240),
    observation: z.string().min(10).max(300),
    contrast: z.string().min(10).max(500),
  })
  .strict();

const Conditions = z
  .object({
    stages: z.array(z.string().min(1)).length(1),
    objective_types: z.array(z.string().min(1)).max(3).optional(),
    enemies: z.array(z.string().min(1)).max(6).optional(),
    round_max: z.number().int().positive().max(50).optional(),
  })
  .strict();

export const CandidateSchema = z
  .object({
    stage: z.string().min(1).max(40),
    skill_id: SkillId,
    layer: z.literal("stage_specific"),
    skill_name: z.string().min(4).max(80),
    description: z.string().min(20).max(MAX_DESCRIPTION_CHARS),
    replaces: z.string().min(1).max(64).nullable(),
    conditions: Conditions,
    evidence: z.array(EvidenceRef).min(1).max(3),
  })
  .strict();

export const ProposalSchema = z
  .object({
    summary: z.string().min(10).max(1200),
    stage_findings: z
      .array(
        z
          .object({
            stage: z.string().min(1).max(40),
            diagnosis: z.string().min(10).max(1200),
            evidence: z.array(EvidenceRef).min(1).max(5),
          })
          .strict(),
      )
      .max(4),
    candidates: z.array(CandidateSchema).max(3),
    experiments: z
      .array(
        z
          .object({
            args: z.array(z.string()).min(2).max(40),
            exit: z.number().int().nullable(),
            takeaway: z.string().min(5).max(500),
          })
          .strict(),
      )
      .max(2),
    next_actions: z.array(z.string().min(3).max(300)).max(6),
  })
  .strict();

export const DiagnosisSchema = z
  .object({
    summary: z.string().min(10).max(1200),
    stage_findings: z
      .array(
        z
          .object({
            stage: z.string().min(1).max(40),
            diagnosis: z.string().min(10).max(1500),
            quantitative: z.record(z.string(), z.any()).optional(),
            winning_line: WinningLine.optional(),
            evidence: z.array(EvidenceRef).min(1).max(5),
            candidate_directions: z.array(z.string().min(5).max(300)).max(4),
          })
          .strict(),
      )
      .min(1)
      .max(4),
    experiments: z
      .array(
        z
          .object({
            args: z.array(z.string()).min(2).max(40),
            exit: z.number().int().nullable(),
            takeaway: z.string().min(5).max(500),
          })
          .strict(),
      )
      .max(2),
    open_questions: z.array(z.string().min(3).max(300)).max(6),
  })
  .strict();

function readJson(file) {
  return JSON.parse(fs.readFileSync(file, "utf8"));
}

function resolveRepoFile(file, label) {
  if (!file) throw new Error(`${label} is required`);
  const resolved = resolveInside(file);
  if (!fs.existsSync(resolved.absolute)) throw new Error(`${label} not found: ${file}`);
  return resolved.absolute;
}

export function loadRows(rowsPath) {
  const absolute = resolveRepoFile(rowsPath, "rows_path");
  const byKey = new Map();
  for (const line of fs.readFileSync(absolute, "utf8").split(/\r?\n/)) {
    const text = line.trim();
    if (!text) continue;
    let row;
    try {
      row = JSON.parse(text);
    } catch {
      continue;
    }
    if (row?.stage && row?.seed !== undefined) {
      byKey.set(`${row.stage}:${row.seed}`, row);
    }
  }
  return byKey;
}

export function loadLibrary(libraryPath) {
  const absolute = resolveRepoFile(libraryPath, "library_path");
  const file = fs.statSync(absolute).isDirectory()
    ? path.join(absolute, "library.json")
    : absolute;
  const payload = readJson(file);
  const skills = new Map();
  for (const skill of payload.skills || []) {
    if (skill?.skill_id) skills.set(String(skill.skill_id), skill);
  }
  return { version: payload.library_version, skills };
}

function normalizeText(text) {
  return String(text || "").replace(/\s+/g, " ").trim();
}

function refError(ref, rows) {
  const row = rows.get(`${ref.stage}:${ref.seed}`);
  if (!row) return `evidence ${ref.stage}/${ref.seed} is not a game in rows_path`;
  const views = Array.isArray(row.decision_views) ? row.decision_views : null;
  if (views && ref.step >= views.length) {
    return `evidence step ${ref.step} is outside ${views.length} recorded views for ${ref.stage}/${ref.seed}`;
  }
  const meta = Array.isArray(row.decision_meta) ? row.decision_meta[ref.step] : null;
  const haystack = [
    ...(row.trace || []),
    meta?.chosen,
    ...(meta?.legal || []),
  ]
    .filter(Boolean)
    .join("\n");
  if (haystack && !normalizeText(haystack).includes(normalizeText(ref.quote))) {
    return `evidence quote for ${ref.stage}/${ref.seed} step ${ref.step} is not in the trace or decision labels`;
  }
  if (!haystack) {
    return `evidence for ${ref.stage}/${ref.seed} has no trace/decision labels to verify the quote`;
  }
  return null;
}

function candidateError(candidate, index, rows, library) {
  const issues = [];
  const tag = `candidates[${index}]`;
  const evidenceStages = new Set(candidate.evidence.map((ref) => ref.stage));
  if (evidenceStages.size !== 1 || !evidenceStages.has(candidate.stage)) {
    issues.push(`${tag}.evidence must all name the candidate stage (${candidate.stage})`);
  }
  for (const ref of candidate.evidence) {
    const problem = refError(ref, rows);
    if (problem) issues.push(`${tag}.${problem}`);
  }
  if (candidate.conditions.stages.length !== 1 || candidate.conditions.stages[0] !== candidate.stage) {
    issues.push(`${tag}.conditions.stages must be exactly ["${candidate.stage}"]`);
  }
  const descriptionTokens = estimateTokens(candidate.description);
  if (descriptionTokens > MAX_DESCRIPTION_TOKENS) {
    issues.push(
      `${tag}.description is ~${descriptionTokens} tokens > ${MAX_DESCRIPTION_TOKENS} estimated tokens`,
    );
  }
  const existing = library.skills.get(candidate.skill_id);
  if (existing && candidate.replaces !== candidate.skill_id) {
    issues.push(
      `${tag}.skill_id ${candidate.skill_id} already exists; use a new id or set replaces to that id`,
    );
  }
  if (candidate.replaces) {
    const target = library.skills.get(candidate.replaces);
    if (!target) {
      issues.push(`${tag}.replaces ${candidate.replaces} is not in the library`);
    } else {
      const targetStages = (target.conditions && target.conditions.stages) || [];
      if (target.layer !== "stage_specific" || !targetStages.includes(candidate.stage)) {
        issues.push(
          `${tag}.replaces ${candidate.replaces} must be a stage_specific skill of ${candidate.stage}`,
        );
      }
    }
  }
  // If a row is available, objective_types must be real for that stage.
  const stageRow = [...rows.values()].find((item) => item.stage === candidate.stage);
  if (stageRow && candidate.conditions.objective_types) {
    const known = new Set(Object.keys(stageRow.objectives || {}));
    for (const objective of candidate.conditions.objective_types) {
      if (!known.has(objective)) {
        issues.push(`${tag}.conditions.objective_types has unknown objective ${objective}`);
      }
    }
  }
  return issues;
}

export function validateDiagnosis(value, { rowsPath }) {
  const parsed = DiagnosisSchema.safeParse(value);
  if (!parsed.success) {
    return { ok: false, issues: parsed.error.issues.map((item) => `${item.path.join(".")}: ${item.message}`) };
  }
  const rows = loadRows(rowsPath);
  const issues = [];
  for (const [index, finding] of parsed.data.stage_findings.entries()) {
    for (const ref of finding.evidence) {
      const problem = refError(ref, rows);
      if (problem) issues.push(`stage_findings[${index}].${problem}`);
    }
    if (finding.winning_line) {
      const problem = refError(finding.winning_line, rows);
      if (problem) issues.push(`stage_findings[${index}].winning_line.${problem}`);
    }
  }
  return { ok: issues.length === 0, issues, value: parsed.data };
}

export function validateProposal(value, { rowsPath, libraryPath }) {
  const parsed = ProposalSchema.safeParse(value);
  if (!parsed.success) {
    return { ok: false, issues: parsed.error.issues.map((item) => `${item.path.join(".")}: ${item.message}`) };
  }
  const rows = loadRows(rowsPath);
  const library = loadLibrary(libraryPath);
  const issues = [];
  const ids = new Set();
  const stageCounts = new Map();
  for (const [index, candidate] of parsed.data.candidates.entries()) {
    if (ids.has(candidate.skill_id)) {
      issues.push(`candidates[${index}].skill_id ${candidate.skill_id} is duplicated`);
    }
    ids.add(candidate.skill_id);
    stageCounts.set(candidate.stage, (stageCounts.get(candidate.stage) || 0) + 1);
    issues.push(...candidateError(candidate, index, rows, library));
    const stageRows = [...rows.values()].filter((row) => row.stage === candidate.stage);
    const hasThree = stageRows.some((row) => row.three_star);
    const refs = candidate.evidence
      .map((ref) => rows.get(`${ref.stage}:${ref.seed}`))
      .filter(Boolean);
    if (hasThree && !refs.some((row) => row.three_star)) {
      issues.push(`candidates[${index}].evidence must include a 3★ game for contrast`);
    }
    if (refs.length && !refs.some((row) => !row.three_star)) {
      issues.push(`candidates[${index}].evidence must include a failure game`);
    }
  }
  for (const [stage, count] of stageCounts.entries()) {
    if (count > 2) issues.push(`at most 2 candidates per stage (${stage}: ${count})`);
  }
  for (const [index, finding] of parsed.data.stage_findings.entries()) {
    for (const ref of finding.evidence) {
      const problem = refError(ref, rows);
      if (problem) issues.push(`stage_findings[${index}].${problem}`);
    }
    if (finding.winning_line) {
      const problem = refError(finding.winning_line, rows);
      if (problem) issues.push(`stage_findings[${index}].winning_line.${problem}`);
    }
  }
  return { ok: issues.length === 0, issues, value: parsed.data };
}

export function formatIssues(issues) {
  return issues.length ? issues.join("; ") : "ok";
}
