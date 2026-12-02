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
                "stages": (skill.get("conditions") or {}).get("stages", []),
                "skill_name": skill.get("skill_name"),
                "description": str(skill.get("description") or ""),
                "description_chars": len(str(skill.get("description") or "")),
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


def _validation_cases(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Outcome-only view of the validation block.

    Validation traces must never reach the agent, so this deliberately keeps
    only per-seed outcomes (stars/objectives/rounds) and drops trace,
    decision_views, decision_meta and any replay text.
    """
    cases: list[dict[str, Any]] = []
    for row in sorted(
        _valid(rows), key=lambda item: (str(item.get("stage")), int(item.get("seed") or 0))
    ):
        cases.append(
            {
                "stage": row.get("stage"),
                "seed": row.get("seed"),
                "three_star": bool(row.get("three_star")),
                "stars": row.get("stars"),
                "rounds": row.get("rounds"),
                "objectives": row.get("objectives") or {},
                "failed": [
                    name
                    for name, achieved in (row.get("objectives") or {}).items()
                    if not achieved
                ],
                "llm_calls": row.get("llm_calls"),
                "llm_errors": row.get("llm_errors"),
                "source": row.get("source"),
            }
        )
    return cases


def _validation_summary(cases: list[dict[str, Any]]) -> dict[str, Any]:
    by_stage: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for case in cases:
        by_stage[str(case.get("stage"))].append(case)
    summary: dict[str, Any] = {}
    for stage, items in sorted(by_stage.items()):
        failures: Counter[str] = Counter()
        for item in items:
            for name, achieved in (item.get("objectives") or {}).items():
                if not achieved:
                    failures[name] += 1
        summary[stage] = {
            "n": len(items),
            "three_star": sum(1 for item in items if item.get("three_star")),
            "three_star_rate": round(
                sum(1 for item in items if item.get("three_star")) / len(items), 4
            ),
            "mean_stars": round(
                sum(float(item.get("stars") or 0) for item in items) / len(items), 3
            ),
            "mean_rounds": round(
                sum(float(item.get("rounds") or 0) for item in items) / len(items), 2
            ),
            "objective_failures": dict(failures),
        }
    return summary


def _skill_history(path: Path | None, stages: set[str]) -> list[dict[str, Any]]:
    """Full description history for the stage(s) under evolution.

    The input is a JSON file ``{"entries": [...]}`` (or a bare list). Each entry
    carries version/round/accepted and a full skill list; only skills whose
    ``conditions.stages`` intersect the current stages are kept.
    """
    if path is None:
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = payload.get("entries") if isinstance(payload, dict) else payload
    if not isinstance(entries, list):
        return []
    history: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        skills: list[dict[str, Any]] = []
        for skill in entry.get("skills") or ():
            if not isinstance(skill, dict):
                continue
            conditions = skill.get("conditions") or {}
            skill_stages = set(conditions.get("stages") or ())
            if stages and not (skill_stages & stages):
                continue
            skills.append(
                {
                    "skill_id": skill.get("skill_id"),
                    "layer": skill.get("layer"),
                    "skill_name": skill.get("skill_name"),
                    "description": str(skill.get("description") or ""),
                    "conditions": conditions,
                    "replaces": skill.get("replaces"),
                }
            )
        history.append(
            {
                "round": entry.get("round"),
                "version": entry.get("version"),
                "library": entry.get("library"),
                "accepted": entry.get("accepted"),
                "skills": skills,
            }
        )
    history.sort(key=lambda item: (int(item.get("version") or 0), str(item.get("round") or "")))
    return history


def build_bundle(
    rows: list[dict[str, Any]],
    *,
    library_root: Path,
    source: Path,
    validation_rows: list[dict[str, Any]] | None = None,
    validation_accepted: bool | None = None,
    history: list[dict[str, Any]] | None = None,
    context_window: int = 400000,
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
        best = max(items, key=lambda row: ((row.get("stars") or 0), -(row.get("seed") or 0)))
        worst = min(items, key=lambda row: ((row.get("stars") or 0), row.get("seed") or 0))
        three = next((row for row in items if row.get("three_star")), None)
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
            "example_seeds": {
                "best": best.get("seed"),
                "worst": worst.get("seed"),
                "three_star": three.get("seed") if three is not None else None,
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

    # The agent must see the same fixed rules/deck facts as the decision prompt
    # and the structured extractor.  ``stage_decks`` alone is only a slug plus a
    # note; ``deck_facts`` carries the actual characters and card counts, and
    # ``special_rules_text`` is the human-readable wording used by prompt_v2.

    decks_path = REPO / "configs/stage_decks.json"
    decks_payload = (
        json.loads(decks_path.read_text(encoding="utf-8")) if decks_path.exists() else {}
    )
    decks = decks_payload.get("stages", decks_payload) if isinstance(decks_payload, dict) else {}
    try:
        from skillloop.prompt_v2 import GAME_RULES_V2, stage_special_rules_text
        from scripts.extract_skills import deck_facts_text

        deck_slugs: dict[str, str] = {}
        for stage, entry in decks.items():
            slug = entry.get("deck") if isinstance(entry, dict) else entry
            if isinstance(slug, str) and slug.strip():
                deck_slugs[str(stage)] = slug.strip()
        deck_facts = {
            stage: deck_facts_text(deck_slugs.get(stage, "")) for stage in per_stage
        }
        special_rules_text = {
            stage: stage_special_rules_text(stage) for stage in per_stage
        }
    except Exception as exc:  # keep bundle generation usable without assets
        print(f"[qoder-evolve] context facts unavailable: {exc}", file=sys.stderr)
        GAME_RULES_V2 = ""
        deck_facts = {}
        special_rules_text = {}

    stage_objectives: dict[str, list[dict[str, Any]]] = {}
    stages_path = REPO / "configs/npc/npc_stages_mond_liyue.json"
    if stages_path.exists():
        doc = json.loads(stages_path.read_text(encoding="utf-8"))
        stages_doc = doc if isinstance(doc, list) else doc.get("stages", [])
        for stage in stages_doc:
            name = str(stage.get("name") or "")
            if not name:
                continue
            stage_objectives[name] = [
                {"type": str(obj.get("type") or ""), "text": str(obj.get("text") or "")}
                for obj in (stage.get("objectives") or ())
                if obj.get("type")
            ]
    try:
        from envs.decks import expert_decks_by_name

        expert_decks = sorted(expert_decks_by_name())
    except Exception:
        expert_decks = []

    cases = []
    for row in sorted(valid, key=lambda item: (str(item.get("stage")), int(item.get("seed") or 0))):
        cases.append(
            {
                "stage": row.get("stage"),
                "seed": row.get("seed"),
                "three_star": bool(row.get("three_star")),
                "stars": row.get("stars"),
                "source": row.get("source"),
                "failed": [
                    name
                    for name, achieved in (row.get("objectives") or {}).items()
                    if not achieved
                ],
                "llm_calls": row.get("llm_calls"),
                "llm_errors": row.get("llm_errors"),
                "trace_lines": len(row.get("trace") or ()),
                "views": len(row.get("decision_views") or ()),
                "provider": row.get("provider"),
            }
        )
    validation_cases = _validation_cases(validation_rows or [])
    try:
        source_rel = str(source.resolve().relative_to(REPO))
    except ValueError:
        source_rel = str(source)
    return {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": source_rel,
        "rows_path": source_rel,
        "n_rows": len(rows),
        "n_valid": len(valid),
        "views_available": any(row.get("decision_views") for row in valid),
        "seeds": sorted({int(row["seed"]) for row in valid if row.get("seed") is not None}),
        "stages": sorted(stages),
        "model": sorted({str(row.get("model")) for row in valid if row.get("model")}),
        "group": sorted({str(row.get("group")) for row in valid if row.get("group")}),
        "library": _library_summary(library_root),
        "admission": _admission_summary(library_root),
        "stage_decks": {stage: decks[stage] for stage in per_stage if stage in decks},
        "stage_objectives": {
            stage: stage_objectives[stage] for stage in per_stage if stage in stage_objectives
        },
        "expert_decks": expert_decks,
        "special_rules": special_rules,
        "special_rules_text": special_rules_text,
        "game_rules": GAME_RULES_V2,
        "deck_facts": deck_facts,
        "cases": cases,
        "per_stage": per_stage,
        "context_window": int(context_window),
        "validation": {
            "n_cases": len(validation_cases),
            "accepted": validation_accepted,
            "per_stage": _validation_summary(validation_cases),
            "trace_policy": "aggregate only; traces, decision_views and per-seed outcomes are stripped",
        },
        "skill_history": history or [],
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
    parser.add_argument(
        "--validation-rows",
        default="",
        help="fixed validation block; only aggregate outcomes reach the agent (no traces/per-seed rows)",
    )
    parser.add_argument("--bundle-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--phase", default="all", choices=("all", "explore", "propose"))
    parser.add_argument("--model", default="DeepSeek-Flash")
    parser.add_argument("--effort", default="high", help="Qoder reasoning effort (high|max)")
    parser.add_argument("--max-turns", type=int, default=24)
    parser.add_argument(
        "--context-window",
        type=int,
        default=400000,
        help="explicit Qoder context window (DeepSeek-Flash supports 200K/400K/1M)",
    )
    parser.add_argument(
        "--history",
        default="",
        help="skill modification history JSON (latest applied versions first/last; full descriptions)",
    )
    parser.add_argument(
        "--validation-accepted",
        default="unknown",
        choices=("true", "false", "unknown"),
        help="whether the previous round's candidate passed admission",
    )
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--python", default=DEFAULT_PY)
    args = parser.parse_args(argv)
    if args.context_window < 400000:
        raise SystemExit(
            f"--context-window {args.context_window} is below the 400000-token minimum"
        )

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
    validation_rows: list[dict[str, Any]] = []
    if args.validation_rows:
        validation_path = Path(args.validation_rows)
        if not validation_path.exists():
            raise SystemExit(f"validation rows not found: {validation_path}")
        validation_rows = _rows(validation_path)
        if only:
            validation_rows = [
                row for row in validation_rows if str(row.get("stage")) in only
            ]
    validation_accepted = (
        None
        if args.validation_accepted == "unknown"
        else args.validation_accepted == "true"
    )
    history_rows: list[dict[str, Any]] = []
    if args.history:
        history_path = Path(args.history)
        if not history_path.exists():
            raise SystemExit(f"history file not found: {history_path}")
        history_rows = _skill_history(history_path, only)
    bundle = build_bundle(
        rows,
        library_root=library_root,
        source=rows_path,
        validation_rows=validation_rows,
        validation_accepted=validation_accepted,
        history=history_rows,
        context_window=args.context_window,
    )
    bundle_path.write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"[qoder-evolve] bundle {bundle_path.relative_to(REPO)}: "
        f"{bundle['n_valid']}/{bundle['n_rows']} valid rows, "
        f"{len(bundle['stages'])} stage(s), library v"
        f"{bundle['library'].get('library_version')}, "
        f"{bundle['validation']['n_cases']} validation outcomes (aggregate)"
    )
    if args.bundle_only:
        return 0

    out_dir = Path(args.out) if args.out else REPO / f"data/qoder/proposals/{tag}"
    cmd = [
        "node",
        str(REPO / "tools/qoder/evolve.mjs"),
        "--bundle",
        str(bundle_path.relative_to(REPO)),
        "--rows",
        bundle["rows_path"],
        "--library",
        str(library_root),
        "--phase",
        args.phase,
        "--out",
        str(out_dir.relative_to(REPO) if out_dir.is_relative_to(REPO) else out_dir),
        "--model",
        args.model,
        "--max-turns",
        str(args.max_turns),
        "--effort",
        args.effort,
        "--context-window",
        str(args.context_window),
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
