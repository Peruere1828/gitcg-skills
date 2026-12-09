#!/usr/bin/env python3
"""Build a *content-placebo* copy of a skill library for an ablation arm.

The placebo keeps every skill id, conditions, layer, version and status, but
swaps the ``skill_name`` + ``description`` of each ``stage_specific`` skill with
those of a skill from a **different stage**.  The strategy layer is untouched.
The result has the same number of skills, the same ids (so the frozen loadout
pins the same slots) and a near-identical token budget, but the stage-specific
advice is no longer about the stage being played.

Comparing this arm with the real library isolates the *semantic content* of the
evolved advice from the mechanical effect of adding five skill slots to the
system prompt.

Usage::

    python -m scripts.build_placebo_library \\
        --base data/skills/dyn_v4 --out data/skills/dyn_v6_placebo
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from skillloop.library import SkillLibrary


def build(base: Path, out: Path) -> dict:
    lib = SkillLibrary.load(base)
    stage_skills = [
        skill for skill in lib
        if skill.layer == "stage_specific" and skill.conditions.stages
    ]
    if not stage_skills:
        raise SystemExit("base library has no stage-specific skills to placebo")

    stages = sorted({skill.conditions.stages[0] for skill in stage_skills})
    if len(stages) < 2:
        raise SystemExit("need stage-specific skills from at least two stages")

    # Greedy nearest-length assignment so the placebo arm keeps (nearly) the same
    # per-stage token budget; a donor always comes from a different stage.
    def size(skill) -> int:
        return len(skill.skill_name) + len(skill.description)

    receivers = sorted(stage_skills, key=size, reverse=True)
    donors = list(stage_skills)
    sources: dict[str, str] = {}
    for receiver in receivers:
        receiver_stage = receiver.conditions.stages[0]
        candidates = [
            donor for donor in donors
            if donor.skill_id != receiver.skill_id
            and donor.conditions.stages[0] != receiver_stage
        ]
        source = min(candidates, key=lambda donor: abs(size(donor) - size(receiver)))
        donors.remove(source)
        sources[receiver.skill_id] = source.skill_id

    new_lib = SkillLibrary.load(base)  # independent mutable copy
    original = {skill.skill_id: skill for skill in lib}
    for receiver_id, source_id in sources.items():
        target = new_lib.get(receiver_id)
        source = original[source_id]
        assert target is not None
        target.skill_name = source.skill_name
        target.description = source.description

    new_lib.meta = dict(new_lib.meta)
    new_lib.meta["placebo"] = {
        "kind": "cross-stage-content-swap",
        "base_library": str(base),
        "note": "skill_name+description swapped across stages; ids/conditions/layer kept",
        "n_swapped": len(sources),
        "map": sources,
    }
    new_lib.save(out)
    summary = {
        "base": str(base),
        "out": str(out),
        "version": new_lib.version,
        "n_skills": len(new_lib),
        "n_swapped": len(sources),
        "stages": stages,
        "map": sources,
    }
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="data/skills/dyn_v4")
    parser.add_argument("--out", default="data/skills/dyn_v6_placebo")
    args = parser.parse_args(argv)
    summary = build(Path(args.base), Path(args.out))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
