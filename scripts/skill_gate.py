#!/usr/bin/env python3
"""Admission gate for a skill-library version (CI + local).

Every ``dynamic`` library bump must pass a paired A/B against the version it
replaces: same 16 stages, same seeds, 95% CI of the mean per-stage three-star
delta above zero, complete grid. This script runs that comparison (or replays an
archived one), writes the report and appends the verdict to
``<library>/admission.json``; ``--verify`` is the offline check CI runs.

Examples::

    # Full gate: base v6 vs candidate v7, 2 workers, sequential arms
    python -m scripts.skill_gate --library data/skills/dyn_v4 \\
        --base-version 6 --candidate-version 7 --seeds 6,7,8,9,10 \\
        --workers 2 --budget 0.5 --out reports/gate --rollback-on-reject

    # Re-evaluate archived logs (no engine, no model, no keys)
    python -m scripts.skill_gate --library data/skills/dyn_v4 \\
        --base-version 6 --candidate-version 7 --seeds 6,7,8,9,10 \\
        --rows-a data/runs/a.jsonl --rows-b data/runs/b.jsonl

    # CI: the live library.json must be the version the ledger admits
    python -m scripts.skill_gate --verify --library data/skills/dyn_v4

Exit codes: ``0`` accepted / verification passed, ``1`` rejected / verification
failed, ``2`` bad invocation or setup error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from skillloop.admission import (
    LEDGER_NAME,
    WORKER_CAP,
    current_version,
    diff_skills,
    evaluate,
    materialize_version,
    parse_seeds,
    plan_arm_loadouts,
    record_confirmation,
    record_transition,
    rollback,
    run_arm,
    verify_ledger,
)
from skillloop.gate import load_rows

REPO = Path(__file__).resolve().parents[1]
_VERDICTS = {"accept": "采纳", "reject": "拒绝", "invalid": "无效运行（不计入门禁）"}


def _rel(path: Path) -> str:
    """Repo-relative for committed artifacts, absolute for anything outside it."""
    resolved = Path(path).resolve()
    try:
        return str(resolved.relative_to(REPO))
    except ValueError:
        return str(resolved)


def _stage_names(value: str) -> tuple[str, ...]:
    if value == "all":
        from npc.spec import stage_names

        return tuple(stage_names())
    return tuple(item.strip() for item in value.split(",") if item.strip())


def _expected_keys(stages: tuple[str, ...], seeds: tuple[int, ...]) -> set[tuple[str, int]]:
    return {(stage, seed) for stage in stages for seed in seeds}


def _write_report(
    path: Path,
    *,
    tag: str,
    library: Path,
    base_version: int,
    candidate_version: int,
    seeds: tuple[int, ...],
    stages: tuple[str, ...],
    result: dict[str, Any],
    diff: dict[str, list[dict[str, Any]]],
    arms: dict[str, Any],
    rolled_back: bool,
) -> None:
    gate = result["gate"]
    rounds = result["rounds_gate"]
    lines = [
        f"# 入库门禁 — {tag}",
        "",
        f"- 库：`{library}`；基线 v{base_version} → 候选 v{candidate_version}",
        f"- 种子：{', '.join(str(seed) for seed in seeds)}（{len(stages)} 关，"
        f"{result['n_pairs']}/{result['n_expected_pairs']} 对有效）",
        f"- 规则：`docs/EVAL_PROTOCOL.md` §4 —— 按关配对，`CI_low > 0` 才采纳；"
        f"网格必须完整。",
        f"- **结论：{_VERDICTS.get(result['verdict'], result['verdict'])}**（{result['reason']}）",
        "",
        "## 版本差异",
        "",
        f"- 新增 {len(diff.get('added', []))} 条，改写 {len(diff.get('changed', []))} 条，"
        f"删除 {len(diff.get('removed', []))} 条",
    ]
    for item in diff.get("changed", []):
        lines.append(f"  - 改写 `{item['skill_id']}`（{', '.join(item['fields'])}）")
    for item in diff.get("added", []):
        lines.append(f"  - 新增 `{item['skill_id']}`")
    for item in diff.get("removed", []):
        lines.append(f"  - 删除 `{item['skill_id']}`")

    lines += [
        "",
        "## 三星率门禁",
        "",
        "| 关 | n | v%s | v%s | Δ |" % (base_version, candidate_version),
        "|---|---|---|---|---|",
    ]
    for item in sorted(gate["per_stage"], key=lambda row: row["delta"]):
        lines.append(
            f"| {item['stage']} | {item['n']} | {item['rate_a']:.3f} | "
            f"{item['rate_b']:.3f} | {item['delta']:+.3f} |"
        )
    lines += [
        f"| **均值** | {result['n_pairs']} | | | **{gate['mean_delta']:+.3f}** |",
        "",
        f"95% CI [{gate['ci_low']:+.4f}, {gate['ci_high']:+.4f}]，"
        f"采纳条件 `CI_low > 0` → {'满足' if gate['ci_low'] > 0 else '不满足'}；"
        f"两臂丢弃 {gate['dropped_pairs']} 个非共享对。",
        "",
        "## 回合门禁（仅诊断，不单独否决）",
        "",
        f"仅两侧都三星的 {rounds['n_pairs']}/{rounds['n_all_pairs']} 对可比；"
        f"Δ(rounds_b − rounds_a) = {rounds['mean_delta']}，"
        f"CI [{rounds['ci_low']}, {rounds['ci_high']}]。"
        f"无条件均值 A={rounds['mean_rounds_a']} B={rounds['mean_rounds_b']}。",
        "",
        "## 运行",
        "",
        "| 臂 | 组 | 库 | loadout | 行数 | 日志 |",
        "|---|---|---|---|---|---|",
    ]
    for label in ("a", "b"):
        arm = arms.get(label, {})
        lines.append(
            f"| {label} | {arm.get('group')} | `{arm.get('library')}` | "
            f"`{arm.get('loadout')}` | {arm.get('rows')} | `{arm.get('log')}` |"
        )

    lines += [
        "",
        "## 复现",
        "",
        "```sh",
        f"python -m scripts.skill_gate --library {library} \\",
        f"    --base-version {base_version} --candidate-version {candidate_version} \\",
        f"    --seeds {','.join(str(seed) for seed in seeds)} --workers 2",
        "```",
        "",
    ]
    if rolled_back:
        lines += [
            f"候选被拒绝，`library.json` 已回滚到 v{base_version}；"
            f"v{candidate_version} 仍保留在 `history/`。",
            "",
        ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", default="data/skills/dyn_v4")
    parser.add_argument("--role", choices=("validation", "eval"), default="validation",
                        help="validation admits and moves current; eval only records a "
                             "confirmation (never promotes; rollback only on clear harm)")
    parser.add_argument("--verify", action="store_true",
                        help="offline CI check: live library.json must be the admitted version")
    parser.add_argument("--base-version", type=int, default=None)
    parser.add_argument("--candidate-version", type=int, default=None)
    parser.add_argument("--seeds", default="6,7,8,9,10")
    parser.add_argument("--stages", default="all")
    parser.add_argument("--group", default="dynamic", choices=("dynamic", "static"))
    parser.add_argument("--workers", type=int, default=WORKER_CAP,
                        help=f"games in flight per arm (one LLM call each at a time); "
                             f"hard cap {WORKER_CAP} concurrent calls")
    parser.add_argument("--budget", type=float, default=None,
                        help="per-arm GITCG_LLM_BUDGET_USD")
    parser.add_argument("--out", default="reports/gate", help="report root (committed)")
    parser.add_argument("--tag", default=None, help="report sub-directory name")
    parser.add_argument("--rows-a", default=None, help="reuse arm A's JSONL instead of running")
    parser.add_argument("--rows-b", default=None, help="reuse arm B's JSONL instead of running")
    parser.add_argument("--loadout-client", choices=("real", "stub"), default="real")
    parser.add_argument("--model", default=None)
    parser.add_argument("--rollback-on-reject", action="store_true",
                        help="restore library.json from history/v<base>.json when rejected")
    parser.add_argument("--no-record", action="store_true",
                        help="write the report but do not touch admission.json")
    parser.add_argument("--no-trace", action="store_true",
                        help="do not store per-game traces (cheaper, not extractable)")
    parser.add_argument("--allow-zero-cost", action="store_true",
                        help="accept an arm with no model usage/with client errors "
                             "(only for deliberately scripted diagnostics)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    library = Path(args.library)
    if not library.is_absolute():
        library = REPO / library

    if args.verify:
        ok, messages = verify_ledger(library)
        ledger_path = library / LEDGER_NAME
        print(f"[gate] ledger: {ledger_path}")
        if ok:
            print("[gate] OK: library.json matches the admitted version and every "
                  "recorded verdict follows CI_low > 0")
            return 0
        for message in messages:
            print(f"[gate] FAIL: {message}")
        return 1

    if args.base_version is None or args.candidate_version is None:
        print("[gate] --base-version and --candidate-version are required", file=sys.stderr)
        return 2
    if args.workers < 1 or args.workers > WORKER_CAP:
        print(f"[gate] --workers must be 1..{WORKER_CAP}", file=sys.stderr)
        return 2
    if args.base_version == args.candidate_version:
        print("[gate] base and candidate versions are identical", file=sys.stderr)
        return 2

    seeds = parse_seeds(args.seeds)
    try:
        stages = _stage_names(args.stages)
    except Exception as exc:  # npc stage registry unavailable
        print(f"[gate] cannot resolve stages: {exc}", file=sys.stderr)
        return 2

    tag = args.tag or f"{library.name}_v{args.base_version}_vs_v{args.candidate_version}"
    workspace = REPO / "data" / "gate" / tag
    report_dir = Path(args.out) if Path(args.out).is_absolute() else REPO / args.out
    report_dir = report_dir / tag
    report_json = report_dir / "gate.json"
    report_md = report_dir / "gate.md"

    arms: dict[str, Any] = {}
    diff: dict[str, list[dict[str, Any]]] = {}
    expected = _expected_keys(stages, seeds)

    if args.rows_a and args.rows_b:
        rows_a_path = Path(args.rows_a)
        rows_b_path = Path(args.rows_b)
        # The diff is cheap (no engine), and a gate report without it hides whether
        # the candidate rewrote one skill or twenty (docs/failures/005).
        for version in (args.base_version, args.candidate_version):
            materialize_version(library, version, workspace / "libs" / f"v{version}")
        diff = diff_skills(
            workspace / "libs" / f"v{args.base_version}",
            workspace / "libs" / f"v{args.candidate_version}",
        )
        arms["a"] = {"rows": str(rows_a_path), "group": args.group, "library": "archived",
                     "loadout": None, "log": None}
        arms["b"] = {"rows": str(rows_b_path), "group": args.group, "library": "archived",
                     "loadout": None, "log": None}
    else:
        for version, label in ((args.base_version, "a"), (args.candidate_version, "b")):
            materialize_version(library, version, workspace / "libs" / f"v{version}")
        base_dir = workspace / "libs" / f"v{args.base_version}"
        cand_dir = workspace / "libs" / f"v{args.candidate_version}"
        diff = diff_skills(base_dir, cand_dir)

        for version, label in ((args.base_version, "a"), (args.candidate_version, "b")):
            lib_dir = workspace / "libs" / f"v{version}"
            loadout_root = workspace / "loadouts" / label
            plan_arm_loadouts(
                lib_dir,
                loadout_root,
                stages=args.stages,
                client=args.loadout_client,
                model=args.model,
            )

        base_dir = workspace / "libs" / f"v{args.base_version}"
        cand_dir = workspace / "libs" / f"v{args.candidate_version}"
        rows_a_path = run_arm(
            group=args.group,
            library_dir=base_dir,
            loadout_dir=workspace / "loadouts" / "a",
            seeds=seeds,
            stages=args.stages,
            out_path=workspace / "rows" / "a.jsonl",
            log_path=workspace / "logs" / "a.log",
            workers=args.workers,
            budget_usd=args.budget,
            trace=not args.no_trace,
            model=args.model,
        )
        rows_b_path = run_arm(
            group=args.group,
            library_dir=cand_dir,
            loadout_dir=workspace / "loadouts" / "b",
            seeds=seeds,
            stages=args.stages,
            out_path=workspace / "rows" / "b.jsonl",
            log_path=workspace / "logs" / "b.log",
            workers=args.workers,
            budget_usd=args.budget,
            trace=not args.no_trace,
            model=args.model,
        )
        for label, version, path, lib_dir in (
            ("a", args.base_version, rows_a_path, base_dir),
            ("b", args.candidate_version, rows_b_path, cand_dir),
        ):
            arms[label] = {
                "group": args.group,
                "version": version,
                "library": str(lib_dir),
                "loadout": str(workspace / "loadouts" / label),
                "rows": str(path),
                "log": str(workspace / "logs" / f"{label}.log"),
            }

    rows_a = load_rows(rows_a_path)
    rows_b = load_rows(rows_b_path)
    try:
        result = evaluate(
            rows_a,
            rows_b,
            expected_keys=expected,
            require_model_usage=not args.allow_zero_cost,
        )
    except ValueError as exc:  # e.g. no shared (stage, seed) pairs at all
        print(f"[gate] cannot compare the arms: {exc}", file=sys.stderr)
        return 2
    arms["a"]["rows"] = f"{arms['a']['rows']} ({len(rows_a)} rows)"
    arms["b"]["rows"] = f"{arms['b']['rows']} ({len(rows_b)} rows)"

    if result.get("invalid"):
        print(
            "[gate] INVALID: the arms did not produce a real model-backed comparison; "
            "no ledger entry, no rollback. Fix the LLM endpoint and rerun.",
            file=sys.stderr,
        )

    harmful = (
        result["gate"].get("ci_high") is not None and result["gate"]["ci_high"] < 0
    )
    should_rollback = (
        (args.role == "validation" and not result["accept"])
        or (args.role == "eval" and harmful)
    )
    rolled_back = False
    if should_rollback and not result.get("invalid") and args.rollback_on_reject:
        admitted = current_version(library)
        if admitted is None or admitted == args.base_version:
            rollback(library, args.base_version)
            rolled_back = True
        else:
            print(
                f"[gate] not rolling back: the ledger already admits v{admitted}, "
                f"not the base v{args.base_version}",
                file=sys.stderr,
            )

    _write_report(
        report_md,
        tag=tag,
        library=Path(_rel(library)),
        base_version=args.base_version,
        candidate_version=args.candidate_version,
        seeds=seeds,
        stages=stages,
        result=result,
        diff=diff,
        arms=arms,
        rolled_back=rolled_back,
    )
    report_json.parent.mkdir(parents=True, exist_ok=True)
    report_json.write_text(
        json.dumps(
            {
                "tag": tag,
                "library": _rel(library),
                "base_version": args.base_version,
                "candidate_version": args.candidate_version,
                "seeds": list(seeds),
                "stages": list(stages),
                "diff": diff,
                "arms": arms,
                "result": result,
                "rolled_back": rolled_back,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    if not args.no_record and not result.get("invalid"):
        recorder = record_confirmation if args.role == "eval" else record_transition
        kwargs = dict(
            base_version=args.base_version,
            candidate_version=args.candidate_version,
            result=result,
            seeds=seeds,
            group=args.group,
            arms=arms,
            report=_rel(report_md),
        )
        if args.role == "validation":
            kwargs["diff"] = diff
        recorder(library, **kwargs)

    gate = result["gate"]
    print(
        f"[gate] v{args.base_version} -> v{args.candidate_version}: "
        f"{result['verdict'].upper()}  mean Δ={gate['mean_delta']:+.4f}  "
        f"95% CI [{gate['ci_low']:+.4f}, {gate['ci_high']:+.4f}]  "
        f"pairs={result['n_pairs']}/{result['n_expected_pairs']}  stages={result['n_stages']}"
    )
    print(f"[gate] reason: {result['reason']}")
    print(f"[gate] report: {_rel(report_md)}")
    if rolled_back:
        print(f"[gate] rolled library.json back to v{args.base_version}")
    if not args.no_record and not result.get("invalid"):
        print(f"[gate] ledger: {_rel(library / LEDGER_NAME)}")
    if result.get("invalid"):
        return 2
    return 0 if result["accept"] else 1


if __name__ == "__main__":
    sys.exit(main())
