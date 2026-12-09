#!/usr/bin/env python3
"""Four-arm library ablation analysis (paired per stage and seed).

Reads per-game JSONL rows and reports, for each pair of arms:

* pooled exact McNemar on 3★ (one-sided ``b > a`` and two-sided);
* the project's paired per-stage Δ with a t(15) 95% CI (``skillloop.gate``);
* pooled 3★ rate with a Wilson interval;
* ordinal/continuous sensitivity metrics: mean stars and objective completion;
* cost (credits) and LLM errors.

It also summarises how often each arm cited a stage-specific vs strategy skill,
which is the activation check for the placebo arm.

Usage::

    python -m scripts.analyze_ablation \\
        --arm llm_empty=data/runs/ablation/llm_empty.jsonl \\
        --arm static=data/runs/ablation/static.jsonl \\
        --arm dynamic=data/runs/ablation/dynamic.jsonl \\
        --arm placebo=data/runs/ablation/placebo.jsonl \\
        --pairs llm_empty:static,llm_empty:dynamic,static:dynamic,dynamic:placebo,llm_empty:placebo \\
        --json reports/ablation/library_ablation.json \\
        --md reports/ablation/library_ablation.md
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

from skillloop.gate import load_rows, paired_delta, paired_mcnemar


def _valid(rows):
    return [r for r in rows if not r.get("error") and not r.get("truncated")]


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def _index(rows, field):
    out = {}
    for r in _valid(rows):
        out[(r["stage"], int(r["seed"]))] = r.get(field)
    return out


def _objective_fraction(row):
    objs = row.get("objectives") or {}
    if not objs:
        return float("nan")
    return sum(1 for v in objs.values() if v) / len(objs)


def summarize(name, rows, library_layers):
    valid = _valid(rows)
    n = len(valid)
    three = sum(1 for r in valid if r.get("three_star"))
    lo, hi = _wilson(three, n)
    credits = sum(float(r.get("credits") or 0.0) for r in valid)
    stars = [int(r.get("stars") or 0) for r in valid]
    obj = [_objective_fraction(r) for r in valid]
    obj = [x for x in obj if not math.isnan(x)]
    cited_stage = cited_strat = games_cited_stage = 0
    for r in valid:
        cited = r.get("cited_skills") or []
        s = sum(1 for sid in cited if library_layers.get(sid) == "stage_specific")
        t = sum(1 for sid in cited if library_layers.get(sid) == "strategy")
        cited_stage += s
        cited_strat += t
        games_cited_stage += 1 if s else 0
    return {
        "arm": name,
        "n": n,
        "three_star": three,
        "rate": round(three / n, 4) if n else None,
        "wilson95": [round(lo, 4), round(hi, 4)] if n else None,
        "mean_stars": round(sum(stars) / n, 4) if n else None,
        "objective_completion": round(sum(obj) / len(obj), 4) if obj else None,
        "wins": sum(1 for r in valid if r.get("winner") == 0),
        "defeated_lt": sum(1 for r in valid if (r.get("objectives") or {}).get("defeated_less_than")),
        "mean_rounds": round(sum(float(r.get("rounds") or 0) for r in valid) / n, 3) if n else None,
        "llm_errors": sum(int(r.get("llm_errors") or 0) for r in valid),
        "credits": round(credits, 2),
        "credits_per_game": round(credits / n, 3) if n else None,
        "games_citing_stage_skill": games_cited_stage,
        "stage_skill_citations": cited_stage,
        "strategy_citations": cited_strat,
    }


def _stage_sets(rows, layers):
    """Stages where an arm injected at least one stage_specific skill."""
    with_ss, without = set(), set()
    for r in _valid(rows):
        injected = r.get("injected_skills") or []
        if any(layers.get(sid) == "stage_specific" for sid in injected):
            with_ss.add(r["stage"])
        else:
            without.add(r["stage"])
    return with_ss, without


def subset_mcnemar(a_rows, b_rows, stages):
    a = [r for r in a_rows if r["stage"] in stages]
    b = [r for r in b_rows if r["stage"] in stages]
    return paired_mcnemar(a, b)


def _two_proportion(a_rows, b_rows):
    """Unpaired two-proportion z test (Qoder has no temperature; seeds do not
    lock trajectories, so the paired test is not the only honest view)."""
    a, b = _valid(a_rows), _valid(b_rows)
    na, nb = len(a), len(b)
    ka = sum(1 for r in a if r.get("three_star"))
    kb = sum(1 for r in b if r.get("three_star"))
    if not na or not nb:
        return None
    p1, p2 = ka / na, kb / nb
    pool = (ka + kb) / (na + nb)
    se = math.sqrt(pool * (1 - pool) * (1 / na + 1 / nb))
    z = (p2 - p1) / se if se else 0.0
    p = math.erfc(abs(z) / math.sqrt(2))
    return {"n_a": na, "n_b": nb, "rate_a": round(p1, 4), "rate_b": round(p2, 4),
            "delta": round(p2 - p1, 4), "z": round(z, 3), "p_two_sided": round(p, 6)}


def compare(a_name, a_rows, b_name, b_rows):
    result = paired_delta(a_rows, b_rows)
    mc = paired_mcnemar(a_rows, b_rows)
    # An unpaired two-proportion test is only interpretable when both arms cover
    # the same stage mix; otherwise it compares different stage difficulties.
    stages_a = {r["stage"] for r in _valid(a_rows)}
    stages_b = {r["stage"] for r in _valid(b_rows)}
    unpaired = _two_proportion(a_rows, b_rows) if stages_a == stages_b else None
    # paired ordinal/continuous deltas (mean of per-pair differences)
    ia, ib = _index(a_rows, "stars"), _index(b_rows, "stars")
    keys = sorted(set(ia) & set(ib))
    ds = [ib[k] - ia[k] for k in keys if ia[k] is not None and ib[k] is not None]
    fa = _index(a_rows, "objectives")
    fb = _index(b_rows, "objectives")
    dobj = []
    for k in keys:
        if fa.get(k) and fb.get(k):
            x = sum(1 for v in fa[k].values() if v) / len(fa[k])
            y = sum(1 for v in fb[k].values() if v) / len(fb[k])
            dobj.append(y - x)
    return {
        "a": a_name,
        "b": b_name,
        "paired": result.as_dict(),
        "mcnemar_pooled": mc.as_dict(),
        "mean_stars_delta": round(sum(ds) / len(ds), 4) if ds else None,
        "objective_completion_delta": round(sum(dobj) / len(dobj), 4) if dobj else None,
        "n_pairs": len(keys),
        "unpaired": unpaired,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--arm", action="append", required=True, help="name=path")
    ap.add_argument("--pairs", required=True, help="a:b,c:d")
    ap.add_argument("--split-reference", default=None,
                    help="arm whose injected_skills define the with/without stage_specific split")
    ap.add_argument("--library", action="append", default=[], help="name=library.json for layer lookup")
    ap.add_argument("--json", default=None)
    ap.add_argument("--md", default=None)
    args = ap.parse_args(argv)

    arms = {}
    for item in args.arm:
        name, paths = item.split("=", 1)
        rows = []
        for path in paths.split(","):
            if path.strip():
                rows.extend(load_rows(path.strip()))
        arms[name] = rows
    layers = {}
    for item in args.library:
        name, path = item.split("=", 1)
        lib = json.loads(Path(path).read_text(encoding="utf-8"))
        for skill in lib.get("skills") or []:
            layers.setdefault(skill["skill_id"], skill.get("layer"))
    pairs = [tuple(x.split(":", 1)) for x in args.pairs.split(",") if x.strip()]
    pairs = [(a, b) for a, b in pairs if a in arms and b in arms]

    summaries = {name: summarize(name, rows, layers) for name, rows in arms.items()}
    comparisons = [compare(a, arms[a], b, arms[b]) for a, b in pairs]
    payload = {"summaries": summaries, "comparisons": comparisons}

    lines = ["# 四臂技能库消融", "", "## 汇总", "",
             "| 臂 | n | 3★ | 3★率 | Wilson 95% | 平均星 | 目标完成 | 胜 | 阵亡< | 回合 | credits | 引用 stage/strategy |",
             "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---|"]
    for name in arms:
        s = summaries[name]
        lines.append(
            f"| {name} | {s['n']} | {s['three_star']} | {s['rate']:.3f} | "
            f"[{s['wilson95'][0]:.3f}, {s['wilson95'][1]:.3f}] | {s['mean_stars']:.3f} | "
            f"{s['objective_completion']:.3f} | {s['wins']} | {s['defeated_lt']} | "
            f"{s['mean_rounds']:.2f} | {s['credits']:.1f} | "
            f"{s['stage_skill_citations']}/{s['strategy_citations']} |"
        )
    split = None
    if args.split_reference and args.split_reference in arms:
        with_ss, without = _stage_sets(arms[args.split_reference], layers)
        split = {
            "reference": args.split_reference,
            "with_stage_specific": sorted(with_ss),
            "without_stage_specific": sorted(without),
            "comparisons": [],
        }
        for a, b in pairs:
            for label, stages in (("with_stage_specific", with_ss),
                                  ("without_stage_specific", without)):
                if not stages:
                    continue
                try:
                    mc = subset_mcnemar(arms[a], arms[b], stages)
                except ValueError:
                    continue
                split["comparisons"].append({"a": a, "b": b, "subset": label,
                                             **mc.as_dict()})

    lines += ["", "## 配对检验", "",
              "| 比较 | n | A→B | Δ | d10 | d01 | McNemar p(单侧) | McNemar p(双侧) | 非配对 Δ | 非配对 p(双侧) | 平均星Δ | 目标完成Δ | 分关 t-CI |",
              "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for c in comparisons:
        p, mc = c["paired"], c["mcnemar_pooled"]
        up = c.get("unpaired")
        up_delta = f"{up['delta']:+.3f}" if up else "—"
        up_p = f"{up['p_two_sided']:.4g}" if up else "—"
        lines.append(
            f"| {c['a']} → {c['b']} | {c['n_pairs']} | "
            f"{mc['wins_a']}→{mc['wins_b']} | {mc['delta']:+.3f} | "
            f"{mc['d10']} | {mc['d01']} | {mc['p_one_sided']:.4g} | {mc['p_two_sided']:.4g} | "
            f"{up_delta} | {up_p} | "
            f"{c['mean_stars_delta']:+.3f} | {c['objective_completion_delta']:+.3f} | "
            f"[{p['ci_low']:+.3f}, {p['ci_high']:+.3f}] |"
        )
    if split:
        lines += ["", f"## 按是否注入 stage_specific 拆分（参照臂：{split['reference']}）", "",
                  f"- 有 stage_specific 的关卡（{len(split['with_stage_specific'])}）："
                  f"{', '.join(split['with_stage_specific'])}",
                  f"- 无 stage_specific 的关卡（{len(split['without_stage_specific'])}）："
                  f"{', '.join(split['without_stage_specific'])}", "",
                  "| 比较 | 子集 | n | A→B | Δ | d10 | d01 | p(单侧) | p(双侧) |",
                  "|---|---|---:|---|---:|---:|---:|---:|---:|"]
        for item in split["comparisons"]:
            lines.append(
                f"| {item['a']} → {item['b']} | {item['subset']} | {item['n']} | "
                f"{item['wins_a']}→{item['wins_b']} | {item['delta']:+.3f} | "
                f"{item['d10']} | {item['d01']} | {item['p_one_sided']:.4g} | "
                f"{item['p_two_sided']:.4g} |"
            )
    payload["stage_split"] = split

    text = "\n".join(lines) + "\n"
    print(text)
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.md:
        out = Path(args.md)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
