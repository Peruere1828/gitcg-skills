"""Admission gate: a skill-library version may only stay current with paired evidence.

``skillloop.gate`` answers *whether* two runs differ; this module is the **policy and
plumbing** around it, so "admit this library version" is one command instead of a
hand-run pair of evals:

1. resolve ``history/v{n}.json`` into a standalone library directory for each arm;
2. plan that arm's per-stage loadout from that library (loadouts are part of the
   library version — a version ships both skills and its frozen loadouts);
3. run both arms on the *same* ``(stage, seed)`` grid, sequentially, never more
   than :data:`WORKER_CAP` workers;
4. apply the pre-registered rule of ``docs/EVAL_PROTOCOL.md`` §4: admit only when
   the 95% CI lower bound of the mean per-stage three-star delta is above zero,
   the grid is complete, and the rounds gate does not contradict it;
5. append the outcome to ``<library>/admission.json`` (the ledger). A rejected
   candidate keeps ``current`` where it was; ``--rollback-on-reject`` additionally
   restores ``library.json`` from the last admitted snapshot.

The ledger is the CI contract: ``verify_ledger`` re-derives every verdict from the
archived per-stage rows (no engine, no model, no network), and the GitHub Actions
job fails when ``library.json`` is not the version the ledger calls current. That
way a library version that was never gated — or whose numbers do not actually
satisfy ``CI_low > 0`` — cannot ride along with a green build.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

from skillloop.gate import (
    StageDelta,
    aggregate_stage_deltas,
    load_rows,
    paired_delta,
    paired_rounds,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

#: Hard ceiling on **concurrent LLM calls** for one admission run. ``skillloop.run``
#: gives each worker one game, and a game issues at most one model request at a
#: time, so ``--workers 2`` is exactly "at most two calls in flight". The project
#: machine is shared with the upstream strength line; the cap is enforced here,
#: not just asked for on the command line.
# Default matches the shared-machine budget for the old endpoint; Qoder's
# localhost bridge has its own concurrency limit and sets GITCG_LLM_WORKER_CAP=8.
WORKER_CAP = int(os.environ.get("GITCG_LLM_WORKER_CAP", "2"))

LEDGER_NAME = "admission.json"

_TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def _now() -> str:
    return datetime.now(timezone.utc).strftime(_TS_FORMAT)


def parse_seeds(value: str | int | Sequence[int]) -> tuple[int, ...]:
    """``--seeds`` semantics shared with ``skillloop.run`` (count or literal list)."""
    if isinstance(value, int):
        return tuple(range(1, value + 1))
    if isinstance(value, (list, tuple)):
        seeds = tuple(int(item) for item in value)
    else:
        text = str(value).strip()
        if not text:
            return (1,)
        if text.isdigit():
            return tuple(range(1, int(text) + 1))
        seeds = tuple(int(item) for item in text.split(",") if item.strip())
    if not seeds:
        raise ValueError("empty seed list")
    if 0 in seeds:
        raise ValueError("seed 0 is the engine LCG absorbing state; use seeds >= 1")
    return seeds


def _include_changed(entry: dict[str, Any]) -> list[str]:
    """Paths that differ between two skill dumps (used by :func:`diff_skills`)."""
    keys = ["layer", "description", "skill_name", "status"]
    changed = [key for key in keys if entry["base"].get(key) != entry["cand"].get(key)]
    if entry["base"].get("conditions") != entry["cand"].get("conditions"):
        changed.append("conditions")
    return changed


def diff_skills(base_root: str | Path, candidate_root: str | Path) -> dict[str, list[dict[str, Any]]]:
    """What a candidate version changes relative to its base.

    Admission decisions only make sense next to the diff: a version that adds one
    skill and a version that rewrites twenty are very different bets, and
    ``docs/failures/005`` was exactly the second case.
    """
    from skillloop.library import SkillLibrary

    base = SkillLibrary.load(base_root)
    candidate = SkillLibrary.load(candidate_root)
    added: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []

    for skill_id in sorted(set(base.skills) | set(candidate.skills)):
        old = base.skills.get(skill_id)
        new = candidate.skills.get(skill_id)
        if old is None and new is not None:
            added.append(
                {"skill_id": skill_id, "layer": new.layer, "skill_name": new.skill_name}
            )
        elif new is None and old is not None:
            removed.append(
                {"skill_id": skill_id, "layer": old.layer, "skill_name": old.skill_name}
            )
        elif old is not None and new is not None:
            fields = _include_changed(
                {"base": old.as_dict(), "cand": new.as_dict()}
            )
            if fields:
                changed.append(
                    {"skill_id": skill_id, "layer": new.layer, "fields": fields}
                )
    return {"added": added, "changed": changed, "removed": removed}


def materialize_version(
    library_root: str | Path,
    version: int,
    dest: str | Path,
) -> Path:
    """Write ``history/v{version}.json`` as ``dest/library.json``.

    Both arms must be immutable during the comparison; evaluating the live
    ``library.json`` would let a concurrent extraction move the target mid-run.
    """
    library_root = Path(library_root)
    snapshot = library_root / "history" / f"v{int(version)}.json"
    if not snapshot.exists():
        raise FileNotFoundError(f"no snapshot for v{int(version)}: {snapshot}")
    payload = json.loads(snapshot.read_text(encoding="utf-8"))
    recorded = int(payload.get("library_version") or 0)
    if recorded != int(version):
        raise ValueError(
            f"{snapshot} says library_version={recorded}, expected {int(version)}"
        )
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "library.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return dest


def plan_arm_loadouts(
    library_dir: str | Path,
    out_root: str | Path,
    *,
    stages: str = "all",
    client: str = "real",
    model: str | None = None,
) -> Path:
    """Plan the frozen per-stage loadouts for one arm (one model call per stage)."""
    from scripts import plan_loadout

    argv = [
        "--library", str(library_dir),
        "--out", str(out_root),
        "--stages", str(stages),
        "--client", client,
    ]
    if model:
        argv += ["--model", model]
    code = plan_loadout.main(argv)
    if code != 0:
        raise RuntimeError(f"plan_loadout exited {code} for {library_dir}")
    return Path(out_root)


def run_arm(
    *,
    group: str,
    library_dir: str | Path,
    loadout_dir: str | Path | None,
    seeds: Sequence[int],
    stages: str,
    out_path: str | Path,
    log_path: str | Path,
    workers: int = WORKER_CAP,
    budget_usd: float | None = None,
    trace: bool = True,
    model: str | None = None,
) -> Path:
    """Run one arm as a subprocess; sequentially called by :func:`run_gate`.

    ``workers`` is capped at :data:`WORKER_CAP` here *and* the two arms are never
    started together, so the gate cannot exceed the shared-machine budget.
    """
    workers = int(workers)
    if workers < 1 or workers > WORKER_CAP:
        raise ValueError(f"workers must be 1..{WORKER_CAP}, got {workers}")

    out_path = Path(out_path)
    log_path = Path(log_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    for stale in (out_path, Path(str(out_path) + ".meta.json")):
        if stale.exists():
            stale.unlink()

    argv = [
        sys.executable, "-m", "skillloop.run",
        "--group", group,
        "--stages", stages,
        "--seeds", ",".join(str(seed) for seed in seeds),
        "--workers", str(workers),
        "--stage-rules",
        "--stage-decks", "configs/stage_decks.json",
        "--out", str(out_path),
    ]
    if trace:
        argv.append("--trace")
    if library_dir:
        argv += ["--library", str(library_dir)]
    if loadout_dir:
        argv += ["--loadout", str(loadout_dir)]
    if model:
        argv += ["--model", model]

    env = dict(os.environ)
    env["OMP_NUM_THREADS"] = "1"
    if budget_usd is not None:
        env["GITCG_LLM_BUDGET_USD"] = f"{float(budget_usd):.4f}"

    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.run(
            argv,
            cwd=REPO_ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
            check=False,
        )
    if proc.returncode != 0:
        raise RuntimeError(
            f"skillloop.run exited {proc.returncode}; see {log_path}"
        )
    return out_path


def _valid_keys(rows: Iterable[dict[str, Any]]) -> set[tuple[str, int]]:
    keys: set[tuple[str, int]] = set()
    for row in rows:
        if row.get("error") or row.get("truncated"):
            continue
        stage = str(row.get("stage") or "")
        seed = row.get("seed")
        if stage and seed is not None:
            keys.add((stage, int(seed)))
    return keys


def _model_usage(rows: Iterable[dict[str, Any]]) -> tuple[int, float, int]:
    """``(tokens, credits, llm_errors)`` over valid rows.

    Credits are a float: Qoder-style arms bill in credits and report zero tokens,
    so ``credits`` is what proves the model was actually reached.
    """
    tokens = 0
    credits = 0.0
    errors = 0
    for row in rows:
        if row.get("error") or row.get("truncated"):
            continue
        tokens += int(row.get("prompt_tokens") or 0) + int(row.get("completion_tokens") or 0)
        credits += float(row.get("credits") or 0.0)
        errors += int(row.get("llm_errors") or 0)
    return tokens, credits, errors


def evaluate(
    rows_a: Sequence[dict[str, Any]],
    rows_b: Sequence[dict[str, Any]],
    *,
    expected_keys: set[tuple[str, int]] | None = None,
    require_model_usage: bool = False,
) -> dict[str, Any]:
    """Apply the admission rule to two arms' per-game rows.

    ``accept`` requires all of:

    * a complete grid — both arms cover exactly the same ``(stage, seed)`` keys,
      and, when given, exactly ``expected_keys`` (no silent error/truncation
      loss eating the denominator);
    * at least two stages and five pairs (below that the t interval is not
      meaningful);
    * ``gate.ci_low > 0``.

    The rounds gate is reported but does not veto on its own: the pre-registered
    primary metric is the three-star rate (``docs/EVAL_PROTOCOL.md`` §2.1 rule 3),
    and rounds are conditional on both arms reaching three stars, which makes its
    sample smaller and its absence uninformative.

    ``require_model_usage`` marks the comparison **invalid** (not "rejected") when
    an LLM arm produced no tokens *and* no credits, or recorded client errors: an
    expired key makes every decision fall back to the expert, the two arms then
    inject different text but play identical games, and the gate reports a clean
    Δ=0. Invalid runs must not enter the ledger or roll back the library.
    """
    keys_a = _valid_keys(rows_a)
    keys_b = _valid_keys(rows_b)
    reasons: list[str] = []

    if keys_a != keys_b:
        only_a = sorted(keys_a - keys_b)
        only_b = sorted(keys_b - keys_a)
        reasons.append(
            f"grid mismatch: {len(only_a)} key(s) only in A, {len(only_b)} only in B"
        )
    if expected_keys is not None and (keys_a != set(expected_keys) or keys_b != set(expected_keys)):
        missing = sorted(set(expected_keys) - (keys_a & keys_b))
        reasons.append(
            f"incomplete grid: {len(missing)} declared pair(s) missing a valid game"
        )

    gate = paired_delta(list(rows_a), list(rows_b))
    rounds = paired_rounds(list(rows_a), list(rows_b))

    if gate.n_stages < 2:
        reasons.append(f"only {gate.n_stages} stage(s); the t interval needs >= 2")
    if gate.n_pairs < 5:
        reasons.append(f"only {gate.n_pairs} paired game(s); need >= 5")
    if gate.ci_low <= 0.0:
        reasons.append(f"CI_low={gate.ci_low:+.4f} is not > 0")

    grid_ok = keys_a == keys_b and (
        expected_keys is None or keys_a == set(expected_keys)
    )
    invalid = False
    if require_model_usage:
        tokens = 0
        credits = 0.0
        llm_errors = 0
        for rows in (rows_a, rows_b):
            arm_tokens, arm_credits, arm_errors = _model_usage(rows)
            tokens += arm_tokens
            credits += arm_credits
            llm_errors += arm_errors
        if tokens <= 0 and credits <= 0:
            invalid = True
            reasons.append(
                "no model usage in either arm (0 tokens and 0 credits): the LLM was "
                "never reached, so the comparison is not evidence"
            )
        if llm_errors:
            invalid = True
            reasons.append(
                f"{llm_errors} LLM client error(s): decisions fell back to the "
                "expert, so the arm is not the gated policy"
            )

    accept = not reasons and not invalid
    return {
        "accept": accept,
        "invalid": invalid,
        "grid_complete": grid_ok,
        "verdict": "invalid" if invalid else ("accept" if accept else "reject"),
        "reason": "; ".join(reasons) if reasons else "CI_low > 0 on a complete grid",
        "gate": gate.as_dict(),
        "rounds_gate": rounds.as_dict(),
        "n_pairs": gate.n_pairs,
        "n_expected_pairs": len(expected_keys) if expected_keys is not None else len(keys_a),
        "n_stages": gate.n_stages,
    }


def _display_path(root: str | Path) -> str:
    """Repo-relative when possible, so the committed ledger is portable."""
    resolved = Path(root).resolve()
    try:
        return str(resolved.relative_to(REPO_ROOT))
    except ValueError:
        return str(resolved)


def _read_ledger(library_root: str | Path) -> dict[str, Any]:
    path = Path(library_root) / LEDGER_NAME
    if not path.exists():
        return {"library": _display_path(library_root), "current": None, "transitions": []}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_ledger(library_root: str | Path, ledger: dict[str, Any]) -> Path:
    path = Path(library_root) / LEDGER_NAME
    path.write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return path


def record_transition(
    library_root: str | Path,
    *,
    base_version: int,
    candidate_version: int,
    result: dict[str, Any],
    seeds: Sequence[int],
    group: str,
    arms: dict[str, Any],
    diff: dict[str, list[dict[str, Any]]] | None = None,
    report: str | None = None,
) -> dict[str, Any]:
    """Append one gated transition to ``admission.json`` and move ``current``.

    ``current`` only ever moves to an accepted candidate. A rejected candidate is
    recorded (with its numbers) but never becomes current, so the ledger is the
    single place that says which library version the repo is allowed to use.
    """
    ledger = _read_ledger(library_root)
    ledger["library"] = _display_path(library_root)
    current = ledger.get("current")
    if current is None:
        # First gated transition: the base is the admitted starting point, not the
        # result of a comparison, so it is the ledger's baseline rather than an
        # unrecorded "current".
        ledger["current"] = int(base_version)
        ledger["baseline"] = int(base_version)
        current = int(base_version)
    if int(base_version) != int(current):
        raise ValueError(
            f"base v{base_version} is not the admitted version v{current}; gate the "
            "current version against its candidate instead"
        )
    entry = {
        "from": int(base_version),
        "to": int(candidate_version),
        "accepted": bool(result["accept"]),
        "evaluated_at": _now(),
        "seeds": [int(seed) for seed in seeds],
        "group": group,
        "n_pairs": result["n_pairs"],
        "n_stages": result["n_stages"],
        "grid_complete": bool(result.get("grid_complete", True)),
        "reason": result["reason"],
        "gate": result["gate"],
        "rounds_gate": result["rounds_gate"],
        "arms": arms,
        "changed_skills": diff or {},
        "report": report,
    }
    # Keep every evaluation: re-running the same pair on a different seed block is
    # evidence, not a correction. ``current`` still only moves forward on an accept.
    ledger["transitions"].append(entry)
    if entry["accepted"]:
        ledger["current"] = int(candidate_version)
    ledger["updated_at"] = _now()
    _write_ledger(library_root, ledger)
    return entry


def record_confirmation(
    library_root: str | Path,
    *,
    base_version: int,
    candidate_version: int,
    result: dict[str, Any],
    seeds: Sequence[int],
    group: str,
    arms: dict[str, Any],
    report: str | None = None,
) -> dict[str, Any]:
    """Append an *eval* look without touching ``current``.

    Validation admits; eval only reports. Keeping them in separate lists means a
    reused eval block can never silently promote a version, and the ledger still
    has the numbers for the final claim.
    """
    ledger = _read_ledger(library_root)
    ledger["library"] = _display_path(library_root)
    entry = {
        "from": int(base_version),
        "to": int(candidate_version),
        "accepted": bool(result["accept"]),
        "evaluated_at": _now(),
        "seeds": [int(seed) for seed in seeds],
        "group": group,
        "n_pairs": result["n_pairs"],
        "n_stages": result["n_stages"],
        "grid_complete": bool(result.get("grid_complete", True)),
        "reason": result["reason"],
        "gate": result["gate"],
        "rounds_gate": result["rounds_gate"],
        "arms": arms,
        "report": report,
    }
    ledger.setdefault("confirmations", []).append(entry)
    ledger["updated_at"] = _now()
    _write_ledger(library_root, ledger)
    return entry


def current_version(library_root: str | Path) -> int | None:
    """The version the ledger admits (``None`` before the first gated transition)."""
    return _read_ledger(library_root).get("current")


def rollback(library_root: str | Path, version: int) -> Path:
    """Restore ``library.json`` from ``history/v{version}.json``."""
    library_root = Path(library_root)
    snapshot = library_root / "history" / f"v{int(version)}.json"
    if not snapshot.exists():
        raise FileNotFoundError(f"no snapshot for v{int(version)}: {snapshot}")
    payload = json.loads(snapshot.read_text(encoding="utf-8"))
    target = library_root / "library.json"
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return target


def verify_ledger(library_root: str | Path) -> tuple[bool, list[str]]:
    """Offline CI check: the live library must be the version the ledger admits.

    Every transition's verdict is recomputed from its archived per-stage rows with
    the same :func:`skillloop.gate.aggregate_stage_deltas` rule, so a hand-edited
    ``accepted`` flag or a ledger whose ``ci_low`` was mis-copied fails the check.
    """
    library_root = Path(library_root)
    messages: list[str] = []
    ledger = _read_ledger(library_root)
    if ledger.get("current") is None:
        return False, [f"no {LEDGER_NAME} with an admitted version under {library_root}"]

    current = int(ledger["current"])
    live_path = library_root / "library.json"
    if not live_path.exists():
        return False, [f"missing {live_path}"]
    live = int(json.loads(live_path.read_text(encoding="utf-8")).get("library_version") or 0)
    if live != current:
        messages.append(f"library.json is v{live} but the ledger admits v{current}")

    for entry in list(ledger.get("transitions", [])) + list(ledger.get("confirmations", [])):
        gate_payload = entry.get("gate") or {}
        try:
            deltas = [
                StageDelta(
                    stage=str(item["stage"]),
                    n=int(item["n"]),
                    rate_a=float(item["rate_a"]),
                    rate_b=float(item["rate_b"]),
                    delta=float(item["delta"]),
                )
                for item in gate_payload.get("per_stage") or ()
            ]
        except (KeyError, TypeError, ValueError) as exc:
            messages.append(f"v{entry.get('from')}->v{entry.get('to')}: bad rows ({exc})")
            continue
        if not deltas:
            messages.append(f"v{entry.get('from')}->v{entry.get('to')}: no per-stage rows")
            continue
        recomputed = aggregate_stage_deltas(
            deltas,
            n_pairs=int(gate_payload.get("n_pairs") or 0),
            dropped=int(gate_payload.get("dropped_pairs") or 0),
        )
        recorded_accept = bool(entry.get("accepted"))
        recorded_ci = gate_payload.get("ci_low")
        # The ledger stores 4-decimal values and per-stage deltas are rounded to
        # 4 decimals, so re-aggregation can drift in the fifth decimal.
        if recorded_ci is None or abs(float(recorded_ci) - recomputed.ci_low) > 5e-4:
            messages.append(
                f"v{entry.get('from')}->v{entry.get('to')}: recorded ci_low="
                f"{recorded_ci} but the rows give {recomputed.ci_low:+.4f}"
            )
        complete = (
            int(gate_payload.get("n_pairs") or 0) >= 5
            and len(deltas) >= 2
            and bool(entry.get("grid_complete", True))
        )
        if recorded_accept != (complete and recomputed.accept):
            messages.append(
                f"v{entry.get('from')}->v{entry.get('to')}: accepted={recorded_accept} "
                f"does not match the rule (ci_low={recomputed.ci_low:+.4f}, "
                f"pairs={gate_payload.get('n_pairs')})"
            )

    baseline = int(ledger.get("baseline", current))
    if current != baseline:
        admitted = [
            item for item in ledger.get("transitions", [])
            if int(item.get("to", -1)) == current
        ]
        if not admitted:
            messages.append(f"v{current} has no recorded transition into it")
        elif not any(item.get("accepted") for item in admitted):
            messages.append(f"v{current} is current but its transition was rejected")

    return (not messages), messages
