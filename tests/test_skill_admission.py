"""Admission-gate policy tests (engine-free).

The gate is the only path that may make a library version current, so these tests
pin the parts that a green CI build depends on: the decision rule, the grid check,
the ledger, and the worker cap that keeps LLM concurrency at two.
"""

from __future__ import annotations

import json

import pytest

from skillloop.admission import (
    WORKER_CAP,
    diff_skills,
    evaluate,
    materialize_version,
    parse_seeds,
    record_transition,
    rollback,
    run_arm,
    verify_ledger,
)
from skillloop.gate import paired_delta
from skillloop.library import SkillLibrary
from skillloop.schema import Skill, SkillConditions
from scripts import skill_gate

STAGES = ("s1", "s2", "s3", "s4")


def _row(stage: str, seed: int, three_star: int, *, rounds: int = 5) -> dict:
    return {
        "stage": stage,
        "seed": seed,
        "three_star": three_star,
        "stars": 3 if three_star else 1,
        "rounds": rounds,
        "error": None,
        "truncated": False,
    }


def _grid(values: dict[str, int], seeds=(1, 2)) -> list[dict]:
    return [_row(stage, seed, values[stage]) for stage in STAGES for seed in seeds]


def _library(root, version: int, *, extra: dict[str, str] | None = None,
             changed: dict[str, str] | None = None) -> SkillLibrary:
    """Write ``root/library.json`` plus ``root/history/v{version}.json``."""
    skills = [
        Skill(skill_id="strat_a", skill_name="A", description="generic A"),
        Skill(skill_id="skill_s1", skill_name="S1", description="stage s1 rule",
              layer="stage_specific", conditions=SkillConditions(stages=("s1",))),
    ]
    for skill_id, text in (changed or {}).items():
        for skill in skills:
            if skill.skill_id == skill_id:
                skill.description = text
    for skill_id, text in (extra or {}).items():
        skills.append(
            Skill(skill_id=skill_id, skill_name=skill_id, description=text,
                  layer="stage_specific", conditions=SkillConditions(stages=("s1",)))
        )
    library = SkillLibrary.from_skills(skills, version=version)
    library.save(root, snapshot=True)
    return library


def test_parse_seeds_accepts_count_and_literal_list():
    assert parse_seeds("3") == (1, 2, 3)
    assert parse_seeds("6,8,10") == (6, 8, 10)
    with pytest.raises(ValueError):
        parse_seeds("0,1")


def test_evaluate_requires_ci_low_above_zero():
    base = _grid({stage: 0 for stage in STAGES})
    better = _grid({stage: 1 for stage in STAGES})
    result = evaluate(base, better, expected_keys={(s, seed) for s in STAGES for seed in (1, 2)})
    assert result["accept"] is True
    assert result["gate"]["ci_low"] == pytest.approx(1.0)

    identical = evaluate(base, list(base), expected_keys={(s, seed) for s in STAGES for seed in (1, 2)})
    assert identical["accept"] is False
    assert identical["gate"]["ci_low"] == pytest.approx(0.0)
    assert "not > 0" in identical["reason"]


def test_evaluate_rejects_incomplete_or_mismatched_grid():
    base = _grid({stage: 1 for stage in STAGES})
    candidate = _grid({stage: 1 for stage in STAGES})
    expected = {(s, seed) for s in STAGES for seed in (1, 2)}

    short = candidate[:-1]
    result = evaluate(base, short, expected_keys=expected)
    assert result["accept"] is False
    assert "grid mismatch" in result["reason"] or "incomplete grid" in result["reason"]

    truncated = candidate[:-1] + [{**_row("s4", 2, 1), "error": "boom"}]
    result = evaluate(base, truncated, expected_keys=expected)
    assert result["accept"] is False
    assert "incomplete grid" in result["reason"]


def test_aggregate_rule_matches_paired_delta():
    base = _grid({stage: 1 for stage in STAGES})
    candidate = [_row(stage, seed, 0 if stage == "s1" else 1) for stage in STAGES for seed in (1, 2)]
    direct = paired_delta(base, candidate)
    again = evaluate(base, candidate)
    assert again["gate"]["ci_low"] == pytest.approx(direct.ci_low)
    assert again["gate"]["mean_delta"] == pytest.approx(direct.mean_delta)


