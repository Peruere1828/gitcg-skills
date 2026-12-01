#!/usr/bin/env python3
"""Inspect a recorded GITCG run: compact rows, traces, and board-at-step.

The Qoder evolution agent uses this through ``tools/qoder/raw.mjs``; humans can
run it directly. It never replays a game: ``board`` reads the per-decision
``decision_views`` written by ``skillloop.run --trace-views``. Older rows
without views return the rendered trace and an explicit "exact view unavailable"
marker instead of inventing a board.

Usage::

    python -m scripts.qoder_inspect list --rows data/runs/evo_r6.jsonl
    python -m scripts.qoder_inspect row --rows ... --stage timmie --seed 12
    python -m scripts.qoder_inspect trace --rows ... --stage timmie --seed 12 --offset 0 --limit 40
    python -m scripts.qoder_inspect board --rows ... --stage timmie --seed 12 --step 5
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
ASSETS = REPO / "data/assets/expert_system_assets_chs_latest.json"
DENY = (".secrets", ".git", "node_modules", "reports/raw")
MAX_TEXT = 256 * 1024


def _resolve(path: str) -> Path:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = REPO / candidate
    resolved = candidate.resolve()
    if resolved != REPO and REPO not in resolved.parents:
        raise SystemExit(f"path escapes the workspace: {path}")
    rel = resolved.relative_to(REPO).as_posix()
    if any(rel == item or rel.startswith(f"{item}/") for item in DENY):
        raise SystemExit(f"path is blocked: {rel}")
    return resolved


def _load_rows(path: str) -> dict[tuple[str, int], dict[str, Any]]:
    resolved = _resolve(path)
    if not resolved.is_file():
        raise SystemExit(f"rows file not found: {path}")
    rows: dict[tuple[str, int], dict[str, Any]] = {}
    for line in resolved.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("stage") and row.get("seed") is not None:
            rows[(str(row["stage"]), int(row["seed"]))] = row
    return rows


def _names() -> dict[int, str]:
    if not ASSETS.exists():
        return {}
    try:
        payload = json.loads(ASSETS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    names: dict[int, str] = {}
    for item in payload.get("data") or ():
        if not isinstance(item, dict):
            continue
        if item.get("id") is not None and item.get("name"):
            names[int(item["id"])] = str(item["name"])
        for skill in item.get("skills") or ():
            if isinstance(skill, dict) and skill.get("id") is not None and skill.get("name"):
                names[int(skill["id"])] = str(skill["name"])
    return names


def _name(names: dict[int, str], definition_id: Any) -> str:
    try:
        value = int(definition_id)
    except (TypeError, ValueError):
        return str(definition_id)
    return names.get(value, f"#{value}")


def _dice(values: Any) -> list[str]:
    from skillloop.render import _dice_symbol

    return [_dice_symbol(int(value)) for value in (values or ())]


def _entity(names: dict[int, str], item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item.get("id"),
        "name": _name(names, item.get("definition_id")),
        "variables": item.get("variables") or {},
    }


def _player(names: dict[int, str], player: dict[str, Any], seat: str) -> dict[str, Any]:
    characters = []
    for character in player.get("characters") or ():
        if not isinstance(character, dict):
            continue
        characters.append(
            {
                "name": _name(names, character.get("definition_id")),
                "definition_id": character.get("definition_id"),
                "hp": character.get("health"),
                "max_hp": character.get("max_health"),
                "energy": character.get("energy"),
                "max_energy": character.get("max_energy"),
                "aura": character.get("aura"),
                "active": bool(character.get("is_active")),
                "defeated": bool(character.get("defeated")),
                "attachments": [
                    _entity(names, item)
                    for item in (character.get("entities") or ())
                    if isinstance(item, dict)
                ],
            }
        )
    is_opponent = seat != "P0"
    dice = player.get("dice") or ()
    hand = [
        _name(names, item.get("definition_id"))
        for item in (player.get("hand_cards") or ())
        if isinstance(item, dict)
    ]
    return {
        "seat": seat,
        "active_character_id": player.get("active_character_id"),
        "declared_end": bool(player.get("declared_end")),
        # The recorded player_view is masked: opponent dice/hand are hidden.
        "dice": "masked" if is_opponent else _dice(dice),
        "hand": "masked" if is_opponent else hand,
        "pile_count": len(player.get("pile_cards") or ()),
        "characters": characters,
        "supports": [
            _entity(names, item)
            for item in (player.get("supports") or ())
            if isinstance(item, dict)
        ],
        "summons": [
            _entity(names, item)
            for item in (player.get("summons") or ())
            if isinstance(item, dict)
        ],
        "statuses": [
            _entity(names, item)
            for item in (player.get("combat_statuses") or ())
            if isinstance(item, dict)
        ],
    }


def _board(row: dict[str, Any], step: int, names: dict[int, str]) -> dict[str, Any]:
    views = row.get("decision_views") or []
    meta = row.get("decision_meta") or []
    if not views:
        return {
            "available": False,
            "reason": "row has no decision_views; rerun skillloop.run with --trace-views",
            "stage": row.get("stage"),
            "seed": row.get("seed"),
            "trace": (row.get("trace") or [])[:80],
        }
    if step < 0 or step >= len(views):
        return {
            "available": False,
            "reason": f"step {step} outside 0..{len(views) - 1}",
            "n_views": len(views),
        }
    view = views[step] or {}
    decision = meta[step] if step < len(meta) else {}
    players = view.get("players") or []
    return {
        "available": True,
        "stage": row.get("stage"),
        "seed": row.get("seed"),
        "step": step,
        "n_views": len(views),
        "request_type": decision.get("request_type"),
        "player": decision.get("player"),
        "seat_step_index": decision.get("seat_step_index"),
        "chosen": decision.get("chosen"),
        "decider": decision.get("decider"),
        "legal": list(decision.get("legal") or ())[:24],
        "used_dice": _dice(decision.get("used_dice")),
        "phase": view.get("phase"),
        "round": view.get("round_number"),
        "current_turn": view.get("current_turn"),
        "winner": view.get("winner"),
        "note": "stored player_view is masked: P1 dice/hand are hidden; "
                "use read_trace or the LLM prompt log for public opponent dice when available",
        "players": [
            _player(names, player, f"P{index}")
            for index, player in enumerate(players)
            if isinstance(player, dict)
        ],
    }


def _case(row: dict[str, Any]) -> dict[str, Any]:
    objectives = row.get("objectives") or {}
    return {
        "stage": row.get("stage"),
        "seed": row.get("seed"),
        "three_star": bool(row.get("three_star")),
        "stars": row.get("stars"),
        "rounds": row.get("rounds"),
        "failed": [name for name, ok in objectives.items() if not ok],
        "llm_calls": row.get("llm_calls"),
        "llm_errors": row.get("llm_errors"),
        "trace_lines": len(row.get("trace") or ()),
        "views": len(row.get("decision_views") or ()),
        "provider": row.get("provider"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("list", "row", "trace", "board"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--rows", required=True)
        if name != "list":
            cmd.add_argument("--stage", required=True)
            cmd.add_argument("--seed", required=True, type=int)
        if name == "list":
            cmd.add_argument("--stage", default="")
            cmd.add_argument("--seed", type=int, default=None)
            cmd.add_argument("--limit", type=int, default=40)
        if name == "trace":
            cmd.add_argument("--offset", type=int, default=0)
            cmd.add_argument("--limit", type=int, default=80)
        if name == "board":
            cmd.add_argument("--step", required=True, type=int)
    args = parser.parse_args(argv)

    rows = _load_rows(args.rows)
    if args.command == "list":
        items = list(rows.values())
        if args.stage:
            items = [row for row in items if row.get("stage") == args.stage]
        if args.seed is not None:
            items = [row for row in items if int(row.get("seed")) == args.seed]
        items.sort(key=lambda row: (str(row.get("stage")), int(row.get("seed"))))
        payload = {
            "rows": args.rows,
            "n": len(items),
            "cases": [_case(row) for row in items[: max(1, args.limit)]],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    key = (str(args.stage), int(args.seed))
    row = rows.get(key)
    if row is None:
        raise SystemExit(f"game not found: {args.stage}/{args.seed}")
    if args.command == "row":
        keep = {
            "stage", "seed", "deck", "group", "card_version", "library_root",
            "library_version", "model", "provider", "credits", "cost_usd",
            "three_star", "stars", "objectives", "n_objectives", "rounds",
            "winner", "llm_calls", "llm_errors", "seconds", "error", "truncated",
            "prompt_version", "system_hash", "injected_skills", "cited_skills",
        }
        payload = {key: row.get(key) for key in keep if key in row}
        payload["trace_lines"] = len(row.get("trace") or ())
        payload["views"] = len(row.get("decision_views") or ())
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    if args.command == "trace":
        lines = list(row.get("trace") or ())
        start = max(0, args.offset)
        end = min(len(lines), start + max(1, args.limit))
        print(
            json.dumps(
                {
                    "stage": row.get("stage"),
                    "seed": row.get("seed"),
                    "total": len(lines),
                    "offset": start,
                    "lines": lines[start:end],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    if args.command == "board":
        print(json.dumps(_board(row, args.step, _names()), ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
