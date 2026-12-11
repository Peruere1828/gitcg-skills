#!/usr/bin/env python3
"""Pooled content-specificity analysis: ss_only vs placebo (and vs empty).

Blocks:
  A: seeds 213-220 (96 pairs)  -- data/runs/wave2/{ss_only_r,ss_placebo_r,empty_r}
  B: seeds 221-232 (144 pairs) -- data/runs/wave2/{ss_only_b,ss_placebo_b,empty_b}

Reports per-block and pooled exact McNemar (discordant pairs add across blocks,
which is the stratified test), a stage-cluster bootstrap CI on the pooled
pairs, and the per-stage table.

Usage::

    python -m scripts.analyze_placebo \\
        --ss-a ... --pl-a ... --empty-a ... \\
        --ss-b ... --pl-b ... [--empty-b ...] \\
        --md reports/ablation/wave2_placebo.md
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


def sign_p(d10, d01):
    disc = d10 + d01
    if not disc:
        return 1.0
    tail = sum(comb(disc, i) for i in range(0, min(d10, d01) + 1)) / 2 ** disc
    return min(1.0, 2 * tail)


def cluster_ci(ia, ib, rounds=8000, seed=0):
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
    for name in ("ss-a", "pl-a", "empty-a", "ss-b", "pl-b", "empty-b"):
        ap.add_argument(f"--{name}", default=None)
    ap.add_argument("--md", default=None)
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)

    def load(path):
        return valid(load_rows(path)) if path else []

    blocks = {
        "A (213–220)": {
            "ss": load(args.ss_a), "pl": load(args.pl_a), "empty": load(args.empty_a),
        },
        "B (221–232)": {
            "ss": load(args.ss_b), "pl": load(args.pl_b), "empty": load(args.empty_b),
        },
    }

    lines = ["# 内容特异性：ss_only vs placebo（两块合并）", ""]
    lines += ["| 块 | 臂 | n | 3★ | 率 |", "|---|---|---:|---:|---:|"]
    for bname, b in blocks.items():
        for arm, label in (("empty", "空库"), ("ss", "ss_only（正确文本）"),
                           ("pl", "placebo（同 id/长度、跨关换文本）")):
            rows = b[arm]
            if not rows:
                continue
            k = sum(bool(r.get("three_star")) for r in rows)
            lines.append(f"| {bname} | {label} | {len(rows)} | {k} | {k / len(rows):.3f} |")
    lines.append("")

    # per-block ss vs placebo
    lines += ["## ss_only vs placebo", "",
              "| 块 | n | ss | placebo | Δ | d10(ss赢) | d01(placebo赢) | p(单侧) | p(双侧) |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    tot_d10 = tot_d01 = tot_n = 0
    for bname, b in blocks.items():
        if not b["ss"] or not b["pl"]:
            continue
        r = paired_mcnemar(b["ss"], b["pl"])  # a=ss, b=placebo -> H1 placebo>ss
        lines.append(f"| {bname} | {r.n} | {r.wins_a} | {r.wins_b} | {(r.wins_a - r.wins_b) / r.n * 100:+.1f}pp | "
                     f"{r.d10} | {r.d01} | {r.p_one_sided:.4f} | {r.p_two_sided:.4f} |")
        tot_d10 += r.d10
        tot_d01 += r.d01
        tot_n += r.n
    lines.append("")

    disc = tot_d10 + tot_d01
    split = tot_d10 / disc if disc else 0.5
    z = 1.96
    den = 1 + z * z / disc
    centre = (split + z * z / (2 * disc)) / den
    half = z * ((split * (1 - split) / disc + z * z / (4 * disc * disc)) ** 0.5) / den
    lines.append(f"- 合并 {tot_n} 对：不一致对 d10={tot_d10}（ss 赢）/ d01={tot_d01}（placebo 赢），"
                 f"ss 占比 {split:.3f}（95% CI [{centre - half:.3f}, {centre + half:.3f}]）；"
                 f"合并符号检验双侧 p={sign_p(tot_d10, tot_d01):.4f}")
    # pooled stage-cluster CI over ss-placebo pairs from both blocks
    ia, ib = {}, {}
    for b in blocks.values():
        for r in b["ss"]:
            ia[key(r)] = bool(r.get("three_star"))
        for r in b["pl"]:
            ib[key(r)] = bool(r.get("three_star"))
    lo, hi = cluster_ci(ib, ia)  # ss - placebo
    pdisc = disc / tot_n if tot_n else 0
    lines.append(f"- 12 关聚类 bootstrap 95% CI：**[{lo * 100:+.1f}pp, {hi * 100:+.1f}pp]**"
                 f"（不一致率 {pdisc:.3f}，点估计 {pdisc * (2 * split - 1) * 100:+.1f}pp）")
    lines.append("")

    # ss vs empty, per block and pooled
    lines += ["## ss_only vs 空库", "",
              "| 块 | n | 空库 | ss | Δ | d10(空库) | d01(ss) | p(单侧) | p(双侧) |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    e_d10 = e_d01 = e_n = 0
    for bname, b in blocks.items():
        if not b["ss"] or not b["empty"]:
            continue
        r = paired_mcnemar(b["empty"], b["ss"])  # H1 ss>empty
        lines.append(f"| {bname} | {r.n} | {r.wins_a} | {r.wins_b} | {r.delta * 100:+.1f}pp | "
                     f"{r.d10} | {r.d01} | {r.p_one_sided:.4f} | {r.p_two_sided:.4f} |")
        e_d10 += r.d10
        e_d01 += r.d01
        e_n += r.n
    if e_n:
        lines.append("")
        lines.append(f"- 合并 {e_n} 对：d10={e_d10} / d01={e_d01}，"
                     f"合并符号检验双侧 p={sign_p(e_d10, e_d01):.4f}")
    lines.append("")

    # placebo vs empty (anchor)
    lines += ["## placebo vs 空库（锚点）", "",
              "| 块 | n | 空库 | placebo | Δ | p(单侧) | p(双侧) |", "|---|---:|---:|---:|---:|---:|---:|"]
    p_d10 = p_d01 = p_n = 0
    for bname, b in blocks.items():
        if not b["pl"] or not b["empty"]:
            continue
        r = paired_mcnemar(b["empty"], b["pl"])
        lines.append(f"| {bname} | {r.n} | {r.wins_a} | {r.wins_b} | {r.delta * 100:+.1f}pp | "
                     f"{r.p_one_sided:.4f} | {r.p_two_sided:.4f} |")
        p_d10 += r.d10
        p_d01 += r.d01
        p_n += r.n
    if p_n:
        lines.append("")
        lines.append(f"- 合并 {p_n} 对：d10={p_d10} / d01={p_d01}，"
                     f"合并符号检验双侧 p={sign_p(p_d10, p_d01):.4f}")
    lines.append("")

    # per-stage pooled deltas
    ss_all = {key(r): bool(r.get("three_star")) for b in blocks.values() for r in b["ss"]}
    pl_all = {key(r): bool(r.get("three_star")) for b in blocks.values() for r in b["pl"]}
    em_all = {key(r): bool(r.get("three_star")) for b in blocks.values() for r in b["empty"]}
    per = defaultdict(lambda: [0, 0, 0, 0, 0])
    for k in sorted(set(ss_all) & set(pl_all)):
        per[k[0]][0] += ss_all[k]
        per[k[0]][1] += pl_all[k]
        per[k[0]][2] += 1
    for k in set(em_all):
        if k in set(ss_all):
            per[k[0]][3] += em_all[k]
            per[k[0]][4] += 1
    lines += ["## 逐关（合并两块）", "",
              "| 关 | n | ss | placebo | Δ(ss−pl) | 空库 n | 空库 |", "|---|---:|---:|---:|---:|---:|---:|"]
    for st, (s, p, n, e, en) in sorted(per.items(), key=lambda kv: kv[1][0] - kv[1][1]):
        lines.append(f"| {st} | {n} | {s} | {p} | {s - p:+d} | {en} | {e} |")
    lines.append("")

    md = "\n".join(lines) + "\n"
    print(md)
    if args.md:
        Path(args.md).write_text(md)
    if args.json:
        Path(args.json).write_text(json.dumps({
            "ss_vs_placebo": {"n": tot_n, "d10": tot_d10, "d01": tot_d01,
                              "split": split, "split_ci": [centre - half, centre + half],
                              "p_two_sided": sign_p(tot_d10, tot_d01)},
            "ss_vs_empty": {"n": e_n, "d10": e_d10, "d01": e_d01,
                            "p_two_sided": sign_p(e_d10, e_d01) if e_n else None},
            "placebo_vs_empty": {"n": p_n, "d10": p_d10, "d01": p_d01,
                                 "p_two_sided": sign_p(p_d10, p_d01) if p_n else None},
        }, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