def test_materialize_version_is_immutable_and_labelled(tmp_path):
    root = tmp_path / "lib"
    _library(root, 3, extra={"skill_x": "x"})
    dest = materialize_version(root, 3, tmp_path / "arm")
    payload = json.loads((dest / "library.json").read_text(encoding="utf-8"))
    assert payload["library_version"] == 3

    with pytest.raises(FileNotFoundError):
        materialize_version(root, 9, tmp_path / "missing")
    with pytest.raises(ValueError):
        bad = tmp_path / "bad"
        bad.mkdir()
        (bad / "history").mkdir()
        (bad / "history" / "v4.json").write_text('{"library_version": 3, "skills": []}')
        materialize_version(bad, 4, tmp_path / "bad-arm")


def test_diff_skills_reports_added_changed_removed(tmp_path):
    base = tmp_path / "base"
    cand = tmp_path / "cand"
    _library(base, 1)
    _library(cand, 2, extra={"skill_new": "new"}, changed={"skill_s1": "rewritten"})
    diff = diff_skills(base, cand)
    assert [item["skill_id"] for item in diff["added"]] == ["skill_new"]
    assert [item["skill_id"] for item in diff["changed"]] == ["skill_s1"]
    assert diff["changed"][0]["fields"] == ["description"]
    assert diff["removed"] == []


def test_worker_cap_is_enforced_before_any_run(tmp_path):
    assert WORKER_CAP == 2
    with pytest.raises(ValueError):
        run_arm(
            group="dynamic",
            library_dir=tmp_path,
            loadout_dir=None,
            seeds=(1,),
            stages="all",
            out_path=tmp_path / "a.jsonl",
            log_path=tmp_path / "a.log",
            workers=3,
        )


def _ledger_ready(tmp_path):
    root = tmp_path / "lib"
    _library(root, 6)
    _library(root, 7, extra={"skill_new": "new"})
    base = _grid({stage: 0 for stage in STAGES})
    cand = _grid({stage: 1 for stage in STAGES})
    result = evaluate(base, cand)
    assert result["accept"] is True
    record_transition(
        root,
        base_version=6,
        candidate_version=7,
        result=result,
        seeds=(1, 2),
        group="dynamic",
        arms={"a": {"group": "dynamic"}, "b": {"group": "dynamic"}},
        diff=diff_skills(root, root),
        report="reports/gate/t/gate.md",
    )
    return root, result


def test_record_transition_moves_current_only_on_accept(tmp_path):
    root = tmp_path / "lib"
    _library(root, 6)
    _library(root, 7, extra={"skill_new": "new"})
    base = _grid({stage: 1 for stage in STAGES})
    changed = _grid({stage: 0 for stage in STAGES})
    rejected = evaluate(base, changed)
    record_transition(
        root, base_version=6, candidate_version=7, result=rejected,
        seeds=(1, 2), group="dynamic", arms={}, report=None,
    )
    ledger = json.loads((root / "admission.json").read_text(encoding="utf-8"))
    assert ledger["current"] == 6
    assert ledger["transitions"][-1]["accepted"] is False


def test_verify_ledger_recomputes_every_verdict(tmp_path):
    root, _ = _ledger_ready(tmp_path)
    ok, messages = verify_ledger(root)
    assert ok, messages

    # live library must be the admitted version
    library = SkillLibrary.load(root)
    library.version = 6
    library.save(root)
    ok, messages = verify_ledger(root)
    assert not ok
    assert any("v6" in message and "admits v7" in message for message in messages)

    # a mis-recorded ci_low must not pass
    library.version = 7
    library.save(root)
    ledger_path = root / "admission.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    ledger["transitions"][-1]["gate"]["ci_low"] = -0.5
    ledger_path.write_text(json.dumps(ledger), encoding="utf-8")
    ok, messages = verify_ledger(root)
    assert not ok
    assert any("ci_low" in message for message in messages)


def test_rollback_restores_the_base_snapshot(tmp_path):
    root = tmp_path / "lib"
    _library(root, 6)
    _library(root, 7, extra={"skill_new": "new"})
    assert SkillLibrary.load(root).version == 7
    rollback(root, 6)
    restored = SkillLibrary.load(root)
    assert restored.version == 6
    assert "skill_new" not in restored.skills


