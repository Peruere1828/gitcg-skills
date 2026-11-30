"""Paired per-stage statistics for skill-library admission (INNOVATION: gate).

The design follows the project's evaluation protocol:

* **Pair at ``(stage, seed)``** — the same deal is played by both library versions, so
  the stage's difficulty cancels instead of dominating the variance (the 16 stages
  range from ~0.2 to ~1.0 three-star rate).
* **Aggregate per stage, then a paired t across stages** — 16 stages give 15 degrees of
  freedom; that is the honest unit because a stage is a cluster of seeds.
* **Decision rule** — a new library version is admitted only when the 95% CI lower
  bound of the mean per-stage delta is above zero (pre-registered in
  ``docs/EVAL_PROTOCOL.md``).

Nothing here talks to the engine: input is rows of per-game results, so the gate can
be unit-tested and re-run on archived logs.
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

# two-sided 95% t quantiles (df = 1..30); 1.96 beyond.
_T95 = {
    1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
    8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145,
    15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080,
    22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048,
    29: 2.045, 30: 2.042,
}


def t95(df: int) -> float:
    return _T95.get(int(df), 1.96)


@dataclass
class StageDelta:
    stage: str
    n: int
    rate_a: float
    rate_b: float
    delta: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "n": self.n,
            "rate_a": round(self.rate_a, 4),
            "rate_b": round(self.rate_b, 4),
            "delta": round(self.delta, 4),
        }


@dataclass
class GateResult:
    mean_delta: float
    ci_low: float
    ci_high: float
    n_stages: int
    n_pairs: int
    per_stage: list[StageDelta] = field(default_factory=list)
    dropped: int = 0

    @property
    def accept(self) -> bool:
        return self.ci_low > 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "mean_delta": round(self.mean_delta, 4),
            "ci_low": round(self.ci_low, 4),
            "ci_high": round(self.ci_high, 4),
            "n_stages": self.n_stages,
            "n_pairs": self.n_pairs,
            "dropped_pairs": self.dropped,
            "accept": self.accept,
            "per_stage": [item.as_dict() for item in self.per_stage],
        }

    def table(self) -> str:
        lines = [f"{'stage':16s} {'n':>4s} {'A':>6s} {'B':>6s} {'Δ':>7s}"]
        for item in sorted(self.per_stage, key=lambda d: d.delta):
            lines.append(
                f"{item.stage:16s} {item.n:4d} {item.rate_a:6.3f} {item.rate_b:6.3f} {item.delta:+7.3f}"
            )
        lines.append(
            f"{'MEAN':16s} {'':>4s} {'':>6s} {'':>6s} {self.mean_delta:+7.3f}"
            f"   95% CI [{self.ci_low:+.3f}, {self.ci_high:+.3f}]  accept={self.accept}"
        )
        return "\n".join(lines)


def load_rows(path: str | Path) -> list[dict[str, Any]]:
    """Read a per-game JSONL log (one row per played game)."""
    rows = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _index(rows: Iterable[dict[str, Any]], value: str) -> dict[tuple[str, int], float]:
    out: dict[tuple[str, int], float] = {}
    for row in rows:
        if row.get("error") or row.get("truncated"):
            continue
        stage = str(row.get("stage") or "")
        seed = row.get("seed")
        if not stage or seed is None:
            continue
        out[(stage, int(seed))] = float(row.get(value, 0.0))
    return out


@dataclass
class RoundsStageDelta:
    stage: str
    n: int
    rounds_a: float
    rounds_b: float
    delta: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "n": self.n,
            "rounds_a": round(self.rounds_a, 4),
            "rounds_b": round(self.rounds_b, 4),
            "delta": round(self.delta, 4),
        }


@dataclass
class RoundsGateResult:
    """Paired rounds-to-three-star comparison.

    Rounds are only comparable when both arms reached three stars: a game that
    failed an objective has no "rounds to 3★".  ``delta = rounds_b - rounds_a``,
    so a negative delta means arm ``b`` is **faster**.  The decision rule is
    ``ci_high < 0``.

    The unconditional means (``mean_rounds_a/b/delta``) are context only; they
    are computed over every shared ``(stage, seed)`` pair with a measurable
    round count, whether or not either arm was three-star.
    """

    mean_delta: float | None
    ci_low: float | None
    ci_high: float | None
    n_stages: int
    n_pairs: int
    n_dropped: int
    per_stage: list[RoundsStageDelta] = field(default_factory=list)
    mean_rounds_a: float | None = None
    mean_rounds_b: float | None = None
    mean_rounds_delta: float | None = None
    n_all_pairs: int = 0
    n_rounds_pairs: int = 0
    dropped_not_three_star: int = 0
    dropped_missing_rounds: int = 0
    insufficient: bool = False
    reason: str = ""

    @property
    def accept(self) -> bool:
        return not self.insufficient and self.ci_high is not None and self.ci_high < 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "mean_delta": _round_or_none(self.mean_delta),
            "ci_low": _round_or_none(self.ci_low),
            "ci_high": _round_or_none(self.ci_high),
            "n_stages": self.n_stages,
            "n_pairs": self.n_pairs,
            "n_dropped": self.n_dropped,
            "n_all_pairs": self.n_all_pairs,
            "n_rounds_pairs": self.n_rounds_pairs,
            "dropped_not_three_star": self.dropped_not_three_star,
            "dropped_missing_rounds": self.dropped_missing_rounds,
            "insufficient": self.insufficient,
            "reason": self.reason,
            "accept": self.accept,
            "mean_rounds_a": _round_or_none(self.mean_rounds_a),
            "mean_rounds_b": _round_or_none(self.mean_rounds_b),
            "mean_rounds_delta": _round_or_none(self.mean_rounds_delta),
            "per_stage": [item.as_dict() for item in self.per_stage],
        }

    def table(self) -> str:
        lines = [f"{'stage':16s} {'n':>4s} {'A':>7s} {'B':>7s} {'Δ':>7s}"]
        for item in sorted(self.per_stage, key=lambda d: d.delta):
            lines.append(
                f"{item.stage:16s} {item.n:4d} {item.rounds_a:7.2f} "
                f"{item.rounds_b:7.2f} {item.delta:+7.2f}"
            )
        if self.insufficient:
            lines.append(
                f"{'MEAN':16s} {'':>4s} {'':>7s} {'':>7s} "
                f"{'—' if self.mean_delta is None else f'{self.mean_delta:+.2f}':>7s}"
                f"   insufficient ({self.reason})  accept=False"
            )
        else:
            lines.append(
                f"{'MEAN':16s} {'':>4s} {'':>7s} {'':>7s} {self.mean_delta:+7.2f}"
                f"   95% CI [{self.ci_low:+.2f}, {self.ci_high:+.2f}]"
                f"  accept={self.accept}"
            )
        return "\n".join(lines)


@dataclass
class McNemarResult:
    """Exact paired test for one stage (the unit a package is judged on)."""

    stage: str
    n: int
    wins_a: int
    wins_b: int
    d10: int          # a wins, b loses
    d01: int          # b wins, a loses
    delta: float      # rate_b - rate_a
    p_one_sided: float  # H1: b > a
    p_two_sided: float

    @property
    def accept(self) -> bool:
        return self.p_one_sided < 0.025

    def as_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "n": self.n,
            "wins_a": self.wins_a,
            "wins_b": self.wins_b,
            "d10": self.d10,
            "d01": self.d01,
            "delta": round(self.delta, 4),
            "p_one_sided": round(self.p_one_sided, 6),
            "p_two_sided": round(self.p_two_sided, 6),
        }


def _binom_tail(k: int, n: int) -> float:
    """P(X >= k) for X ~ Binomial(n, 0.5), exact."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return sum(math.comb(n, i) for i in range(k, n + 1)) / (2 ** n)


