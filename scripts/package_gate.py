#!/usr/bin/env python3
"""Per-package gate: exact McNemar on ONE stage's paired seeds.

A candidate that changes one stage's skills cannot be judged by the 16-stage
mean: the change is diluted by 1/16 and the t interval pays ``t(15)`` for stages
it cannot affect. This script runs ``base`` vs ``candidate`` on the same stage
and seeds (same frozen loadout for both arms, so only the skill text differs)
and reports the exact paired test.

Usage::

    python -m scripts.package_gate \\
        --base-lib data/pilot/lib_base --candidate-lib data/pilot/lib_lan \\
        --stage lan --seeds 131,132,...,230 \\
        --loadout reports/loadouts/v4 --workers 2 --budget 0.6 \\
        --out reports/pilot/p0d --tag lan

    # Re-evaluate archived arms (no engine, no model)
    python -m scripts.package_gate --stage lan --seeds 1,2 \\
        --rows-a a.jsonl --rows-b b.jsonl --out /tmp --tag lan_replay

Exit codes: 0 accepted (p < alpha), 1 rejected, 2 bad invocation.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from skillloop.admission import WORKER_CAP, run_arm
from skillloop.gate import load_rows, paired_mcnemar

REPO = Path(__file__).resolve().parents[1]


def _rel(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(REPO))
    except ValueError:
        return str(Path(path).resolve())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-lib", default=None)
    parser.add_argument("--candidate-lib", default=None)
    parser.add_argument("--stage", required=True, help="the single stage to test")
    parser.add_argument("--seeds", required=True)
    parser.add_argument("--loadout", default=None,
                        help="frozen loadout root shared by both arms (required to run)")
    parser.add_argument("--group", default="dynamic", choices=("dynamic", "static"))
    parser.add_argument("--workers", type=int, default=WORKER_CAP)
    parser.add_argument("--budget", type=float, default=None)
    parser.add_argument("--rows-a", default=None)
    parser.add_argument("--rows-b", default=None)
    parser.add_argument("--no-trace", action="store_true")
    parser.add_argument("--out", default="reports/pilot")
    parser.add_argument("--tag", default=None)
    parser.add_argument("--alpha", type=float, default=0.025,
                        help="one-sided alpha (default 0.025 = the gate's CI_low>0)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.workers < 1 or args.workers > WORKER_CAP:
        print(f"[pkg] --workers must be 1..{WORKER_CAP}", file=sys.stderr)
        return 2
    stage = args.stage.strip()
    if not stage or "," in stage:
        print("[pkg] --stage must be exactly one stage", file=sys.stderr)
        return 2
    seeds = tuple(int(item) for item in args.seeds.split(",") if item.strip())
    if not seeds:
        print("[pkg] empty --seeds", file=sys.stderr)
        return 2

    tag = args.tag or f"pkg_{stage}"
    out_dir = Path(args.out) if Path(args.out).is_absolute() else REPO / args.out
    out_dir = out_dir / tag
    out_dir.mkdir(parents=True, exist_ok=True)
    report_json = out_dir / "package.json"
    report_md = out_dir / "package.md"

    if args.rows_a and args.rows_b:
        rows_a = load_rows(args.rows_a)
        rows_b = load_rows(args.rows_b)
        # Report the seeds actually present, not the CLI placeholder.
        keys_a = {(r["stage"], r["seed"]) for r in rows_a
                  if not r.get("error") and not r.get("truncated") and r.get("stage") == stage}
        keys_b = {(r["stage"], r["seed"]) for r in rows_b
                  if not r.get("error") and not r.get("truncated") and r.get("stage") == stage}
        seeds = tuple(sorted({seed for _stage, seed in keys_a & keys_b})) or seeds
        arms = {"a": {"rows": args.rows_a}, "b": {"rows": args.rows_b}}
    else:
        if not (args.base_lib and args.candidate_lib and args.loadout):
            print("[pkg] need --base-lib/--candidate-lib/--loadout (or --rows-a/--rows-b)",
                  file=sys.stderr)
            return 2
        workspace = REPO / "data" / "gate" / tag
        rows_a_path = run_arm(
            group=args.group,
            library_dir=Path(args.base_lib),
            loadout_dir=Path(args.loadout),
            seeds=seeds,
            stages=stage,
            out_path=workspace / "rows" / "a.jsonl",
            log_path=workspace / "logs" / "a.log",
            workers=args.workers,
            budget_usd=args.budget,
            trace=not args.no_trace,
        )
        rows_b_path = run_arm(
            group=args.group,
            library_dir=Path(args.candidate_lib),
            loadout_dir=Path(args.loadout),
            seeds=seeds,
            stages=stage,
            out_path=workspace / "rows" / "b.jsonl",
            log_path=workspace / "logs" / "b.log",
            workers=args.workers,
            budget_usd=args.budget,
            trace=not args.no_trace,
        )
        rows_a = load_rows(rows_a_path)
        rows_b = load_rows(rows_b_path)
        arms = {
            "a": {"library": args.base_lib, "rows": str(rows_a_path),
                  "log": str(workspace / "logs" / "a.log")},
            "b": {"library": args.candidate_lib, "rows": str(rows_b_path),
                  "log": str(workspace / "logs" / "b.log")},
        }

    try:
        result = paired_mcnemar(rows_a, rows_b, stage=stage)
    except ValueError as exc:
        print(f"[pkg] cannot compare: {exc}", file=sys.stderr)
        return 2

    accepted = result.p_one_sided < args.alpha
    payload = {
        "tag": tag,
        "stage": stage,
        "seeds": list(seeds),
        "alpha": args.alpha,
        "accept": accepted,
        "result": result.as_dict(),
        "arms": arms,
    }
    report_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    report_md.write_text(
        "\n".join([
            f"# 逐包门禁 — {stage}",
            "",
            f"- 关：`{stage}`；seeds：{len(seeds)} 个；两臂固定 loadout，"
            f"只比较技能文本",
            f"- 单侧 α = {args.alpha}；精确 McNemar（H1 候选更好）",
            "",
            "| 臂 | 三星 | 比率 |",
            "|---|---|---|",
            f"| base | {result.wins_a} | {result.wins_a / result.n:.3f} |",
            f"| candidate | {result.wins_b} | {result.wins_b / result.n:.3f} |",
            "",
            f"Δ = {result.delta:+.4f}；不一致对 d10={result.d10}（base 赢）、"
            f"d01={result.d01}（候选赢）；",
            f"单侧 p = {result.p_one_sided:.4f}，双侧 p = {result.p_two_sided:.4f}；"
            f"**{'采纳' if accepted else '不采纳'}**",
            "",
            "## 复现",
            "",
            "```sh",
            *(
                [f"python -m scripts.package_gate --stage {stage} "
                 f"--seeds {','.join(str(s) for s in seeds)} "
                 f"--rows-a {args.rows_a} --rows-b {args.rows_b} "
                 f"--out reports/pilot --tag {tag}"]
                if args.rows_a and args.rows_b else
                [f"python -m scripts.package_gate --stage {stage} "
                 f"--seeds {','.join(str(s) for s in seeds)} "
                 f"--base-lib {args.base_lib} --candidate-lib {args.candidate_lib} "
                 f"--loadout {args.loadout} --workers {args.workers} "
                 f"--out reports/pilot --tag {tag}"]
            ),
            "```",
            "",
        ]) + "\n",
        encoding="utf-8",
    )

    print(f"[pkg] {stage}: base {result.wins_a}/{result.n} vs candidate "
          f"{result.wins_b}/{result.n}  Δ={result.delta:+.4f}  "
          f"d10={result.d10} d01={result.d01}  p={result.p_one_sided:.4f}  "
          f"{'ACCEPT' if accepted else 'REJECT'}")
    print(f"[pkg] report: {_rel(report_md)}")
    return 0 if accepted else 1


if __name__ == "__main__":
    sys.exit(main())