def test_cli_replays_archived_rows_and_fails_ci_on_reject(tmp_path):
    root = tmp_path / "lib"
    _library(root, 6)
    _library(root, 7, extra={"skill_new": "new"})
    rows_a = tmp_path / "a.jsonl"
    rows_b = tmp_path / "b.jsonl"
    rows_a.write_text("\n".join(json.dumps(row) for row in _grid({s: 1 for s in STAGES})), encoding="utf-8")
    rows_b.write_text("\n".join(json.dumps(row) for row in _grid({s: 1 for s in STAGES})), encoding="utf-8")

    code = skill_gate.main([
        "--library", str(root),
        "--base-version", "6", "--candidate-version", "7",
        "--seeds", "1,2", "--stages", ",".join(STAGES),
        "--rows-a", str(rows_a), "--rows-b", str(rows_b),
        "--out", str(tmp_path / "reports"),
        "--tag", "t", "--allow-zero-cost",
    ])
    assert code == 1
    report = tmp_path / "reports" / "t" / "gate.md"
    assert report.exists() and "拒绝" in report.read_text(encoding="utf-8")
    ledger = json.loads((root / "admission.json").read_text(encoding="utf-8"))
    assert ledger["current"] == 6
    assert ledger["transitions"][-1]["to"] == 7

    # the CI check must fail while library.json is still v7 but the ledger says 6
    assert skill_gate.main(["--verify", "--library", str(root)]) == 1
    rollback(root, 6)
    assert skill_gate.main(["--verify", "--library", str(root)]) == 0


def test_cli_accepts_and_moves_current(tmp_path):
    root = tmp_path / "lib"
    _library(root, 6)
    _library(root, 7, extra={"skill_new": "new"})
    rows_a = tmp_path / "a.jsonl"
    rows_b = tmp_path / "b.jsonl"
    rows_a.write_text("\n".join(json.dumps(row) for row in _grid({s: 0 for s in STAGES})), encoding="utf-8")
    rows_b.write_text("\n".join(json.dumps(row) for row in _grid({s: 1 for s in STAGES})), encoding="utf-8")

    code = skill_gate.main([
        "--library", str(root),
        "--base-version", "6", "--candidate-version", "7",
        "--seeds", "1,2", "--stages", ",".join(STAGES),
        "--rows-a", str(rows_a), "--rows-b", str(rows_b),
        "--out", str(tmp_path / "reports"), "--tag", "ok", "--allow-zero-cost",
    ])
    assert code == 0
    ledger = json.loads((root / "admission.json").read_text(encoding="utf-8"))
    assert ledger["current"] == 7
    assert ledger["transitions"][-1]["accepted"] is True
    assert skill_gate.main(["--verify", "--library", str(root)]) == 0


def _history_row(stage: str, seed: int, three_star: int, tokens: int, errors: int = 0,
                 credits: float = 0.0) -> dict:
    row = _row(stage, seed, three_star)
    row.update({"prompt_tokens": tokens // 2, "completion_tokens": tokens - tokens // 2,
                "llm_errors": errors, "credits": credits})
    return row


def test_zero_usage_is_invalid_not_a_verdict():
    base = [_history_row(stage, seed, 0, 100) for stage in STAGES for seed in (1, 2)]
    cand = [_history_row(stage, seed, 1, 100) for stage in STAGES for seed in (1, 2)]
    assert evaluate(base, cand)["accept"] is True          # default: offline rows

    dry = evaluate(base, cand, require_model_usage=True)
    assert dry["accept"] is True and dry["invalid"] is False

    unkeyed = evaluate(
        [_row(stage, seed, 0) for stage in STAGES for seed in (1, 2)],
        [_row(stage, seed, 1) for stage in STAGES for seed in (1, 2)],
        require_model_usage=True,
    )
    assert unkeyed["accept"] is False
    assert unkeyed["invalid"] is True
    assert unkeyed["verdict"] == "invalid"
    assert "no model usage" in unkeyed["reason"]

    fallbacks = evaluate(
        [_history_row(stage, seed, 0, 100, errors=3) for stage in STAGES for seed in (1, 2)],
        [_history_row(stage, seed, 1, 100, errors=3) for stage in STAGES for seed in (1, 2)],
        require_model_usage=True,
    )
    assert fallbacks["invalid"] is True
    assert "LLM client error" in fallbacks["reason"]