def paired_mcnemar(
    rows_a: Sequence[dict[str, Any]],
    rows_b: Sequence[dict[str, Any]],
    *,
    stage: str | None = None,
) -> McNemarResult:
    """Exact McNemar on one stage's paired ``(seed)`` games.

    Used for per-package attribution: a package changes one stage, so the honest
    unit is that stage's seeds, not a mean over 16 stages (which dilutes a
    stage-local effect by 1/16 and pays ``t(K-1)``).
    """
    index_a = _index(rows_a, "three_star")
    index_b = _index(rows_b, "three_star")
    shared = [(st, seed) for (st, seed) in sorted(set(index_a) & set(index_b))
              if stage is None or st == stage]
    if not shared:
        raise ValueError("no shared (stage, seed) pairs for the requested stage")
    d10 = sum(1 for key in shared if index_a[key] and not index_b[key])
    d01 = sum(1 for key in shared if index_b[key] and not index_a[key])
    n = len(shared)
    wins_a = sum(1 for key in shared if index_a[key])
    wins_b = sum(1 for key in shared if index_b[key])
    discordant = d10 + d01
    one = _binom_tail(d01, discordant) if discordant else 1.0
    two = min(1.0, 2 * min(one, _binom_tail(d10, discordant))) if discordant else 1.0
    return McNemarResult(
        stage=stage or shared[0][0],
        n=n,
        wins_a=wins_a,
        wins_b=wins_b,
        d10=d10,
        d01=d01,
        delta=(wins_b - wins_a) / n,
        p_one_sided=one,
        p_two_sided=two,
    )


