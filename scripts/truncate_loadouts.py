#!/usr/bin/env python3
"""Write truncated loadouts (top-k skills per stage) for the injection ablation.

The v6 loadout lists stage-specific skills first, then strategies.  Keeping the
first k therefore keeps the learned advice first; k=1/3 tests whether the 5-skill
block is diluting attention.

Usage::

    python -m scripts.truncate_loadouts --src reports/loadouts/v4/v6 \\
        --out reports/loadouts/v4_top1 --k 1
    python -m scripts.truncate_loadouts --src reports/loadouts/v4/v6 \\
        --out reports/loadouts/v4_top3 --k 3
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", default="reports/loadouts/v4/v6")
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, required=True)
    args = ap.parse_args(argv)
    src = Path(args.src)
    out = Path(args.out) / src.name
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(src.glob("*.json"))
    if not files:
        raise SystemExit(f"no loadout json under {src}")
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        skills = list(payload.get("skills") or [])
        payload["skills"] = skills[: args.k]
        payload["rationale"] = (
            f"top{args.k} injection ablation; " + str(payload.get("rationale") or "")
        )
        (out / path.name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"wrote {len(files)} loadouts with <= {args.k} skills to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