def test_credit_only_usage_counts_as_model_usage():
    """Qoder reports 0 tokens and >0 credits; that is still a real model run."""
    base = [_history_row(stage, seed, 0, 0, credits=0.5)
            for stage in STAGES for seed in (1, 2)]
    cand = [_history_row(stage, seed, 1, 0, credits=1.25)
            for stage in STAGES for seed in (1, 2)]
    result = evaluate(base, cand, require_model_usage=True)
    assert result["invalid"] is False
    assert result["accept"] is True
    assert result["verdict"] == "accept"

    zero = evaluate(
        [_history_row(stage, seed, 0, 0, credits=0.0) for stage in STAGES for seed in (1, 2)],
        [_history_row(stage, seed, 1, 0, credits=0.0) for stage in STAGES for seed in (1, 2)],
        require_model_usage=True,
    )
    assert zero["invalid"] is True
    assert zero["verdict"] == "invalid"
    assert "no model usage" in zero["reason"]


def test_cli_refuses_to_record_an_invalid_run(tmp_path, capsys):
    root = tmp_path / "lib"
    _library(root, 6)
    _library(root, 7, extra={"skill_new": "new"})
    rows_a = tmp_path / "a.jsonl"
    rows_b = tmp_path / "b.jsonl"
    rows_a.write_text("\n".join(json.dumps(row) for row in _grid({s: 0 for s in STAGES})), encoding="utf-8")
    rows_b.write_text("\n".join(json.dumps(row) for row in _grid({s: 1 for s in STAGES})), encoding="utf-8")

    code = skill_gate.main([
        "--library", str(root),
        "--base-version", "6", "--candidate-version", "7",
        "--seeds", "1,2", "--stages", ",".join(STAGES),
        "--rows-a", str(rows_a), "--rows-b", str(rows_b),
        "--out", str(tmp_path / "reports"), "--tag", "invalid",
        "--rollback-on-reject",
    ])
    assert code == 2
    assert not (root / "admission.json").exists()
    assert SkillLibrary.load(root).version == 7          # invalid run must not roll back
    report = tmp_path / "reports" / "invalid" / "gate.md"
    assert "无效运行" in report.read_text(encoding="utf-8")


def test_cli_eval_role_records_but_never_promotes(tmp_path):
    root = tmp_path / "lib"
    _library(root, 6)
    _library(root, 7, extra={"skill_new": "new"})
    rows_a = tmp_path / "a.jsonl"
    rows_b = tmp_path / "b.jsonl"
    rows_a.write_text("\n".join(json.dumps(row) for row in _grid({s: 0 for s in STAGES})), encoding="utf-8")
    rows_b.write_text("\n".join(json.dumps(row) for row in _grid({s: 1 for s in STAGES})), encoding="utf-8")

    # a validation look first (identical arms -> reject) seeds current=6
    assert skill_gate.main([
        "--library", str(root), "--role", "validation",
        "--base-version", "6", "--candidate-version", "7",
        "--seeds", "1,2", "--stages", ",".join(STAGES),
        "--rows-a", str(rows_a), "--rows-b", str(rows_a),
        "--out", str(tmp_path / "reports"), "--tag", "seed",
        "--allow-zero-cost", "--rollback-on-reject",
    ]) == 1

    code = skill_gate.main([
        "--library", str(root), "--role", "eval",
        "--base-version", "6", "--candidate-version", "7",
        "--seeds", "1,2", "--stages", ",".join(STAGES),
        "--rows-a", str(rows_a), "--rows-b", str(rows_b),
        "--out", str(tmp_path / "reports"), "--tag", "eval",
        "--allow-zero-cost",
    ])
    assert code == 0
    ledger = json.loads((root / "admission.json").read_text(encoding="utf-8"))
    assert ledger["current"] == 6                     # eval never promotes
    assert len(ledger["transitions"]) == 1            # the seeding validation look
    assert len(ledger["confirmations"]) == 1
    assert ledger["confirmations"][0]["accepted"] is True
    assert verify_ledger(root)[0] is True