@dataclass
class TauEstimate:
    """Between-stage heterogeneity of a candidate's true effect (moments)."""

    n_stages: int
    k: float
    q: float
    var_obs: float
    noise: float
    tau: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "n_stages": self.n_stages,
            "k_per_stage": round(self.k, 3),
            "q": round(self.q, 4),
            "var_obs": round(self.var_obs, 5),
            "noise": round(self.noise, 5),
            "tau": round(self.tau, 4),
        }


def estimate_tau(
    rows_a: Sequence[dict[str, Any]],
    rows_b: Sequence[dict[str, Any]],
) -> TauEstimate:
    """Method-of-moments estimate of the between-stage effect heterogeneity.

    For each stage the paired delta and its binomial variance are computed from
    the discordant counts; ``tau^2 = var(observed stage deltas) - mean(noise)``.
    This is a planning parameter (it only has 16 stages of information), not a
    model fit.
    """
    index_a = _index(rows_a, "three_star")
    index_b = _index(rows_b, "three_star")
    per: dict[str, list[tuple[int, int]]] = {}
    for (stage, _seed) in sorted(set(index_a) & set(index_b)):
        a, b = index_a[(stage, _seed)], index_b[(stage, _seed)]
        per.setdefault(stage, []).append((int(bool(a)), int(bool(b))))
    if not per:
        raise ValueError("no shared (stage, seed) pairs")
    deltas: list[float] = []
    noises: list[float] = []
    discordant = 0
    total = 0
    for pairs in per.values():
        n = len(pairs)
        d10 = sum(1 for a, b in pairs if a and not b)
        d01 = sum(1 for a, b in pairs if b and not a)
        delta = (d01 - d10) / n
        deltas.append(delta)
        noises.append(((d10 + d01) / n - delta * delta) / n)
        discordant += d10 + d01
        total += n
    var_obs = statistics.pvariance(deltas)
    mean_noise = statistics.fmean(noises)
    return TauEstimate(
        n_stages=len(deltas),
        k=total / len(deltas),
        q=discordant / total,
        var_obs=var_obs,
        noise=mean_noise,
        tau=math.sqrt(max(0.0, var_obs - mean_noise)),
    )


def _round_or_none(value: float | None) -> float | None:
    return None if value is None else round(float(value), 4)


def _rounds_value(row: dict[str, Any]) -> int | None:
    """Measurable round count; ``None``/``0`` means no usable length."""
    raw = row.get("rounds")
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _row_index(rows: Iterable[dict[str, Any]]) -> dict[tuple[str, int], dict[str, Any]]:
    out: dict[tuple[str, int], dict[str, Any]] = {}
    for row in rows:
        if row.get("error") or row.get("truncated"):
            continue
        stage = str(row.get("stage") or "")
        seed = row.get("seed")
        if not stage or seed is None:
            continue
        out[(stage, int(seed))] = row
    return out


