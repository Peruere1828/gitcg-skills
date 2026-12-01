from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import qoder_inspect as inspect_mod


def _row() -> dict:
    view = {
        "phase": "action",
        "round_number": 2,
        "current_turn": 0,
        "winner": 0,
        "players": [
            {
                "active_character_id": 1,
                "declared_end": False,
                "dice": [8, 4, 4],
                "hand_cards": [{"definition_id": 330006}],
                "pile_cards": [],
                "characters": [
                    {
                        "id": 1,
                        "definition_id": 1403,
                        "health": 7,
                        "max_health": 10,
                        "energy": 2,
                        "max_energy": 3,
                        "aura": 4,
                        "is_active": True,
                        "defeated": False,
                        "entities": [],
                    }
                ],
                "supports": [],
                "summons": [],
                "combat_statuses": [],
            },
            {
                "active_character_id": 2,
                "declared_end": False,
                "dice": [],
                "hand_cards": [],
                "pile_cards": [],
                "characters": [],
                "supports": [],
                "summons": [],
                "combat_statuses": [],
            },
        ],
    }
    return {
        "stage": "timmie",
        "seed": 12,
        "three_star": False,
        "stars": 2,
        "rounds": 4,
        "objectives": {"win": True, "defeated_less_than": False},
        "llm_calls": 20,
        "llm_errors": 0,
        "trace": ["R1 P0 技能 星斗归位", "R2 P0 技能 天街巡游"],
        "decision_views": [view],
        "decision_meta": [
            {
                "player": 0,
                "seat_step_index": 1,
                "request_type": "action",
                "chosen": "use_skill:0:1",
                "legal": ["use_skill:0:1", "declare_end:7:none"],
                "used_dice": [4],
                "decider": "llm",
            }
        ],
    }


def _fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(inspect_mod, "REPO", tmp_path)
    assets = tmp_path / "assets.json"
    assets.write_text(
        json.dumps({"data": [{"id": 1403, "name": "刻晴"}, {"id": 330006, "name": "莲花酥"}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(inspect_mod, "ASSETS", assets)
    rows = tmp_path / "rows.jsonl"
    rows.write_text(json.dumps(_row(), ensure_ascii=False) + "\n", encoding="utf-8")
    return rows


def test_board_at_step_renders_names_and_actions(tmp_path, monkeypatch):
    rows = _fixture(tmp_path, monkeypatch)
    loaded = inspect_mod._load_rows(str(rows))
    row = loaded[("timmie", 12)]
    board = inspect_mod._board(row, 0, inspect_mod._names())
    assert board["available"] is True
    assert board["request_type"] == "action"
    assert board["chosen"] == "use_skill:0:1"
    assert board["legal"] == ["use_skill:0:1", "declare_end:7:none"]
    assert board["players"][0]["characters"][0]["name"] == "刻晴"
    assert board["players"][0]["hand"] == ["莲花酥"]
    assert board["players"][0]["dice"] == ["万", "雷", "雷"]
    assert board["players"][0]["characters"][0]["hp"] == 7
    assert board["players"][1]["dice"] == "masked"
    assert board["players"][1]["hand"] == "masked"
    assert "masked" in board["note"]


def test_board_without_views_is_explicit(tmp_path, monkeypatch):
    rows = _fixture(tmp_path, monkeypatch)
    row = inspect_mod._load_rows(str(rows))[("timmie", 12)]
    row.pop("decision_views")
    board = inspect_mod._board(row, 0, {})
    assert board["available"] is False
    assert "trace-views" in board["reason"]
    assert board["trace"] == row["trace"]


def test_inspect_rejects_paths_outside_repo(tmp_path, monkeypatch):
    _fixture(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="escapes"):
        inspect_mod._resolve("../key.txt")
    with pytest.raises(SystemExit, match="blocked"):
        inspect_mod._resolve(".secrets/qoder_pat")


def test_case_marks_failed_objectives(tmp_path, monkeypatch):
    rows = _fixture(tmp_path, monkeypatch)
    row = inspect_mod._load_rows(str(rows))[("timmie", 12)]
    case = inspect_mod._case(row)
    assert case["failed"] == ["defeated_less_than"]
    assert case["views"] == 1
    assert case["trace_lines"] == 2
