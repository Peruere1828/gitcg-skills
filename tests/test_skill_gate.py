from __future__ import annotations

import json

import pytest

from skillloop.gate import GateResult, estimate_tau, load_rows, paired_delta, paired_mcnemar, t95


def _row(stage: str, seed: int, three_star: float, **extra) -> dict:
    return {"stage": stage, "seed": seed, "three_star": three_star, "error": None, **extra}


def test_identical_runs_have_zero_delta_and_are_not_admitted():
    a = [_row("s1", 1, 1.0), _row("s1", 2, 0.0), _row("s2", 1, 0.0)]
    result = paired_delta(a, list(a))
    assert result.mean_delta == pytest.approx(0.0)
    assert result.ci_low == pytest.approx(0.0)
    assert result.accept is False  # rule is CI_low > 0, not >= 0


def test_uniform_improvement_is_admitted():
    a = [_row("s1", 1, 0.0), _row("s2", 1, 0.0), _row("s3", 1, 0.0)]
    b = [_row("s1", 1, 1.0), _row("s2", 1, 1.0), _row("s3", 1, 1.0)]
    result = paired_delta(a, b)
    assert result.mean_delta == pytest.approx(1.0)
    assert result.ci_low == pytest.approx(1.0)  # zero variance across stages
    assert result.accept is True
    assert result.n_stages == 3 and result.n_pairs == 3


def test_mixed_deltas_use_t_interval_across_stages():
    a = [_row("s1", 1, 0.0), _row("s2", 1, 0.0), _row("s3", 1, 0.0), _row("s4", 1, 0.0)]
    b = [_row("s1", 1, 1.0), _row("s2", 1, 1.0), _row("s3", 1, 1.0), _row("s4", 1, 0.0)]
    result = paired_delta(a, b)
    assert result.mean_delta == pytest.approx(0.75)
    # deltas are [1,1,1,0] -> sd = 0.5, se = 0.25, t(3)=3.182 -> half = 0.7955
    half = t95(3) * 0.25
    assert result.ci_low == pytest.approx(0.75 - half)
    assert result.ci_high == pytest.approx(0.75 + half)
    assert result.accept is False


def test_pairs_are_matched_on_stage_and_seed():
    a = [_row("s1", 1, 1.0), _row("s1", 2, 1.0)]
    b = [_row("s1", 2, 0.0), _row("s2", 9, 0.0)]
    result = paired_delta(a, b)
    assert result.n_pairs == 1           # only (s1, 2) is shared
    assert result.dropped == 2   # one unpaired row on each side
    assert result.mean_delta == pytest.approx(-1.0)


def test_error_and_truncated_rows_are_ignored():
    a = [_row("s1", 1, 1.0), _row("s1", 2, 0.0, error="boom"), _row("s1", 3, 0.0, truncated=True)]
    b = [_row("s1", 1, 1.0), _row("s1", 2, 1.0), _row("s1", 3, 1.0)]
    result = paired_delta(a, b)
    assert result.n_pairs == 1
    assert result.mean_delta == pytest.approx(0.0)


def test_no_overlap_raises():
    with pytest.raises(ValueError):
        paired_delta([_row("s1", 1, 1.0)], [_row("s2", 1, 1.0)])


def test_table_and_serialisation(tmp_path):
    a = [_row("s1", 1, 0.0), _row("s2", 1, 0.0)]
    b = [_row("s1", 1, 1.0), _row("s2", 1, 1.0)]
    result = paired_delta(a, b)
    assert isinstance(result, GateResult)
    assert "MEAN" in result.table()
    payload = result.as_dict()
    assert payload["accept"] is True and payload["n_stages"] == 2

    path = tmp_path / "a.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in a) + "\n", encoding="utf-8")
    assert len(load_rows(path)) == 2


def _pair_rows(stage, d10, d01, base_wins, cand_wins, n):
    """Synthetic paired rows with exact discordant counts."""
    import itertools
    base = [1] * base_wins + [0] * (n - base_wins)
    cand = [1] * cand_wins + [0] * (n - cand_wins)
    # arrange so the first d10 are (1,0) and the next d01 are (0,1)
    rows_a, rows_b = [], []
    for i in range(n):
        if i < d10:
            a, b = 1, 0
        elif i < d10 + d01:
            a, b = 0, 1
        else:
            a, b = (1, 1) if base[i] else (0, 0)
        rows_a.append({"stage": stage, "seed": i + 1, "three_star": a})
        rows_b.append({"stage": stage, "seed": i + 1, "three_star": b})
    return rows_a, rows_b


