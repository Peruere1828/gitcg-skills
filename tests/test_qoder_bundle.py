"""Bundle-level checks for the Qoder self-evolution analyst.

The validation block is intentionally aggregate-only: traces, decision views
and per-seed outcomes must never reach the agent. These tests pin that
boundary plus the aggregate summary shape.
"""

from scripts.qoder_evolve import _skill_history, _valid, _validation_cases, _validation_summary


def _row(seed: int, *, stars: int, three_star: bool, failed: str | None = None):
    objectives = {"win": stars >= 1, "win_within_rounds": stars >= 2,
                  "defeated_less_than": stars >= 3}
    if failed:
        objectives[failed] = False
    return {
        "stage": "chefmao",
        "seed": seed,
        "stars": stars,
        "three_star": three_star,
        "rounds": 4,
        "objectives": objectives,
        "llm_calls": 20,
        "llm_errors": 0,
        "source": "qoder_traced_r3",
        "trace": ["R1 P0 技能 天街巡游"],
        "decision_views": [{"phase": "action"}],
        "decision_meta": [{"chosen": "use_skill:0:1"}],
    }


def test_validation_cases_drop_trace_and_views():
    cases = _validation_cases([_row(41, stars=3, three_star=True)])
    assert len(cases) == 1
    case = cases[0]
    assert case["seed"] == 41
    assert case["three_star"] is True
    assert case["failed"] == []
    for key in ("trace", "decision_views", "decision_meta", "replay"):
        assert key not in case


def test_validation_summary_counts_failures():
    rows = [
        _row(41, stars=3, three_star=True),
        _row(42, stars=2, three_star=False, failed="defeated_less_than"),
    ]
    summary = _validation_summary(_validation_cases(rows))
    stage = summary["chefmao"]
    assert stage["n"] == 2
    assert stage["three_star"] == 1
    assert stage["three_star_rate"] == 0.5
    assert stage["objective_failures"]["defeated_less_than"] == 1


def test_invalid_rows_are_not_counted():
    bad = _row(43, stars=0, three_star=False)
    bad["error"] = "boom"
    truncated = _row(44, stars=0, three_star=False)
    truncated["truncated"] = True
    assert _valid([bad, truncated]) == []
    assert _validation_cases([bad, truncated]) == []


def test_skill_history_keeps_full_descriptions_and_filters_stage(tmp_path):
    import json

    payload = {
        "entries": [
            {
                "round": 0,
                "version": 6,
                "library": "base",
                "accepted": None,
                "skills": [
                    {
                        "skill_id": "skill_chefmao",
                        "layer": "stage_specific",
                        "skill_name": "chefmao",
                        "description": "长" * 5000,
                        "conditions": {"stages": ["chefmao"]},
                    },
                    {
                        "skill_id": "skill_timmie",
                        "layer": "stage_specific",
                        "skill_name": "timmie",
                        "description": "timmie skill",
                        "conditions": {"stages": ["timmie"]},
                    },
                ],
            }
        ]
    }
    path = tmp_path / "history.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    history = _skill_history(path, {"chefmao"})
    assert len(history) == 1
    assert [item["skill_id"] for item in history[0]["skills"]] == ["skill_chefmao"]
    assert len(history[0]["skills"][0]["description"]) == 5000
