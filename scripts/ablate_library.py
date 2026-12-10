#!/usr/bin/env python3
"""Copy a skill library with some skills removed (leave-one-stage-out ablation).

The loadout keeps its pinned ids; missing ids are skipped at run time, so the
ablated arm injects the remaining strategies only.  The version is kept at the
source value so the frozen loadout still matches.

Usage::

    python -m scripts.ablate_library --base data/skills/dyn_v4 \\
        --out data/skills/dyn_v6_no_timmie --remove 2_timmie,r1_r2_timmie
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", default="data/skills/dyn_v4")
    ap.add_argument("--out", required=True)
    ap.add_argument("--remove", required=True)
    args = ap.parse_args(argv)
    base = Path(args.base)
    out = Path(args.out)
    payload = json.loads((base / "library.json").read_text(encoding="utf-8"))
    remove = {item.strip() for item in args.remove.split(",") if item.strip()}
    kept, removed = [], []
    for skill in payload.get("skills") or []:
        (removed if skill.get("skill_id") in remove else kept).append(skill)
    payload["skills"] = kept
    payload["meta"] = dict(payload.get("meta") or {})
    payload["meta"]["ablation"] = {
        "base": str(base),
        "removed": sorted(removed and [s["skill_id"] for s in removed]),
        "note": "leave-one-stage-out; loadout pins are skipped when missing",
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "library.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"kept {len(kept)}, removed {len(removed)}: "
          f"{[s['skill_id'] for s in removed]}")
    return 0 if removed else 2


if __name__ == "__main__":
    raise SystemExit(main())
