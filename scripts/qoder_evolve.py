#!/usr/bin/env python3
"""Build a Qoder evidence bundle and run the workspace-only evolution analyst.

This script is deliberately read-only for the skill library and the admission
ledger. It packages a training run (per-stage statistics, representative traces,
the current skills, stage rules/decks and gate history), then invokes
``tools/qoder/evolve.mjs``. Qoder may inspect the workspace and run scripted
``npc.eval`` experiments; it writes one proposal JSON. The deterministic gate
still decides admission.

Usage::

    python -m scripts.qoder_evolve \
        --rows data/runs/evo_r6_train_s26-30.jsonl \
        --library data/skills/dyn_v4 \
        --tag evo_r6

    # bundle only (no Qoder call)
    python -m scripts.qoder_evolve --rows ... --bundle-only
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

REPO = Path(__file__).resolve().parents[1]
DEFAULT_PY = "/home/ubuntuaaa/miniconda3/envs/gitcg-skill/bin/python"
MAX_TRACE_CHARS = 12_000


def _rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _valid(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in rows if not row.get("error") and not row.get("truncated")]


def _library_summary(root: Path) -> dict[str, Any]:
    path = root / "library.json"
    if not path.exists():
        return {"root": str(root), "exists": False}
    payload = json.loads(path.read_text(encoding="utf-8"))
    skills = payload.get("skills") or []
    compact = []
    for skill in skills:
        compact.append(
            {
                "skill_id": skill.get("skill_id"),
                "layer": skill.get("layer"),
                "stage": skill.get("stage"),
                "skill_name": skill.get("skill_name"),
                "description": str(skill.get("description") or "")[:300],
                "replaces": skill.get("replaces"),
            }
        )
    return {
        "root": str(root),
        "exists": True,
        "library_version": payload.get("library_version"),
        "n_skills": len(compact),
        "skills": compact,
    }


def _admission_summary(root: Path) -> dict[str, Any]:
    path = root / "admission.json"
    if not path.exists():
        return {"exists": False}
    payload = json.loads(path.read_text(encoding="utf-8"))
    transitions = payload.get("transitions") or []
    return {
        "exists": True,
        "current": payload.get("current"),
        "baseline": payload.get("baseline"),
        "n_transitions": len(transitions),
        "recent": [
            {
                "from": item.get("from"),
                "to": item.get("to"),
                "accepted": item.get("accepted"),
                "reason": str(item.get("reason") or "")[:300],
                "n_pairs": item.get("n_pairs"),
                "n_stages": item.get("n_stages"),
            }
            for item in transitions[-5:]
        ],
    }


def _one_row(row: dict[str, Any]) -> dict[str, Any]:
    trace = row.get("trace") or []
    if not isinstance(trace, list):
        trace = [str(trace)]
    rendered = "\n".join(str(line) for line in trace)
    if len(rendered) > MAX_TRACE_CHARS:
        rendered = rendered[:MAX_TRACE_CHARS] + "\n… (trace truncated)"
    return {
        "stage": row.get("stage"),
        "seed": row.get("seed"),
        "stars": row.get("stars"),
        "three_star": bool(row.get("three_star")),
        "winner": row.get("winner"),
        "rounds": row.get("rounds"),
        "objectives": row.get("objectives"),
        "n_objectives": row.get("n_objectives"),
        "llm_calls": row.get("llm_calls"),
        "llm_errors": row.get("llm_errors"),
        "model": row.get("model"),
        "library_version": row.get("library_version"),
        "injected_skills": row.get("injected_skills"),
        "cited_skills": row.get("cited_skills"),
        "trace": rendered,
    }


def build_bundle(
    rows: list[dict[str, Any]],
    *,
    library_root: Path,
    source: Path,
) -> dict[str, Any]:
    valid = _valid(rows)
    if not valid:
        raise SystemExit(f"no valid rows in {source}")
    stages: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in valid:
        stages[str(row.get("stage"))].append(row)

    per_stage: dict[str, Any] = {}
    for stage, items in sorted(stages.items()):
        objectives: Counter[str] = Counter()
        failures: Counter[str] = Counter()
        for row in items:
            for name, achieved in (row.get("objectives") or {}).items():
                objectives[name] += 1
                if not achieved:
                    failures[name] += 1
        starred = sorted(items, key=lambda row: (-(row.get("stars") or 0), row.get("seed") or 0))
        three = next((row for row in items if row.get("three_star")), None)
        worst = sorted(items, key=lambda row: ((row.get("stars") or 0), row.get("seed") or 0))
        per_stage[stage] = {
            "n": len(items),
            "three_star": sum(1 for row in items if row.get("three_star")),
            "three_star_rate": round(
                sum(1 for row in items if row.get("three_star")) / len(items), 4
            ),
            "mean_stars": round(
                sum(float(row.get("stars") or 0) for row in items) / len(items), 3
            ),
            "mean_rounds": round(
                sum(float(row.get("rounds") or 0) for row in items) / len(items), 2
            ),
            "objective_failures": dict(failures),
            "objective_n": dict(objectives),
            "examples": {
                "best": _one_row(starred[0]),
                "worst": _one_row(worst[0]),
                "three_star": _one_row(three) if three is not None else None,
            },
        }

    special_rules: dict[str, Any] = {}
    rules_path = REPO / "configs/npc/special_rules.json"
    if rules_path.exists():
        raw = json.loads(rules_path.read_text(encoding="utf-8"))
        entries = raw.get("stages") if isinstance(raw, dict) else raw
        if isinstance(entries, list):
            special_rules = {
                str(item.get("stage")): item
                for item in entries
                if isinstance(item, dict) and item.get("stage") in per_stage
            }
        elif isinstance(entries, dict):
            special_rules = {
                stage: entries[stage] for stage in per_stage if stage in entries
            }

    decks_path = REPO / "configs/stage_decks.json"
    decks_payload = (
        json.loads(decks_path.read_text(encoding="utf-8")) if decks_path.exists() else {}
    )
    decks = decks_payload.get("stages", decks_payload) if isinstance(decks_payload, dict) else {}
    try:
        from envs.decks import expert_decks_by_name

        expert_decks = sorted(expert_decks_by_name())
    except Exception:
        expert_decks = []

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": str(source),
        "n_rows": len(rows),
        "n_valid": len(valid),
        "seeds": sorted({int(row["seed"]) for row in valid if row.get("seed") is not None}),
        "stages": sorted(stages),
        "model": sorted({str(row.get("model")) for row in valid if row.get("model")}),
        "group": sorted({str(row.get("group")) for row in valid if row.get("group")}),
        "library": _library_summary(library_root),
        "admission": _admission_summary(library_root),
        "stage_decks": {stage: decks[stage] for stage in per_stage if stage in decks},
        "expert_decks": expert_decks,
        "special_rules": special_rules,
        "per_stage": per_stage,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", required=True, help="training run JSONL")
    parser.add_argument("--library", default="data/skills/dyn_v4")
    parser.add_argument(
        "--stages",
        default="",
        help="comma-separated stage filter (default: every stage in the run)",
    )
    parser.add_argument("--tag", default="")
    parser.add_argument("--out", default="", help="proposal directory")
    parser.add_argument("--bundle-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--model", default="DeepSeek-Flash")
    parser.add_argument("--effort", default="high", help="Qoder reasoning effort (high|max)")
    parser.add_argument("--max-turns", type=int, default=16)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--python", default=DEFAULT_PY)
    args = parser.parse_args(argv)

    rows_path = Path(args.rows)
    if not rows_path.exists():
        raise SystemExit(f"rows not found: {rows_path}")
    library_root = Path(args.library)
    tag = args.tag.strip() or datetime.now().strftime("%Y%m%d_%H%M%S")
    bundle_dir = REPO / "data/qoder/bundles"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    bundle_path = bundle_dir / f"{tag}.json"
    rows = _rows(rows_path)
    only = {item.strip() for item in args.stages.split(",") if item.strip()}
    if only:
        rows = [row for row in rows if str(row.get("stage")) in only]
        if not rows:
            raise SystemExit(f"--stages {args.stages!r} matched no rows in {rows_path}")
    bundle = build_bundle(rows, library_root=library_root, source=rows_path)
    bundle_path.write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"[qoder-evolve] bundle {bundle_path.relative_to(REPO)}: "
        f"{bundle['n_valid']}/{bundle['n_rows']} valid rows, "
        f"{len(bundle['stages'])} stage(s), library v"
        f"{bundle['library'].get('library_version')}"
    )
    if args.bundle_only:
        return 0

    out_dir = Path(args.out) if args.out else REPO / f"data/qoder/proposals/{tag}"
    cmd = [
        "node",
        str(REPO / "tools/qoder/evolve.mjs"),
        "--bundle",
        str(bundle_path.relative_to(REPO)),
        "--out",
        str(out_dir.relative_to(REPO) if out_dir.is_relative_to(REPO) else out_dir),
        "--model",
        args.model,
        "--max-turns",
        str(args.max_turns),
        "--effort",
        args.effort,
        "--timeout",
        str(args.timeout * 1000),
        "--pat-file",
        str(REPO / ".secrets/qoder_pat"),
        "--cli",
        str(REPO / "tools/qoder/node_modules/.bin/qoderclicn"),
    ]
    if args.dry_run:
        cmd.append("--dry-run")
    print("[qoder-evolve] " + " ".join(cmd))
    completed = subprocess.run(
        cmd,
        cwd=REPO,
        timeout=args.timeout + 120,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.stdout:
        print(completed.stdout.rstrip())
    if completed.stderr:
        print(completed.stderr.rstrip(), file=sys.stderr)
    if completed.returncode != 0:
        print(f"[qoder-evolve] node exited {completed.returncode}", file=sys.stderr)
        return completed.returncode
    print(f"[qoder-evolve] proposal directory: {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
