#!/usr/bin/env python3
"""Paired analysis for a multi-arm block (selection methods, thinking modes).

Reads per-game JSONL rows, restricts every arm to the keys shared by all arms,
and reports:

* per-arm 3-star rate (Wilson), mean stars/rounds, credits, LLM calls, plan calls;
* exact McNemar vs a reference arm, with a stage-cluster bootstrap CI;
* the per-stage delta table.

Usage::

    python -m scripts.analyze_block \\
        --arm empty=data/runs/selection/empty.jsonl \\
        --arm ss_only=data/runs/selection/ss_only.jsonl \\
        --arm random3_a=data/runs/selection/random3_a.jsonl \\
        --ref empty --md reports/ablation/selection_block.md
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from math import comb
from pathlib import Path

from skillloop.gate import load_rows, paired_mcnemar


def valid(rows):
    return [r for r in rows if not r.get("error") and not r.get("truncated")]


def key(r):
    return (r["stage"], int(r["seed"]))


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return centre - half, centre + half


def sign_p(d10, d01):
    disc = d10 + d01
    if not disc:
        return 1.0
    tail = sum(comb(disc, i) for i in range(0, min(d10, d01) + 1)) / 2 ** disc
    return min(1.0, 2 * tail)


def cluster_ci(rows_a, rows_b, rounds=8000, seed=0):
    ia = {key(r): bool(r.get("three_star")) for r in rows_a}
    ib = {key(r): bool(r.get("three_star")) for r in rows_b}
    keys = sorted(set(ia) & set(ib))
    by_stage = defaultdict(list)
    for k in keys:
        by_stage[k[0]].append(ib[k] - ia[k])
    stages = sorted(by_stage)
    rng = random.Random(seed)
    out = []
    for _ in range(rounds):
        pick = [stages[rng.randrange(len(stages))] for _ in stages]
        out.append(sum(sum(by_stage[s]) for s in pick) /
                   sum(len(by_stage[s]) for s in pick))
    out.sort()
    return out[int(0.025 * rounds)], out[int(0.975 * rounds) - 1]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm", action="append", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--md", default=None)
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)

    raw = {}
    for item in args.arm:
        name, path = item.split("=", 1)
        raw[name] = valid(load_rows(path))
    common = None
    for rows in raw.values():
        keys = set(map(key, rows))
        common = keys if common is None else (common & keys)
    arms = {name: [r for r in rows if key(r) in common] for name, rows in raw.items()}
    order = [item.split("=", 1)[0] for item in args.arm]
    ref = args.ref

    lines = [f"# 配对分析（参考臂：`{ref}`）", ""]
    lines += ["| 臂 | n | 3★ | 3★率 | Wilson 95% | 平均星 | 回合 | credits | llm_calls | plan_calls |",
              "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|"]
    for name in order:
        rows = arms[name]
        n = len(rows)
        k = sum(bool(r.get("three_star")) for r in rows)
        lo, hi = wilson(k, n)
        stars = sum(r.get("stars") or 0 for r in rows) / n
        rounds = sum(r.get("rounds") or 0 for r in rows) / n
        credits = sum(r.get("credits") or 0 for r in rows) / n
        calls = sum(r.get("llm_calls") or 0 for r in rows) / n
        plans = sum(r.get("plan_calls") or 0 for r in rows) / n
        lines.append(f"| {name} | {n} | {k} | {k / n:.3f} | [{lo:.3f}, {hi:.3f}] | "
                     f"{stars:.3f} | {rounds:.2f} | {credits:.2f} | {calls:.1f} | {plans:.2f} |")
    lines.append("")

    lines += [f"## vs `{ref}`", "",
              "| 臂 | n | ref | arm | Δ | d10 | d01 | p(单侧) | p(双侧) | stage-cluster 95% |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    results = {}
    for name in order:
        if name == ref:
            continue
        res = paired_mcnemar(arms[ref], arms[name])
        lo, hi = cluster_ci(arms[ref], arms[name])
        lines.append(f"| {name} | {res.n} | {res.wins_a} | {res.wins_b} | {res.delta * 100:+.1f}pp | "
                     f"{res.d10} | {res.d01} | {res.p_one_sided:.4f} | {res.p_two_sided:.4f} | "
                     f"[{lo * 100:+.1f}, {hi * 100:+.1f}]pp |")
        results[name] = {**res.as_dict(), "cluster_ci": [lo, hi]}
    lines.append("")

    # per-stage table
    idx = {name: {key(r): bool(r.get("three_star")) for r in rows} for name, rows in arms.items()}
    per = defaultdict(lambda: {name: 0 for name in order} | {"n": 0})
    for k in sorted(common):
        st = k[0]
        per[st]["n"] += 1
        for name in order:
            per[st][name] += idx[name][k]
    header = "| 关 | n | " + " | ".join(order) + " |"
    lines += ["## 逐关", "", header, "|---" * (len(order) + 2) + "|"]
    for st, row in sorted(per.items(), key=lambda kv: kv[1][ref]):
        cells = " | ".join(str(row[name]) for name in order)
        lines.append(f"| {st} | {row['n']} | {cells} |")
    lines.append("")

    md = "\n".join(lines) + "\n"
    print(md)
    if args.md:
        Path(args.md).write_text(md)
    if args.json:
        Path(args.json).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
