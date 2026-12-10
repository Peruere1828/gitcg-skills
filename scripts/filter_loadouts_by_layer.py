#!/usr/bin/env python3
"""Write loadouts that keep only the learned ``stage_specific`` skills.

The v6 five-slot loadout mixes 2-3 learned stage-specific skills with 2-3
generic strategy skills.  This arm removes the strategy layer entirely and keeps
every stage-specific skill, so the effect of the generic layer is isolated from
the learned content (top-1 keeps only one stage-specific skill; this keeps all).

Usage::

    python -m scripts.filter_loadouts_by_layer --library data/skills/dyn_v4 \\
        --src reports/loadouts/v4/v6 --out reports/loadouts/v4_ss_only
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from skillloop.library import SkillLibrary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--library", default="data/skills/dyn_v4")
    ap.add_argument("--src", default="reports/loadouts/v4/v6")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    lib = SkillLibrary.load(args.library)
    src = Path(args.src)
    out = Path(args.out) / src.name
    out.mkdir(parents=True, exist_ok=True)
    kept_total = 0
    for path in sorted(src.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        skills = [
            sid for sid in payload.get("skills") or []
            if (skill := lib.get(sid)) is not None
            and skill.layer == "stage_specific"
        ]
        payload["skills"] = skills
        payload["rationale"] = (
            "stage_specific-only layer ablation; " + str(payload.get("rationale") or "")
        )
        (out / path.name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        kept_total += len(skills)
    print(f"wrote {out} ({kept_total} stage_specific slots over "
          f"{len(list(src.glob('*.json')))} stages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
