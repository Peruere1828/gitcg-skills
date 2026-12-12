#!/usr/bin/env python3
"""Build loadout variants that test *how* skills are selected.

Three selection methods, all on the same 40-skill library and the same per-stage
metadata (deck / library version / engine lock copied from the curated v6 files):

* ``random3_a`` / ``random3_b`` -- 3 distinct ids drawn uniformly from the whole
  library, one draw per stage, frozen for every seed. "Relevance ignored."
* ``all40`` -- every skill in the library, i.e. no selection at all. "Relevance
  not needed because everything is present."

The curated arm is ``reports/loadouts/v4_ss_only`` (2-3 stage-specific skills,
chosen by the loadout planner), and the no-skill arm is ``llm_empty``.

Usage::

    python -m scripts.build_selection_loadouts --out-root reports/loadouts
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from skillloop.library import SkillLibrary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--library", default="data/skills/dyn_v4")
    ap.add_argument("--src", default="reports/loadouts/v4/v6")
    ap.add_argument("--out-root", default="reports/loadouts")
    args = ap.parse_args(argv)

    lib = SkillLibrary.load(args.library)
    ids = [skill.skill_id for skill in lib]
    src = Path(args.src)
    version_dir = src.name

    plans = {
        "random3_a": (lambda rng, stage: rng.sample(ids, 3), "random3 seed=a"),
        "random3_b": (lambda rng, stage: rng.sample(ids, 3), "random3 seed=b"),
        "all40": (lambda rng, stage: list(ids), "all skills, no selection"),
    }
    for name, (picker, rationale) in plans.items():
        rng = random.Random(f"selection:{name}")
        out = Path(args.out_root) / name / version_dir
        out.mkdir(parents=True, exist_ok=True)
        for path in sorted(src.glob("*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["skills"] = picker(rng, payload["stage"])
            payload["rationale"] = f"{rationale}; {payload['stage']}"
            payload["model"] = "scripted:selection"
            payload["fallback"] = False
            (out / path.name).write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