def test_mcnemar_exact_matches_binomial_tail():
    rows_a, rows_b = _pair_rows("lan", d10=0, d01=6, base_wins=7, cand_wins=13, n=20)
    result = paired_mcnemar(rows_a, rows_b, stage="lan")
    assert result.n == 20 and result.d10 == 0 and result.d01 == 6
    assert result.delta == pytest.approx(6 / 20)
    assert result.p_one_sided == pytest.approx(1 / 64)   # P(X>=6 | n=6, p=.5)
    assert result.accept is True


def test_mcnemar_no_discordant_pairs_is_not_significant():
    rows_a, rows_b = _pair_rows("lan", d10=0, d01=0, base_wins=10, cand_wins=10, n=20)
    result = paired_mcnemar(rows_a, rows_b, stage="lan")
    assert result.p_one_sided == 1.0 and result.p_two_sided == 1.0
    assert result.accept is False


def test_mcnemar_symmetric_two_sided():
    rows_a, rows_b = _pair_rows("lan", d10=5, d01=0, base_wins=15, cand_wins=10, n=20)
    result = paired_mcnemar(rows_a, rows_b, stage="lan")
    assert result.delta == pytest.approx(-0.25)
    # one-sided H1 is "candidate better": d01=0 -> p = 1; the two-sided test
    # doubles the smaller tail, P(X <= 0) = 1/32.
    assert result.p_one_sided == pytest.approx(1.0)
    assert result.p_two_sided == pytest.approx(2 / 32)


def test_package_gate_cli_replays_archived_rows(tmp_path):
    from scripts import package_gate

    rows_a, rows_b = _pair_rows("lan", d10=0, d01=7, base_wins=6, cand_wins=13, n=20)
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    a.write_text("\n".join(json.dumps(row) for row in rows_a), encoding="utf-8")
    b.write_text("\n".join(json.dumps(row) for row in rows_b), encoding="utf-8")

    code = package_gate.main([
        "--stage", "lan", "--seeds", "1,2", "--rows-a", str(a), "--rows-b", str(b),
        "--out", str(tmp_path / "reports"), "--tag", "pkg",
    ])
    assert code == 0
    report = tmp_path / "reports" / "pkg" / "package.md"
    assert report.exists() and "采纳" in report.read_text(encoding="utf-8")

    rows_a, rows_b = _pair_rows("lan", d10=5, d01=0, base_wins=15, cand_wins=10, n=20)
    a.write_text("\n".join(json.dumps(row) for row in rows_a), encoding="utf-8")
    b.write_text("\n".join(json.dumps(row) for row in rows_b), encoding="utf-8")
    assert package_gate.main([
        "--stage", "lan", "--seeds", "1,2", "--rows-a", str(a), "--rows-b", str(b),
        "--out", str(tmp_path / "reports"), "--tag", "pkg_bad",
    ]) == 1


def _tau_rows(stage, deltas_by_stage, k=5):
    """Rows where each stage has the requested net discordant count."""
    rows_a, rows_b = [], []
    seed = 100
    for stage, net in deltas_by_stage.items():
        # net = d01 - d10, |net| <= k; pad the rest with concordant pairs
        d01, d10 = (net, 0) if net >= 0 else (0, -net)
        concordant = k - d01 - d10
        for i in range(k):
            if i < d01:
                a, b = 0, 1
            elif i < d01 + d10:
                a, b = 1, 0
            else:
                a, b = 1, 1
            seed += 1
            rows_a.append({"stage": stage, "seed": seed, "three_star": a})
            rows_b.append({"stage": stage, "seed": seed, "three_star": b})
    return rows_a, rows_b


def test_estimate_tau_zero_when_stage_deltas_are_identical():
    rows_a, rows_b = _tau_rows("s", {"s1": 1, "s2": 1, "s3": 1, "s4": 1})
    est = estimate_tau(rows_a, rows_b)
    assert est.n_stages == 4 and est.k == 5
    assert est.tau == pytest.approx(0.0, abs=1e-9)


def test_estimate_tau_positive_when_stage_effects_differ():
    rows_a, rows_b = _tau_rows("s", {"s1": 0, "s2": 0, "s3": 2, "s4": 2})
    est = estimate_tau(rows_a, rows_b)
    # deltas [0,0,0.4,0.4] -> var_obs 0.04; noise per stage 0.048/0.048 -> mean 0.024
    assert est.var_obs == pytest.approx(0.04)
    assert est.noise == pytest.approx(0.024)
    assert est.tau == pytest.approx((0.04 - 0.024) ** 0.5)
