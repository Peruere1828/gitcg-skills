#!/usr/bin/env python3
"""Standalone paired-summary analysis for hy4-flash replication arms.

Reads per-game JSONL rows written by ``skillloop.run``.  For each arm it drops
rows with a truthy ``error`` or ``truncated`` flag, then restricts every arm to
the ``(stage, int(seed))`` keys shared by all arms (the same pairing rule as
``scripts/analyze_block.py``).  Reports:

* per-arm 3-star rate (Wilson 95% CI), mean stars/rounds, cost/time/LLM usage;
* pairing diagnostics (invalid and dropped rows);
* pairwise exact McNemar tests (``skillloop.gate.paired_mcnemar``) plus a
  stage-cluster bootstrap 95% CI (8000 resamples, seed=0);
* a per-stage 3-star count table.

No network or LLM calls; no input data is modified.

Usage::

    python -m scripts.summarize_hy4 \\
        --arm empty=data/runs/selection/empty.jsonl \\
        --arm ss_only=data/runs/selection/ss_only.jsonl \\
        --arm random3_a=data/runs/selection/random3_a.jsonl \\
        --arm random3_b=data/runs/selection/random3_b.jsonl \\
        --arm all40=data/runs/selection/all40.jsonl \\
        --ref empty --md /tmp/summary.md --json /tmp/summary.json

By default every non-reference arm is compared against ``--ref``.  Repeatable
``--pair a:b`` overrides that list; in a pair, ``a`` is A and ``b`` is B,
``delta``/cluster CI are B - A, ``d10`` counts A-wins/B-losses, ``d01`` counts
B-wins/A-losses, and the one-sided p tests H1: B > A.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from skillloop.gate import load_rows, paired_mcnemar


def valid_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if not r.get("error") and not r.get("truncated")]


def row_key(row: dict[str, Any]) -> tuple[str, int]:
    return (row["stage"], int(row["seed"]))


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return centre - half, centre + half


def cluster_ci(
    rows_a: list[dict[str, Any]],
    rows_b: list[dict[str, Any]],
    rounds: int = 8000,
    seed: int = 0,
) -> tuple[float, float]:
    """Stage-cluster bootstrap 95% CI for rate(B) - rate(A)."""
    ia = {row_key(r): bool(r.get("three_star")) for r in rows_a}
    ib = {row_key(r): bool(r.get("three_star")) for r in rows_b}
    keys = sorted(set(ia) & set(ib))
    by_stage: dict[str, list[int]] = defaultdict(list)
    for k in keys:
        by_stage[k[0]].append(int(ib[k]) - int(ia[k]))
    stages = sorted(by_stage)
    if not stages:
        return 0.0, 0.0
    rng = random.Random(seed)
    out: list[float] = []
    for _ in range(rounds):
        pick = [stages[rng.randrange(len(stages))] for _ in stages]
        out.append(
            sum(sum(by_stage[s]) for s in pick)
            / sum(len(by_stage[s]) for s in pick)
        )
    out.sort()
    return out[int(0.025 * rounds)], out[int(0.975 * rounds) - 1]


def uniq(rows: list[dict[str, Any]], field: str) -> list[str]:
    return sorted({str(r[field]) for r in rows if r.get(field) not in (None, "")})


def num(row: dict[str, Any], field: str) -> float:
    value = row.get(field)
    return float(value) if value not in (None, "") else 0.0


def summarize_arm(
    name: str,
    path: str,
    raw_rows: list[dict[str, Any]],
    invalid: list[dict[str, Any]],
    valid: list[dict[str, Any]],
    paired_rows: list[dict[str, Any]],
    dropped_not_common: int,
) -> dict[str, Any]:
    n = len(paired_rows)
    three_star = sum(bool(r.get("three_star")) for r in paired_rows)
    rate = three_star / n if n else 0.0
    lo, hi = wilson(three_star, n)
    mean = lambda field: (sum(num(r, field) for r in paired_rows) / n) if n else 0.0
    total = lambda field: sum(num(r, field) for r in paired_rows)
    cost_total = sum(float(r.get("cost_usd") or 0.0) for r in paired_rows)
    seconds_total = total("seconds")
    llm_seconds_total = total("llm_seconds")
    llm_calls_total = total("llm_calls")
    plan_calls_total = total("plan_calls")
    llm_errors_total = int(total("llm_errors"))
    notes_rows = paired_rows if paired_rows else (valid if valid else raw_rows)
    return {
        "name": name,
        "path": str(path),
        "n": n,
        "three_star": three_star,
        "rate": rate,
        "wilson": [lo, hi],
        "mean_stars": mean("stars"),
        "mean_rounds": mean("rounds"),
        "cost_usd_total": cost_total,
        "cost_usd_per_game": cost_total / n if n else 0.0,
        "seconds_total": seconds_total,
        "seconds_per_game": seconds_total / n if n else 0.0,
        "llm_seconds_total": llm_seconds_total,
        "llm_seconds_per_game": llm_seconds_total / n if n else 0.0,
        "llm_calls_total": llm_calls_total,
        "llm_calls_per_game": llm_calls_total / n if n else 0.0,
        "plan_calls_total": plan_calls_total,
        "plan_calls_per_game": plan_calls_total / n if n else 0.0,
        "llm_errors": llm_errors_total,
        "models": uniq(notes_rows, "model"),
        "providers": uniq(notes_rows, "provider"),
        "raw_rows": len(raw_rows),
        "invalid_error": sum(1 for r in raw_rows if r.get("error")),
        "invalid_truncated": sum(1 for r in raw_rows if r.get("truncated")),
        "invalid_rows": len(invalid),
        "dropped_not_common": dropped_not_common,
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--arm",
        action="append",
        required=True,
        metavar="NAME=PATH",
        help="arm name and per-game JSONL path (repeatable)",
    )
    ap.add_argument(
        "--ref",
        default=None,
        help="reference arm name; required unless --pair is given",
    )
    ap.add_argument(
        "--pair",
        action="append",
        default=[],
        metavar="A:B",
        help="comparison pair A:B; repeatable and overrides --ref comparisons",
    )
    ap.add_argument("--md", default=None, help="write markdown to this path")
    ap.add_argument("--json", default=None, help="write structured JSON to this path")
    args = ap.parse_args(argv)

    order: list[str] = []
    paths: dict[str, str] = {}
    raw: dict[str, list[dict[str, Any]]] = {}
    for item in args.arm:
        if "=" not in item:
            ap.error(f"--arm must be NAME=PATH, got {item!r}")
        name, path = item.split("=", 1)
        if not name:
            ap.error(f"empty arm name in {item!r}")
        if name in raw:
            ap.error(f"duplicate arm name {name!r}")
        order.append(name)
        paths[name] = path
        raw[name] = load_rows(path)

    if not args.pair and not args.ref:
        ap.error("--ref is required when no --pair is given")
    if args.ref is not None and args.ref not in raw:
        ap.error(f"--ref {args.ref!r} is not one of the --arm names {order}")

    pairs: list[tuple[str, str]] = []
    if args.pair:
        for spec in args.pair:
            if ":" not in spec:
                ap.error(f"--pair must be A:B, got {spec!r}")
            a, b = spec.split(":", 1)
            if a not in raw or b not in raw:
                ap.error(f"--pair {spec!r} references an unknown arm")
            pairs.append((a, b))
    else:
        assert args.ref is not None
        pairs = [(args.ref, name) for name in order if name != args.ref]

    invalid: dict[str, list[dict[str, Any]]] = {}
    valid: dict[str, list[dict[str, Any]]] = {}
    for name in order:
        invalid[name] = [
            r for r in raw[name] if r.get("error") or r.get("truncated")
        ]
        valid[name] = valid_rows(raw[name])

    common: set[tuple[str, int]] | None = None
    for name in order:
        keys = set(map(row_key, valid[name]))
        common = keys if common is None else (common & keys)
    assert common is not None
    arms = {
        name: [r for r in valid[name] if row_key(r) in common] for name in order
    }

    summaries: dict[str, dict[str, Any]] = {}
    for name in order:
        summaries[name] = summarize_arm(
            name,
            paths[name],
            raw[name],
            invalid[name],
            valid[name],
            arms[name],
            dropped_not_common=len(valid[name]) - len(arms[name]),
        )

    comparisons: list[dict[str, Any]] = []
    for a, b in pairs:
        res = paired_mcnemar(arms[a], arms[b])
        ci_lo, ci_hi = cluster_ci(arms[a], arms[b])
        comparisons.append(
            {
                "pair": f"{a}:{b}",
                "a": a,
                "b": b,
                "n": res.n,
                "wins_a": res.wins_a,
                "wins_b": res.wins_b,
                "delta": res.delta,
                "delta_pp": res.delta * 100.0,
                "d10": res.d10,
                "d01": res.d01,
                "p_one_sided": res.p_one_sided,
                "p_two_sided": res.p_two_sided,
                "cluster_ci": [ci_lo, ci_hi],
                "cluster_ci_pp": [ci_lo * 100.0, ci_hi * 100.0],
                "note": (
                    f"delta/CI = rate({b}) - rate({a}); d10 = {a} wins & {b} loses; "
                    f"d01 = {b} wins & {a} loses; p(one-sided) tests H1: {b} > {a}"
                ),
            }
        )

    idx = {
        name: {row_key(r): bool(r.get("three_star")) for r in rows}
        for name, rows in arms.items()
    }
    per: dict[str, dict[str, Any]] = {}
    for k in sorted(common):
        stage = k[0]
        if stage not in per:
            per[stage] = {"n": 0, "three_star": {name: 0 for name in order}}
        per[stage]["n"] += 1
        for name in order:
            per[stage]["three_star"][name] += int(idx[name][k])

    totals = {
        "arms": len(order),
        "games": sum(s["n"] for s in summaries.values()),
        "cost_usd": sum(s["cost_usd_total"] for s in summaries.values()),
        "seconds": sum(s["seconds_total"] for s in summaries.values()),
        "llm_seconds": sum(s["llm_seconds_total"] for s in summaries.values()),
        "llm_calls": sum(s["llm_calls_total"] for s in summaries.values()),
        "plan_calls": sum(s["plan_calls_total"] for s in summaries.values()),
        "llm_errors": sum(s["llm_errors"] for s in summaries.values()),
        "invalid_rows": sum(s["invalid_rows"] for s in summaries.values()),
    }

    report = {
        "ref": args.ref,
        "arms_order": order,
        "common_pairs": len(common),
        "arms": summaries,
        "comparisons": comparisons,
        "per_stage": per,
        "totals": totals,
    }

    lines: list[str] = []
    if args.ref:
        lines += [f"# hy4 配对分析（参考臂：`{args.ref}`）", ""]
    else:
        lines += ["# hy4 配对分析", ""]
    lines += [
        "| 臂 | n | 3★ | 3★率 | Wilson 95% | 平均星 | 回合 | cost总($) | $/局 | 秒/局 | llm秒/局 | llm调用/局 | plan调用/局 | llm错误 |",
        "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in order:
        s = summaries[name]
        lines.append(
            f"| {name} | {s['n']} | {s['three_star']} | {s['rate']:.3f} | "
            f"[{s['wilson'][0]:.3f}, {s['wilson'][1]:.3f}] | "
            f"{s['mean_stars']:.3f} | {s['mean_rounds']:.2f} | "
            f"{s['cost_usd_total']:.4f} | {s['cost_usd_per_game']:.4f} | "
            f"{s['seconds_per_game']:.1f} | {s['llm_seconds_per_game']:.1f} | "
            f"{s['llm_calls_per_game']:.1f} | {s['plan_calls_per_game']:.2f} | "
            f"{s['llm_errors']} |"
        )
    lines.append("")

    lines += [
        "## 数据清洗",
        "",
        "| 臂 | 原始行 | error | truncated | 无效合计 | 非共同键剔除 | 配对后 n |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name in order:
        s = summaries[name]
        lines.append(
            f"| {name} | {s['raw_rows']} | {s['invalid_error']} | "
            f"{s['invalid_truncated']} | {s['invalid_rows']} | "
            f"{s['dropped_not_common']} | {s['n']} |"
        )
    lines.append("")

    lines += ["## 模型与 provider", ""]
    for name in order:
        s = summaries[name]
        models = ", ".join(s["models"]) or "—"
        providers = ", ".join(s["providers"]) or "—"
        lines.append(f"- `{name}`: model={models}; provider={providers}")
    lines.append("")

    if comparisons:
        lines += [
            "## 配对比较",
            "",
            "A→B：Δ 与 stage-cluster 95% CI 为 B−A；"
            "d10 = A 胜 B 负；d01 = B 胜 A 负；p(单侧) 检验 H1: B > A。",
            "",
            "| A→B | n | A胜 | B胜 | Δ | d10 | d01 | p(单侧) | p(双侧) | stage-cluster 95% |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
        for c in comparisons:
            lines.append(
                f"| {c['a']}→{c['b']} | {c['n']} | {c['wins_a']} | {c['wins_b']} | "
                f"{c['delta_pp']:+.1f}pp | {c['d10']} | {c['d01']} | "
                f"{c['p_one_sided']:.4f} | {c['p_two_sided']:.4f} | "
                f"[{c['cluster_ci_pp'][0]:+.1f}, {c['cluster_ci_pp'][1]:+.1f}]pp |"
            )
        lines.append("")

    sort_arm = args.ref if args.ref in arms else order[0]
    header = "| 关 | n | " + " | ".join(order) + " |"
    lines += [
        "## 逐关 3★ 数",
        "",
        header,
        "|---" * (len(order) + 2) + "|",
    ]
    for stage, row in sorted(
        per.items(), key=lambda kv: kv[1]["three_star"][sort_arm]
    ):
        cells = " | ".join(str(row["three_star"][name]) for name in order)
        lines.append(f"| {stage} | {row['n']} | {cells} |")
    lines += [
        "",
        f"总计：{totals['arms']} 臂，{totals['games']} 局，"
        f"cost=${totals['cost_usd']:.4f}，"
        f"time={totals['seconds']:.1f}s（llm {totals['llm_seconds']:.1f}s），"
        f"llm_calls={totals['llm_calls']:.0f}，"
        f"plan_calls={totals['plan_calls']:.0f}，"
        f"llm_errors={totals['llm_errors']}。",
    ]
    md = "\n".join(lines) + "\n"
    print(md)
    if args.md:
        md_path = Path(args.md)
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(md, encoding="utf-8")
    if args.json:
        json_path = Path(args.json)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
