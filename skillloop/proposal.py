"""Shared validation for extraction candidates.

The Qoder pipeline enforces these rules in ``tools/qoder/schema.mjs``; the
structured extraction path needs the same contract in Python. A candidate that
violates a rule is rejected with a reason, never silently renamed (``_2``) or
truncated: failures/008 showed that silent repair hides the model's contract
errors and produces candidates that look valid but are not.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Iterable, Mapping, Sequence

from skillloop.schema import Skill

#: Candidate descriptions may be long-form playbooks. The game prompt now
#: injects them untruncated, so cap by both characters and an approximate token
#: count (CJK chars + ASCII word pieces) to keep a single skill near 4k tokens.
MAX_DESCRIPTION_CHARS = 16000
MAX_DESCRIPTION_TOKENS = 4096
MAX_SKILL_NAME_CHARS = 80
MAX_SKILLS_PER_STAGE = 2

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_ASCII_RUN_RE = re.compile(r"[A-Za-z0-9_]+")


def estimate_tokens(text: str) -> int:
    """Conservative token estimate without a model tokenizer.

    CJK characters count as one token each, ASCII words/numbers as four
    characters per token, and the remaining punctuation as two characters per
    token. Chinese playbooks therefore cap near 4096 characters, while English
    ones get roughly 16k characters.
    """
    value = str(text or "")
    cjk = len(_CJK_RE.findall(value))
    ascii_tokens = sum(max(1, (len(run) + 3) // 4) for run in _ASCII_RUN_RE.findall(value))
    rest = _CJK_RE.sub("", _ASCII_RUN_RE.sub("", value))
    other = sum(1 for char in rest if not char.isspace())
    return cjk + ascii_tokens + (other + 1) // 2


@dataclass(frozen=True)
class CandidateViolation:
    """One rejected candidate, with a machine-readable code for tests/logs."""

    skill_id: str
    field: str
    code: str
    message: str
    accepted: bool = False

    def format(self, stage: str) -> str:
        action = "warning" if self.accepted else "rejected"
        return (
            f"[extract] {stage}: {action} {self.skill_id or '<new>'}: "
            f"{self.field} {self.code}: {self.message}"
        )


def validate_candidates(
    candidates: Sequence[Skill],
    *,
    stage: str,
    existing_ids: Iterable[str] = (),
    replaces_index: Mapping[str, tuple[str, tuple[str, ...]]] | None = None,
    max_per_stage: int = MAX_SKILLS_PER_STAGE,
    invalid_replaces: str = "clear",
) -> tuple[list[Skill], list[CandidateViolation]]:
    """Return ``(accepted, violations)`` for one stage's parsed candidates.

    ``replaces_index`` maps an existing skill id to ``(layer, stages)``. When it
    is omitted, only membership in ``existing_ids`` is checked (the legacy
    ``parse_skills`` callers); callers that have the library should pass it so a
    cross-stage/cross-layer replacement is rejected rather than applied.

    ``invalid_replaces`` controls a bad target: ``"clear"`` (default, used by
    structured extraction, which has no repair loop) keeps the candidate but
    clears the field with a ``bad_replaces`` warning; ``"reject"`` drops the
    candidate (the Qoder pipeline does this in Node and can ask the model to fix).
    """
    known = {str(item) for item in existing_ids}
    accepted: list[Skill] = []
    violations: list[CandidateViolation] = []
    seen_ids: set[str] = set()

    for skill in candidates:
        if skill.skill_id in seen_ids:
            violations.append(
                CandidateViolation(
                    skill.skill_id,
                    "skill_id",
                    "duplicate_id",
                    "another candidate in this reply already uses this id; "
                    "use a distinct skill_name or rewrite the existing skill via replaces",
                )
            )
            continue
        if len(skill.description) > MAX_DESCRIPTION_CHARS:
            violations.append(
                CandidateViolation(
                    skill.skill_id,
                    "description",
                    "description_too_long",
                    f"{len(skill.description)} > {MAX_DESCRIPTION_CHARS} characters",
                )
            )
            continue
        tokens = estimate_tokens(skill.description)
        if tokens > MAX_DESCRIPTION_TOKENS:
            violations.append(
                CandidateViolation(
                    skill.skill_id,
                    "description",
                    "description_too_many_tokens",
                    f"~{tokens} > {MAX_DESCRIPTION_TOKENS} estimated tokens",
                )
            )
            continue
        if len(skill.skill_name) > MAX_SKILL_NAME_CHARS:
            violations.append(
                CandidateViolation(
                    skill.skill_id,
                    "skill_name",
                    "skill_name_too_long",
                    f"{len(skill.skill_name)} > {MAX_SKILL_NAME_CHARS} characters",
                )
            )
            continue
        if skill.layer != "stage_specific":
            violations.append(
                CandidateViolation(
                    skill.skill_id,
                    "layer",
                    "bad_layer",
                    f"extraction only writes stage_specific, got {skill.layer!r}",
                )
            )
            continue
        if tuple(skill.conditions.stages) != (stage,):
            violations.append(
                CandidateViolation(
                    skill.skill_id,
                    "conditions.stages",
                    "bad_stage_pin",
                    f"expected ({stage!r},), got {tuple(skill.conditions.stages)!r}",
                )
            )
            continue
        if skill.skill_id in known and skill.replaces != skill.skill_id:
            violations.append(
                CandidateViolation(
                    skill.skill_id,
                    "skill_id",
                    "id_taken",
                    "id already exists in the library; use a new id or replaces",
                )
            )
            continue
        if skill.replaces:
            if replaces_index is not None:
                target = replaces_index.get(skill.replaces)
                reason = None
                if target is None:
                    reason = f"{skill.replaces!r} is not in the library"
                else:
                    target_layer, target_stages = target
                    if target_layer != "stage_specific" or (
                        stage not in tuple(target_stages)
                        and not skill.replaces.endswith(f"_{stage}")
                    ):
                        reason = (
                            f"{skill.replaces!r} is {target_layer} / {tuple(target_stages)!r}; "
                            f"expected stage_specific / ({stage!r},)"
                        )
                if reason is not None:
                    violations.append(
                        CandidateViolation(
                            skill.skill_id,
                            "replaces",
                            "bad_replaces",
                            f"{reason}; " + ("cleared" if invalid_replaces == "clear" else "candidate rejected"),
                            accepted=invalid_replaces == "clear",
                        )
                    )
                    if invalid_replaces == "reject":
                        continue
                    skill = replace(skill, replaces="")
            elif skill.replaces not in known:
                violations.append(
                    CandidateViolation(
                        skill.skill_id,
                        "replaces",
                        "bad_replaces",
                        f"{skill.replaces!r} is not in existing_ids; "
                        + ("cleared" if invalid_replaces == "clear" else "candidate rejected"),
                        accepted=invalid_replaces == "clear",
                    )
                )
                if invalid_replaces == "reject":
                    continue
                skill = replace(skill, replaces="")
        if len(accepted) >= max_per_stage:
            violations.append(
                CandidateViolation(
                    skill.skill_id,
                    "candidates",
                    "too_many",
                    f"only {max_per_stage} candidates per stage are allowed",
                )
            )
            continue
        seen_ids.add(skill.skill_id)
        accepted.append(skill)
    return accepted, violations