def paired_rounds(
    rows_a: Sequence[dict[str, Any]],
    rows_b: Sequence[dict[str, Any]],
    *,
    value: str = "three_star",
) -> RoundsGateResult:
    """Paired ``(stage, seed)`` comparison of rounds, conditional on 3★.

    A pair enters the test only when **both** arms have ``value`` truthy
    (``three_star`` by default).  Rounds are then compared per stage; the mean
    per-stage delta is tested with the same t interval as :func:`paired_delta`.
    ``insufficient`` is set (and no CI is produced) when the subset has fewer
    than two stages or fewer than five pairs.
    """
    index_a = _row_index(rows_a)
    index_b = _row_index(rows_b)
    shared = sorted(set(index_a) & set(index_b))

    both_three: list[tuple[str, int]] = []
    dropped_not_three = 0
    for key in shared:
        if bool(index_a[key].get(value)) and bool(index_b[key].get(value)):
            both_three.append(key)
        else:
            dropped_not_three += 1

    usable: list[tuple[str, int]] = []
    dropped_missing_rounds = 0
    for key in both_three:
        if _rounds_value(index_a[key]) is None or _rounds_value(index_b[key]) is None:
            dropped_missing_rounds += 1
        else:
            usable.append(key)

    # Unconditional context: every shared pair with a measurable length on both
    # sides, regardless of the three-star outcome.
    all_rounds = [
        (key, _rounds_value(index_a[key]), _rounds_value(index_b[key]))
        for key in shared
        if _rounds_value(index_a[key]) is not None
        and _rounds_value(index_b[key]) is not None
    ]

    per_stage_values: dict[str, list[float]] = {}
    for key in usable:
        per_stage_values.setdefault(key[0], []).append(
            float(_rounds_value(index_b[key]) - _rounds_value(index_a[key]))
        )

    stage_deltas: list[RoundsStageDelta] = []
    for stage, deltas in sorted(per_stage_values.items()):
        keys = [key for key in usable if key[0] == stage]
        stage_deltas.append(
            RoundsStageDelta(
                stage=stage,
                n=len(deltas),
                rounds_a=statistics.fmean(_rounds_value(index_a[key]) for key in keys),
                rounds_b=statistics.fmean(_rounds_value(index_b[key]) for key in keys),
                delta=statistics.fmean(deltas),
            )
        )

    n_pairs = len(usable)
    if stage_deltas:
        mean_delta: float | None = statistics.fmean(item.delta for item in stage_deltas)
    else:
        mean_delta = None

    insufficient = len(stage_deltas) < 2 or n_pairs < 5
    ci_low: float | None = None
    ci_high: float | None = None
    if not insufficient and mean_delta is not None:
        values = [item.delta for item in stage_deltas]
        se = statistics.stdev(values) / math.sqrt(len(values))
        half = t95(len(values) - 1) * se
        ci_low = mean_delta - half
        ci_high = mean_delta + half

    if insufficient:
        reason = (
            "needs at least 2 stages and 5 paired three-star games; "
            f"got {len(stage_deltas)} stage(s) and {n_pairs} pair(s)"
        )
    else:
        reason = ""

    if all_rounds:
        mean_rounds_a: float | None = statistics.fmean(item[1] for item in all_rounds)
        mean_rounds_b: float | None = statistics.fmean(item[2] for item in all_rounds)
        mean_rounds_delta: float | None = statistics.fmean(
            item[2] - item[1] for item in all_rounds
        )
    else:
        mean_rounds_a = mean_rounds_b = mean_rounds_delta = None

    return RoundsGateResult(
        mean_delta=mean_delta,
        ci_low=ci_low,
        ci_high=ci_high,
        n_stages=len(stage_deltas),
        n_pairs=n_pairs,
        n_dropped=len(shared) - n_pairs,
        per_stage=stage_deltas,
        mean_rounds_a=mean_rounds_a,
        mean_rounds_b=mean_rounds_b,
        mean_rounds_delta=mean_rounds_delta,
        n_all_pairs=len(shared),
        n_rounds_pairs=len(all_rounds),
        dropped_not_three_star=dropped_not_three,
        dropped_missing_rounds=dropped_missing_rounds,
        insufficient=insufficient,
        reason=reason,
    )


def aggregate_stage_deltas(
    stage_deltas: Sequence[StageDelta],
    *,
    n_pairs: int,
    dropped: int = 0,
) -> GateResult:
    """Turn per-stage deltas into the pre-registered gate result.

    The mean of the per-stage deltas is tested with a t interval over **stages**
    (df = stages - 1). This is the single implementation of the decision rule;
    :func:`paired_delta` builds the deltas and calls it, and an admission ledger
    can be re-verified from its archived ``per_stage`` rows without replaying
    the games.
    """
    values = [item.delta for item in stage_deltas]
    if not values:
        raise ValueError("no per-stage deltas")
    mean_delta = statistics.fmean(values)
    if len(values) > 1:
        se = statistics.stdev(values) / math.sqrt(len(values))
        half = t95(len(values) - 1) * se
    else:
        half = float("inf")
    return GateResult(
        mean_delta=mean_delta,
        ci_low=mean_delta - half,
        ci_high=mean_delta + half,
        n_stages=len(stage_deltas),
        n_pairs=int(n_pairs),
        per_stage=list(stage_deltas),
        dropped=int(dropped),
    )


def paired_delta(
    rows_a: Sequence[dict[str, Any]],
    rows_b: Sequence[dict[str, Any]],
    *,
    value: str = "three_star",
) -> GateResult:
    """Paired ``(stage, seed)`` comparison of two libraries / groups.

    ``rows_b − rows_a`` is reported: positive means the candidate (b) is better.
    """
    index_a = _index(rows_a, value)
    index_b = _index(rows_b, value)
    shared = sorted(set(index_a) & set(index_b))
    if not shared:
        raise ValueError("no shared (stage, seed) pairs; the two runs are not comparable")

    per_stage: dict[str, list[float]] = {}
    for key in shared:
        per_stage.setdefault(key[0], []).append(index_b[key] - index_a[key])

    stage_deltas: list[StageDelta] = []
    for stage, deltas in sorted(per_stage.items()):
        n = len(deltas)
        rate_a = statistics.fmean(index_a[(stage, seed)] for (st, seed) in shared if st == stage)
        rate_b = statistics.fmean(index_b[(stage, seed)] for (st, seed) in shared if st == stage)
        stage_deltas.append(
            StageDelta(stage=stage, n=n, rate_a=rate_a, rate_b=rate_b, delta=statistics.fmean(deltas))
        )

    return aggregate_stage_deltas(
        stage_deltas,
        n_pairs=len(shared),
        dropped=len(index_a) + len(index_b) - 2 * len(shared),
    )
