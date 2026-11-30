#!/usr/bin/env python3
"""Estimate the between-stage heterogeneity τ from archived gate runs.

For each gate the per-stage paired deltas and their binomial variances are
computed from the discordant counts; ``τ² = var(observed deltas) − mean(noise)``.
The pooled value is the planning parameter used in the proposal ($15 campaign):
with τ≈0.10 the whole-version gate saturates around 9–11pp regardless of seeds.

Usage::

    # scan a directory of gate runs (each needs rows/a.jsonl + rows/b.jsonl)
    python -m scripts.estimate_tau --scan data/gate --out reports/tau_20261130.json

    # explicit pairs (name:rows_a:rows_b)
    python -m scripts.estimate_tau \\
        --pair v7:data/runs/v13_dynamic_v6_s6_10.jsonl:data/runs/v13_dynamic_v7_s6_10.jsonl
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

from skillloop.gate import estimate_tau, load_rows

REPO = Path(__file__).resolve().parents[1]


def _discover(root: Path) -> list[tuple[str, Path, Path]]:
    found = []
    for gate_dir in sorted(root.glob("*")):
        a = gate_dir / "rows" / "a.jsonl"
        b = gate_dir / "rows" / "b.jsonl"
        if a.exists() and b.exists():
            found.append((gate_dir.name, a, b))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", default=None, help="directory whose children hold rows/a.jsonl+b.jsonl")
    parser.add_argument("--pair", action="append", default=[], metavar="NAME:A:B")
    parser.add_argument("--out", default=None, help="write the JSON summary here")
    args = parser.parse_args(argv)

    pairs: list[tuple[str, Path, Path]] = []
    if args.scan:
        pairs.extend(_discover(Path(args.scan) if Path(args.scan).is_absolute() else REPO / args.scan))
    for spec in args.pair:
        parts = spec.split(":")
        if len(parts) != 3:
            print(f"[tau] bad --pair {spec!r}; expected NAME:A:B", file=sys.stderr)
            return 2
        name, a, b = parts
        pairs.append((name, Path(a), Path(b)))
    if not pairs:
        print("[tau] no gate pairs; use --scan or --pair", file=sys.stderr)
        return 2

    rows = []
    for name, a, b in pairs:
        try:
            est = estimate_tau(load_rows(a), load_rows(b))
        except ValueError as exc:
            print(f"[tau] {name}: skipped ({exc})")
            continue
        rows.append((name, est))
        print(
            f"{name:32s} stages={est.n_stages:2d} k={est.k:5.1f} q={est.q:.3f} "
            f"var_obs={est.var_obs:.4f} noise={est.noise:.4f} tau={est.tau:.3f}"
        )

    multi = [(name, est) for name, est in rows if est.n_stages >= 2]
    if not multi:
        print("[tau] no gate with >=2 stages; cannot pool")
        return 1
    mean_var = statistics.fmean(est.var_obs for _name, est in multi)
    mean_noise = statistics.fmean(est.noise for _name, est in multi)
    pooled_tau = max(0.0, mean_var - mean_noise) ** 0.5
    print(
        f"\nPOOLED over {len(multi)} gates: mean var_obs={mean_var:.4f} "
        f"mean noise={mean_noise:.4f} -> tau={pooled_tau:.3f}"
    )

    if args.out:
        out = Path(args.out) if Path(args.out).is_absolute() else REPO / args.out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(
                {
                    "gates": {name: est.as_dict() for name, est in rows},
                    "pooled": {
                        "n_gates": len(multi),
                        "mean_var_obs": round(mean_var, 5),
                        "mean_noise": round(mean_noise, 5),
                        "tau": round(pooled_tau, 4),
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"[tau] wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
