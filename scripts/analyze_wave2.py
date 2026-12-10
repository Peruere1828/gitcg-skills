#!/usr/bin/env python3
"""Held-out same-window analysis for the 2026-12-10 replication block.

Question: the 2026-12-09 empty/top-5 arms and the 2026-12-10 ss-only arm were
run on different days / different windows. Does the SS-only gain replicate on
held-out seeds when the arms run in the same window?

Reports:

* per-arm 3-star rate / stars / rounds (Wilson interval);
* exact McNemar for empty->ss_only (and empty->top5 / top5->ss_only when
  ``--dyn`` is given);
* the per-stage table on the shared keys;
* a stage-cluster bootstrap CI for the pooled delta (12 stages as clusters);
* the cross-day drift probe: old empty (Dec 9) vs new empty (Dec 10) on the
  shared (stage, seed) keys;
* the old (201-208) vs held-out (209-220) block comparison and the pooled
  discordant split.

Usage::

    python -m scripts.analyze_wave2 \\
        --ss data/runs/wave2/ss_only_r.jsonl \\
        --empty data/runs/wave2/empty_r.jsonl \\
        --old-ss data/runs/injection/ss_only.jsonl \\
        --old-empty data/runs/ablation2/llm_empty.jsonl \\
        --json reports/ablation/wave2_heldout.json \\
        --md reports/ablation/wave2_heldout.md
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


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / den
    return centre - half, centre + half


def key(r):
    return (r["stage"], int(r["seed"]))


def subset(rows, keys):
    return [r for r in rows if key(r) in keys]


def rate_table(arms):
    lines = [
        "| 臂 | n | 3★ | 3★率 | Wilson 95% | 平均星 | 平均回合 | credits |",
        "|---|---:|---:|---:|---|---:|---:|---:|",
    ]
    for name, rows in arms.items():
        n = len(rows)
        k = sum(bool(r.get("three_star")) for r in rows)
        lo, hi = wilson(k, n)
        stars = sum(r.get("stars") or 0 for r in rows) / n
        rounds = sum(r.get("rounds") or 0 for r in rows) / n
        credits = sum(r.get("credits") or 0 for r in rows)
        lines.append(f"| {name} | {n} | {k} | {k / n:.3f} | "
                     f"[{lo:.3f}, {hi:.3f}] | {stars:.3f} | {rounds:.2f} | {credits:.1f} |")
    return lines


def cluster_ci(rows_a, rows_b, rounds=8000, seed=0):
    """Bootstrap stages (clusters), not games: stages are the unit of inference."""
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


def mcnemar_row(a_name, a_rows, b_name, b_rows):
    res = paired_mcnemar(a_rows, b_rows)
    return (f"| {a_name} → {b_name} | {res.n} | {res.wins_a}→{res.wins_b} | "
            f"{res.delta * 100:+.1f}pp | {res.d10} | {res.d01} | "
            f"{res.p_one_sided:.4f} | {res.p_two_sided:.4f} |"), res


def sign_p(d10, d01):
    disc = d10 + d01
    if not disc:
        return 1.0
    tail = sum(comb(disc, i) for i in range(0, min(d10, d01) + 1)) / 2 ** disc
    return min(1.0, 2 * tail)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ss", required=True)
    ap.add_argument("--empty", required=True)
    ap.add_argument("--dyn", default=None)
    ap.add_argument("--old-ss", default=None)
    ap.add_argument("--old-empty", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--md", default=None)
    args = ap.parse_args(argv)

    ss_raw = valid(load_rows(args.ss))
    empty_raw = valid(load_rows(args.empty))
    dyn_raw = valid(load_rows(args.dyn)) if args.dyn else []

    common = set(map(key, ss_raw)) & set(map(key, empty_raw))
    if args.dyn:
        common &= set(map(key, dyn_raw))
    ss = subset(ss_raw, common)
    empty = subset(empty_raw, common)
    dyn = subset(dyn_raw, common) if args.dyn else []

    arms = {"llm_empty": empty, "ss_only": ss}
    if args.dyn:
        arms = {"llm_empty": empty, "dynamic top5": dyn, "ss_only": ss}

    lines = ["# Held-out same-window check (seeds 209–220, 12 stages)", ""]
    lines += ["## 汇总", ""] + rate_table(arms) + [""]

    lines += ["## 配对检验", "",
              "| 比较 | n | A→B | Δ | d10 | d01 | p(单侧) | p(双侧) |",
              "|---|---:|---|---:|---:|---:|---:|---:|"]
    results = {}
    pairs = [("llm_empty", empty, "ss_only", ss)]
    if args.dyn:
        pairs.insert(0, ("llm_empty", empty, "dynamic top5", dyn))
        pairs.append(("dynamic top5", dyn, "ss_only", ss))
    res = None
    for a_name, a_rows, b_name, b_rows in pairs:
        line, r = mcnemar_row(a_name, a_rows, b_name, b_rows)
        lines.append(line)
        results[f"{a_name}->{b_name}"] = r.as_dict()
        if b_name == "ss_only" and a_name == "llm_empty":
            res = r
    lines.append("")

    lo, hi = cluster_ci(empty, ss)
    lines.append(f"- empty → ss_only stage-cluster bootstrap 95% CI: "
                 f"[{lo * 100:+.1f}pp, {hi * 100:+.1f}pp] (12 stage clusters, "
                 f"point {res.delta * 100:+.1f}pp)")
    if args.dyn:
        lo2, hi2 = cluster_ci(empty, dyn)
        r2 = paired_mcnemar(empty, dyn)
        lines.append(f"- empty → top5 stage-cluster bootstrap 95% CI: "
                     f"[{lo2 * 100:+.1f}pp, {hi2 * 100:+.1f}pp] (point {r2.delta * 100:+.1f}pp)")
    lines.append("")

    idx = {
        "empty": {key(r): bool(r.get("three_star")) for r in empty},
        "ss": {key(r): bool(r.get("three_star")) for r in ss},
        "dyn": {key(r): bool(r.get("three_star")) for r in dyn},
    }
    per = defaultdict(lambda: [0, 0, 0, 0])
    for k in sorted(idx["empty"]):
        st = k[0]
        per[st][0] += idx["empty"][k]
        per[st][1] += idx["dyn"].get(k, False)
        per[st][2] += idx["ss"][k]
        per[st][3] += 1
    if args.dyn:
        lines += ["## 逐关（同一窗口）", "",
                  "| 关 | n | empty | top5 | ss_only | Δss | Δ5 |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for st, (e, d, s, n) in sorted(per.items(), key=lambda kv: kv[1][2] - kv[1][0]):
            lines.append(f"| {st} | {n} | {e} | {d} | {s} | {s - e:+d} | {d - e:+d} |")
    else:
        lines += ["## 逐关（同一窗口）", "",
                  "| 关 | n | empty | ss_only | Δss |",
                  "|---|---:|---:|---:|---:|"]
        for st, (e, _d, s, n) in sorted(per.items(), key=lambda kv: kv[1][2] - kv[1][0]):
            lines.append(f"| {st} | {n} | {e} | {s} | {s - e:+d} |")
    lines.append("")

    baseline = {st: v[0] / v[3] for st, v in per.items()}
    gains = {st: (v[2] - v[0]) / v[3] for st, v in per.items()}
    mx = sum(baseline.values()) / len(baseline)
    my = sum(gains.values()) / len(gains)
    num = sum((baseline[s] - mx) * (gains[s] - my) for s in baseline)
    den = (sum((baseline[s] - mx) ** 2 for s in baseline) *
           sum((gains[s] - my) ** 2 for s in gains)) ** 0.5
    lines.append(f"- 逐关增益 vs 空库基线的相关：r = {num / den if den else 0:+.2f}")
    lines.append("")

    if args.old_ss and args.old_empty:
        old_ss_rows = valid(load_rows(args.old_ss))
        old_empty_rows = valid(load_rows(args.old_empty))
        res_old = paired_mcnemar(old_empty_rows, old_ss_rows)
        lo_o, hi_o = cluster_ci(old_empty_rows, old_ss_rows)
        # per-stage replication correlation
        io = {key(r): bool(r.get("three_star")) for r in old_empty_rows}
        iso = {key(r): bool(r.get("three_star")) for r in old_ss_rows}
        by_o = defaultdict(lambda: [0, 0, 0])
        for k in set(io) & set(iso):
            by_o[k[0]][0] += io[k]
            by_o[k[0]][1] += iso[k]
            by_o[k[0]][2] += 1
        g_old = {s: (v[1] - v[0]) / v[2] for s, v in by_o.items()}
        shared_stages = sorted(set(g_old) & set(gains))
        xs = [g_old[s] for s in shared_stages]
        ys = [gains[s] for s in shared_stages]
        mx2 = sum(xs) / len(xs)
        my2 = sum(ys) / len(ys)
        num2 = sum((x - mx2) * (y - my2) for x, y in zip(xs, ys))
        den2 = (sum((x - mx2) ** 2 for x in xs) * sum((y - my2) ** 2 for y in ys)) ** 0.5
        r_stage = num2 / den2 if den2 else 0.0
        lines += ["## 两个种子块", "",
                  "| 块 | n | empty | ss_only | Δ | d10 | d01 | p(单侧) | stage-cluster 95% |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---|",
                  f"| 201–208（跨日） | {res_old.n} | {res_old.wins_a} | {res_old.wins_b} | "
                  f"{res_old.delta * 100:+.1f}pp | {res_old.d10} | {res_old.d01} | "
                  f"{res_old.p_one_sided:.4f} | [{lo_o * 100:+.1f}, {hi_o * 100:+.1f}]pp |",
                  f"| 209–220（同窗口） | {res.n} | {res.wins_a} | {res.wins_b} | "
                  f"{res.delta * 100:+.1f}pp | {res.d10} | {res.d01} | "
                  f"{res.p_one_sided:.4f} | [{lo * 100:+.1f}, {hi * 100:+.1f}]pp |", ""]
        d10s = res_old.d10 + res.d10
        d01s = res_old.d01 + res.d01
        disc = d10s + d01s
        split = d01s / disc
        pdisc = disc / (res_old.n + res.n)
        z = 1.96
        den3 = 1 + z * z / disc
        centre = (split + z * z / (2 * disc)) / den3
        half = z * ((split * (1 - split) / disc + z * z / (4 * disc * disc)) ** 0.5) / den3
        lines.append(f"- 两块合计：{res_old.n + res.n} 对，d10={d10s} / d01={d01s}，"
                     f"不一致对里 ss_only 占 {split:.3f}（95% CI [{centre - half:.3f}, {centre + half:.3f}]）；"
                     f"不一致率 {pdisc:.3f} → 折合效应 **{pdisc * (2 * split - 1) * 100:+.1f}pp**"
                     f"（95% CI [{pdisc * (2 * (centre - half) - 1) * 100:+.1f}, "
                     f"{pdisc * (2 * (centre + half) - 1) * 100:+.1f}]pp）；合并符号检验双侧 p={sign_p(d10s, d01s):.4f}")
        lines.append(f"- 逐关效应（原 201–208 vs 复制 209–220）相关：r = {r_stage:+.2f}（{len(shared_stages)} 关）")
        lines.append("")
        results["blocks"] = {
            "old": res_old.as_dict(), "heldout": res.as_dict(),
            "pooled_d10": d10s, "pooled_d01": d01s,
            "pooled_split": split, "pooled_effect_pp": pdisc * (2 * split - 1) * 100,
            "stage_corr": r_stage,
        }

    if args.old_empty:
        old = valid(load_rows(args.old_empty))
        io = {key(r): bool(r.get("three_star")) for r in old}
        shared = sorted(set(io) & set(idx["empty"]))
        d10 = sum(1 for k in shared if io[k] and not idx["empty"][k])
        d01 = sum(1 for k in shared if idx["empty"][k] and not io[k])
        n = len(shared)
        old_k = sum(1 for k in shared if io[k])
        new_k = sum(1 for k in shared if idx["empty"][k])
        lines += ["## 跨日漂移探针（同一臂、同一 (关, seed)）", "",
                  f"`llm_empty` 在 seeds 209–212 上重跑：Dec 9 {old_k}/{n} → Dec 10 {new_k}/{n}，"
                  f"d10={d10} / d01={d01}，符号检验双侧 p={sign_p(d10, d01):.3f}。", "",
                  "同一臂、同一关卡同一个种子，只差一天；差异 = 采样噪声 + provider 漂移。", ""]
        results["drift_empty_209_212"] = {
            "n": n, "old_wins": old_k, "new_wins": new_k,
            "d10": d10, "d01": d01, "p": sign_p(d10, d01),
        }

    md = "\n".join(lines) + "\n"
    print(md)
    if args.md:
        Path(args.md).write_text(md)
    if args.json:
        Path(args.json).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
