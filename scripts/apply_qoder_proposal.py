#!/usr/bin/env python3
"""Apply a validated Qoder proposal to a *copy* of a skill library.

This is the deterministic bridge between the agent's ``proposal.json`` and the
gate. The agent never writes the real library; this script only touches the
caller's ``--out`` copy, re-runs the shared Python validator, and keeps the
candidate's ``replaces`` semantics identical to ``scripts/extract_skills.py``.

Usage::

    python -m scripts.apply_qoder_proposal \
        --proposal data/qoder/proposals/<tag>/proposal.json \
        --base data/qoder/evolution/base_v6 \
        --out data/qoder/evolution/agent_chefmao_v13
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from skillloop.library import SkillLibrary, max_snapshot_version
from skillloop.proposal import validate_candidates
from skillloop.schema import Skill, SkillConditions

REPO = Path(__file__).resolve().parents[1]


def _candidate_skill(item: dict) -> Skill:
    conditions = SkillConditions.from_dict(item.get("conditions") or {})
    return Skill(
        skill_id=str(item.get("skill_id") or ""),
        skill_name=str(item.get("skill_name") or ""),
        description=str(item.get("description") or ""),
        conditions=conditions,
        layer=str(item.get("layer") or "stage_specific"),
        status="candidate",
        replaces=str(item.get("replaces") or ""),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proposal", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--tag", default="")
    args = parser.parse_args(argv)

    proposal_path = Path(args.proposal)
    if not proposal_path.is_absolute():
        proposal_path = REPO / proposal_path
    payload = json.loads(proposal_path.read_text(encoding="utf-8"))
    candidates = [_candidate_skill(item) for item in payload.get("candidates") or []]
    if not candidates:
        print("[apply] proposal has no candidates", file=sys.stderr)
        return 1

    library = SkillLibrary.load(REPO / args.base if not Path(args.base).is_absolute() else args.base)
    index = {
        skill.skill_id: (skill.layer, tuple(skill.conditions.stages or ()))
        for skill in library
    }
    by_stage: dict[str, list[Skill]] = {}
    for skill in candidates:
        stages = tuple(skill.conditions.stages or ())
        if len(stages) != 1:
            print(f"[apply] {skill.skill_id}: conditions.stages must name exactly one stage", file=sys.stderr)
            return 1
        by_stage.setdefault(stages[0], []).append(skill)

    accepted: list[Skill] = []
    for stage, stage_candidates in by_stage.items():
        kept, violations = validate_candidates(
            stage_candidates,
            stage=stage,
            existing_ids=tuple(index),
            replaces_index=index,
            invalid_replaces="reject",
            max_per_stage=2,
        )
        for item in violations:
            print(item.format(stage), file=sys.stderr)
        accepted.extend(kept)
    if not accepted:
        print("[apply] no candidate survived validation", file=sys.stderr)
        return 1

    replaced: list[str] = []
    added: list[str] = []
    for skill in accepted:
        skill.status = "active"
        if skill.replaces:
            library.update(
                skill.replaces,
                description=skill.description,
                conditions=skill.conditions,
            )
            replaced.append(skill.replaces)
        elif skill.skill_id in library.skills:
            library.update(
                skill.skill_id,
                description=skill.description,
                conditions=skill.conditions,
            )
            replaced.append(skill.skill_id)
        else:
            library.add(skill)
            added.append(skill.skill_id)

    out = Path(args.out)
    if not out.is_absolute():
        out = REPO / out
    library.meta.update(
        {
            "kind": "evolved",
            "parent": str(args.base),
            "source_proposal": str(proposal_path.relative_to(REPO))
            if proposal_path.is_relative_to(REPO)
            else str(proposal_path),
            "builder": "scripts.apply_qoder_proposal",
            "agent": "qoder_v2",
            "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "n_candidates": len(accepted),
            "tag": args.tag,
        }
    )
    existing = max_snapshot_version(out)
    if existing > library.version:
        library.version = existing
    library.bump_version(note=f"+{len(accepted)} Qoder candidates from {proposal_path.name}")
    library.save(out)
    library.save(out, snapshot=True)

    print(
        json.dumps(
            {
                "out": str(out),
                "version": library.version,
                "replaced": replaced,
                "added": added,
                "skills": [skill.skill_id for skill in accepted],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
