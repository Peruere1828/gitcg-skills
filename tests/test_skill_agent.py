from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from envs.decks import deck_spec
from envs.match import asdict_decision, run_match
from envs.policy import expert_policy
from common.seeding import derive_seed
from reps.action_adapter import BuiltDecisionContext
from reps.schema import DecisionContext, DecisionType, LowLevelActionSpec, OptionKind
from skillloop.agent import AgentConfig, SkillAgentPolicy, parse_choice, parse_note
from skillloop.cards import card_kind
from skillloop.library import SkillLibrary
from skillloop.render import ObjectiveDetail, StateRenderer, TaskSpec
from skillloop.schema import Skill, SkillConditions


# -- fakes -------------------------------------------------------------------
@dataclass
class _Named:
    name: str


class _FakeAssets:
    def card(self, definition_id: int) -> _Named:
        return _Named(f"card{definition_id}")

    def character(self, definition_id: int) -> _Named:
        return _Named(f"char{definition_id}")

    def skill(self, definition_id: int) -> _Named:
        return _Named(f"skill{definition_id}")


class _FakeClient:
    def __init__(self, reply: str | None | list[str | None] = '{"choice": 1}') -> None:
        self.reply = reply
        self.calls: list[list[dict[str, str]]] = []
        self.kwargs: list[dict[str, Any]] = []

    def chat(self, messages, **kwargs) -> str | None:
        self.calls.append(messages)
        self.kwargs.append(kwargs)
        if isinstance(self.reply, list):
            return self.reply[min(len(self.calls) - 1, len(self.reply) - 1)]
        return self.reply


class _Base:
    name = "base"

    def __init__(self) -> None:
        self.calls = 0

    def choose(self, built) -> int:
        self.calls += 1
        return int(built.context.legal_low_level_codes[0])


def _built(n: int = 3, request: DecisionType = DecisionType.ACTION) -> BuiltDecisionContext:
    specs = tuple(
        LowLevelActionSpec(
            action_code=100 + i,
            request_type=request,
            kind=OptionKind.ACTION_USE_SKILL,
            label=f"skill{i}",
            subject_definition_id=i,
        )
        for i in range(n)
    )
    context = DecisionContext(
        acting_player=0,
        request_type=request,
        step_index=7,
        full_state=None,      # renderer only touches player_view (None -> placeholder)
        legal_low_level_codes=tuple(spec.action_code for spec in specs),
        legal_low_level_specs=specs,
        legal_low_level_mask=tuple(True for _ in specs),
    )
    return BuiltDecisionContext(
        context=context,
        payload_by_low_level_code={},
        label_by_low_level_code={},
        low_to_high_code={},
    )


def _agent(client: _FakeClient, *, library: SkillLibrary | None = None, **config) -> SkillAgentPolicy:
    task = TaskSpec(stage="wagner", display="瓦格纳", objectives=("5回合内胜利",), deck="superconduct_aggro")
    return SkillAgentPolicy(
        _Base(),
        client,
        renderer=StateRenderer(_FakeAssets(), opponent_name="NPC"),
        task=task,
        library=library,
        config=AgentConfig(**config),
    )


# -- parse -------------------------------------------------------------------
def test_parse_choice_accepts_valid_json():
    index, used, error = parse_choice('{"choice": 2, "used": ["a", "b", "c"]}', 4)
    assert (index, used, error) == (2, ("a", "b"), None)  # capped at 2 ids


def test_parse_choice_rejects_out_of_range_and_garbage():
    assert parse_choice('{"choice": 9}', 3) == (None, (), "choice_out_of_range")
    assert parse_choice("not json", 3) == (None, (), "unparseable")
    assert parse_choice(None, 3) == (None, (), "empty_response")
    assert parse_choice('{"choice": "x"}', 3) == (None, (), "choice_not_int")


def test_parse_choice_accepts_single_string_used():
    index, used, error = parse_choice('{"choice": 0, "used": "only_one"}', 2)
    assert (index, used, error) == (0, ("only_one",), None)


# -- policy ------------------------------------------------------------------
def test_agent_maps_choice_index_to_action_code():
    client = _FakeClient('{"choice": 2}')
    agent = _agent(client)
    code = agent.choose(_built(3))
    assert code == 102                      # third candidate
    assert len(client.calls) == 1
    assert agent.decisions[0].n_candidates == 3


def test_agent_sends_no_thinking_and_small_json_budget():
    client = _FakeClient('{"choice": 1}')
    agent = _agent(client)
    agent.choose(_built(3))
    kwargs = client.kwargs[0]
    assert kwargs["reasoning_effort"] == "none"   # in-game decisions never think
    assert kwargs["max_tokens"] == 64             # pure JSON reply, no reasoning budget
    assert AgentConfig().max_tokens == 64


def test_agent_falls_back_on_unparseable_reply():
    client = _FakeClient("garbage")
    agent = _agent(client)
    code = agent.choose(_built(3))
    assert code == 100                      # base policy's first legal action
    assert agent.decisions[0].error == "unparseable"


def test_agent_skips_forced_and_disallowed_requests():
    client = _FakeClient()
    agent = _agent(client)
    assert agent.choose(_built(1)) == 100   # only one legal action -> no call
    assert client.calls == []
    mulligan = _built(3, request=DecisionType.SELECT_CARD)
    assert agent.choose(mulligan) == 100    # request type not in config
    assert client.calls == []


def test_agent_injects_skills_and_filters_citations():
    lib = SkillLibrary.from_skills([
        Skill(skill_id="speed_equip", skill_name="速攻少装备", description="速攻关只打一张装备牌"),
        Skill(skill_id="other", skill_name="其他", description="换人前先看对方爆发"),
    ])
    client = _FakeClient('{"choice": 0, "used": ["speed_equip", "invented"]}')
    agent = _agent(client, library=lib, top_k=2)
    agent.choose(_built(3))
    system = client.calls[0][0]["content"]
    assert "speed_equip" in system
    assert agent.decisions[0].used == ("speed_equip",)   # unknown id dropped


def test_long_skill_description_reaches_system_prompt_verbatim():
    """Detailed extracted prompts must not be truncated on the way into the model."""
    long_description = (
        "起手：先找武器牌，没有就换掉全部非角色牌。" * 20
        + "自查：如果第3回合还没打出第一件装备，立刻停止铺场，转去抢血。END_MARKER"
    )
    lib = SkillLibrary.from_skills([
        Skill(skill_id="long_plan", skill_name="长提示", description=long_description),
    ])
    client = _FakeClient('{"choice": 0}')
    agent = _agent(client, library=lib, top_k=1)
    agent.choose(_built(3))

    system = client.calls[0][0]["content"]
    assert len(long_description) > 400
    assert long_description in system             # render.py injects the full text


def test_system_prefix_is_built_once_per_game():
    client = _FakeClient('{"choice": 0}')
    agent = _agent(client)
    agent.choose(_built(3))
    first = agent.decisions[0].system_hash
    agent.choose(_built(3))
    assert agent.decisions[1].system_hash == first
    assert len(client.calls) == 2
    assert client.calls[0][0]["content"] == client.calls[1][0]["content"]


def test_call_budget_is_enforced():
    client = _FakeClient('{"choice": 0}')
    agent = _agent(client, max_calls_per_game=1)
    agent.choose(_built(3))
    agent.choose(_built(3))
    assert len(client.calls) == 1


def test_retrieval_matches_machine_objective_types_not_prompt_text():
    lib = SkillLibrary.from_skills([
        Skill(
            skill_id="speed",
            skill_name="速攻别拖",
            description="速攻关卡不要拖到后期",
            conditions=SkillConditions(objective_types=("win_within_rounds",)),
            layer="strategy",
        )
    ])
    client = _FakeClient('{"choice": 0}')

    def agent_for(types):
        task = TaskSpec(stage="wagner", display="瓦格纳", objectives=("5回合内胜利",),
                        deck="x", objective_types=types)
        return SkillAgentPolicy(_Base(), client, renderer=StateRenderer(_FakeAssets(), opponent_name="NPC"),
                                task=task, library=lib, config=AgentConfig(top_k=3))

    agent_for(("win_within_rounds",)).choose(_built(3))
    assert "speed" in client.calls[0][0]["content"]

    other = _FakeClient('{"choice": 0}')
    task = TaskSpec(stage="wagner", display="瓦格纳", objectives=("赢得胜利",), deck="x",
                    objective_types=("win",))
    SkillAgentPolicy(_Base(), other, renderer=StateRenderer(_FakeAssets(), opponent_name="NPC"),
                     task=task, library=lib, config=AgentConfig(top_k=3)).choose(_built(3))
    assert "speed" not in other.calls[0][0]["content"]


# -- pinned loadout ----------------------------------------------------------
def test_pinned_skills_replace_retrieval_and_keep_order():
    lib = SkillLibrary.from_skills([
        Skill(skill_id="alpha", skill_name="甲", description="第一"),
        Skill(skill_id="beta", skill_name="乙", description="第二"),
        Skill(skill_id="unpinned", skill_name="丙", description="不应出现"),
    ])
    client = _FakeClient('{"choice": 0}')
    agent = _agent(
        client, library=lib, top_k=3, pinned_skills=("beta", "alpha", "missing"),
    )
    agent.choose(_built(3))
    system = client.calls[0][0]["content"]
    assert "alpha" in system and "beta" in system
    assert "unpinned" not in system
    assert system.index("beta") < system.index("alpha")   # prompt order == pinned order


def test_pinned_skill_appears_once_in_the_skill_block():
    """A frozen loadout pin is injected exactly once and is citable."""
    lib = SkillLibrary.from_skills([
        Skill(skill_id="strat_burst", skill_name="爆发时机", description="留骰子给爆发"),
        Skill(skill_id="unpinned", skill_name="丙", description="不应出现"),
    ])
    client = _FakeClient('{"choice": 0, "used": ["strat_burst"]}')
    agent = _agent(client, library=lib, pinned_skills=("strat_burst",))
    agent.choose(_built(3))

    system = client.calls[0][0]["content"]
    skills_block = system.split("可参考的技能（来自历史经验，优先级低于关卡目标）：")[-1]
    assert skills_block.count("- [strat_burst]") == 1
    assert "- [unpinned]" not in skills_block
    assert agent.decisions[-1].used == ("strat_burst",)


def test_legacy_rule_pin_is_dropped_after_load(tmp_path):
    """A loadout may still name ``rule_*``; loading strips it, so it cannot be
    injected or cited twice (rules live in ``prompt_v2.GAME_RULES_V2``)."""
    import json as _json

    (tmp_path / "library.json").write_text(
        _json.dumps(
            {
                "library_version": 2,
                "skills": [
                    {"skill_id": "rule_burst", "skill_name": "元素爆发",
                     "description": "爆发需要能量", "layer": "rule"},
                    {"skill_id": "strat_burst", "skill_name": "爆发时机",
                     "description": "留骰子给爆发", "layer": "strategy"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    lib = SkillLibrary.load(tmp_path)
    client = _FakeClient('{"choice": 0, "used": ["rule_burst", "strat_burst"]}')
    agent = _agent(client, library=lib, pinned_skills=("rule_burst", "strat_burst"))
    agent.choose(_built(3))

    system = client.calls[0][0]["content"]
    assert "- [rule_burst]" not in system
    assert [skill.skill_id for skill in agent._skills] == ["strat_burst"]
    assert agent.decisions[-1].used == ("strat_burst",)


def test_pinned_skills_do_not_change_across_decisions():
    lib = SkillLibrary.from_skills([
        Skill(skill_id="alpha", skill_name="甲", description="第一"),
        Skill(skill_id="beta", skill_name="乙", description="第二"),
    ])
    client = _FakeClient('{"choice": 0}')
    agent = _agent(client, library=lib, pinned_skills=("alpha",))
    agent.choose(_built(3))
    first_system = client.calls[0][0]["content"]
    first_hash = agent.decisions[0].system_hash
    agent.choose(_built(3))
    assert client.calls[1][0]["content"] == first_system
    assert agent.decisions[1].system_hash == first_hash


# -- per-decision progress block --------------------------------------------
def _built_cards(card_ids: tuple[int, ...]) -> BuiltDecisionContext:
    specs = tuple(
        LowLevelActionSpec(
            action_code=200 + index,
            request_type=DecisionType.ACTION,
            kind=OptionKind.ACTION_PLAY_CARD,
            label=f"card{card_id}",
            subject_definition_id=int(card_id),
        )
        for index, card_id in enumerate(card_ids)
    )
    context = DecisionContext(
        acting_player=0,
        request_type=DecisionType.ACTION,
        step_index=8,
        full_state=None,
        legal_low_level_codes=tuple(spec.action_code for spec in specs),
        legal_low_level_specs=specs,
        legal_low_level_mask=tuple(True for _ in specs),
    )
    return BuiltDecisionContext(
        context=context,
        payload_by_low_level_code={},
        label_by_low_level_code={},
        low_to_high_code={},
    )


def test_progress_block_is_in_user_message_and_counts_our_card_plays():
    weapons = list(dict.fromkeys(
        card_id for card_id in deck_spec("superconduct_mika_attack").cards
        if card_kind(int(card_id)) == "weapon"
    ))[:2]
    assert len(weapons) == 2

    task = TaskSpec(
        stage="wagner",
        display="瓦格纳",
        objectives=("赢得胜利", "打出2张武器牌", "5回合内胜利"),
        deck="superconduct_mika_attack",
        objective_types=("win", "play_equipment_card", "win_within_rounds"),
        max_rounds=5,
        objective_details=(
            ObjectiveDetail("win", "赢得胜利"),
            ObjectiveDetail("play_equipment_card", "打出2张武器牌", count=2, kind="weapon"),
            ObjectiveDetail("win_within_rounds", "5回合内胜利", n=5),
        ),
    )
    client = _FakeClient('{"choice": 0}')
    agent = SkillAgentPolicy(
        _Base(), client, renderer=StateRenderer(_FakeAssets(), opponent_name="NPC"),
        task=task, config=AgentConfig(),
    )
    agent.choose(_built_cards(tuple(weapons)))
    first = client.calls[0][1]["content"]
    assert first.startswith("第")
    assert "三星要求≤5轮；对局上限15轮" in first
    assert "未完成目标：" in first
    assert "打出2张武器牌（我方已打0/2）" in first
    assert "赢得胜利（尚未达成）" in first

    agent.choose(_built_cards(tuple(weapons)))
    second = client.calls[1][1]["content"]
    assert "打出2张武器牌（我方已打1/2）" in second
    # system prefix is still byte-identical; only the user message moved
    assert client.calls[0][0]["content"] == client.calls[1][0]["content"]


# -- optional in-game scratchpad --------------------------------------------
def test_parse_note_flattens_and_ignores_bad_values():
    assert parse_note('{"choice": 0, "note": "先打武器\\n  再抢血"}') == "先打武器 再抢血"
    assert parse_note('{"choice": 0}') == ""
    assert parse_note('{"choice": 0, "note": 7}') == ""
    assert parse_note("garbage") == ""
    assert parse_note(None) == ""


def test_scratchpad_off_keeps_prompt_and_system_hash_unchanged():
    """Default arm must be byte-identical to a run without the flag at all."""
    task = TaskSpec(stage="wagner", display="瓦格纳", objectives=("5回合内胜利",), deck="x")
    client = _FakeClient('{"choice": 0}')

    def build(**config):
        return SkillAgentPolicy(
            _Base(), client,
            renderer=StateRenderer(_FakeAssets(), opponent_name="NPC"),
            task=task, config=AgentConfig(**config),
        )

    implicit = build()
    explicit = build(scratchpad=False)
    expected_system = StateRenderer(_FakeAssets(), opponent_name="NPC").system_message(
        task=task, skills=()
    )["content"]
    for agent in (implicit, explicit):
        agent.choose(_built(3))
        assert client.calls[-1][0]["content"] == expected_system
        assert "记录板" not in client.calls[-1][0]["content"]
        assert "记录板" not in client.calls[-1][1]["content"]
    assert implicit.decisions[0].system_hash == explicit.decisions[0].system_hash


def test_scratchpad_note_is_replayed_and_overwrites_previous_note():
    client = _FakeClient([
        '{"choice": 0, "note": "第一版：先铺场\\n再看爆发"}',
        '{"choice": 1, "note": "第二版：转抢血"}',
        '{"choice": 2}',                       # no note -> keep the latest one
    ])
    agent = _agent(client, scratchpad=True)

    agent.choose(_built(3))
    first_user = client.calls[0][1]["content"]
    assert first_user.startswith("本局记录板（上一决策）：\n（空；请先写本局路线与当前轮计划）\n\n")
    assert "记录板" in client.calls[0][0]["content"]       # widened output contract
    assert agent.decisions[0].note == "第一版：先铺场 再看爆发"
    assert agent.decisions[0].scratchpad_chars == len("第一版：先铺场 再看爆发")

    agent.choose(_built(3))
    second_user = client.calls[1][1]["content"]
    assert second_user.startswith("本局记录板（上一决策）：\n第一版：先铺场 再看爆发\n\n")
    assert agent.decisions[1].note == "第二版：转抢血"

    agent.choose(_built(3))
    third_user = client.calls[2][1]["content"]
    assert third_user.startswith("本局记录板（上一决策）：\n第二版：转抢血\n\n")
    assert "第一版" not in third_user
    assert agent.decisions[2].note == ""                    # no note in this reply
    assert agent._scratchpad == "第二版：转抢血"            # previous note retained
    # The system prefix is still stable across decisions when the scratchpad moves.
    assert client.calls[0][0]["content"] == client.calls[2][0]["content"]


def test_scratchpad_note_is_truncated_and_does_not_change_choice():
    long_note = "计" * 40
    client = _FakeClient(f'{{"choice": 2, "note": "{long_note}"}}')
    agent = _agent(client, scratchpad=True, note_max_chars=10, scratchpad_max_chars=10)
    code = agent.choose(_built(3))
    assert code == 102                                      # choice parsing unaffected
    assert agent.decisions[0].note == "计" * 10
    assert agent._scratchpad == "计" * 10
    assert agent.decisions[0].scratchpad_chars == 10


def test_scratchpad_bad_note_does_not_affect_choice():
    client = _FakeClient('{"choice": 1, "note": 42}')       # non-string note
    agent = _agent(client, scratchpad=True)
    assert agent.choose(_built(3)) == 101
    assert agent.decisions[0].choice == 1
    assert agent.decisions[0].note == ""
    assert agent._scratchpad == ""


def test_decision_as_dict_includes_note_and_scratchpad_chars():
    client = _FakeClient('{"choice": 0, "note": "计划"}')
    agent = _agent(client, scratchpad=True)
    agent.choose(_built(3))
    payload = agent.decisions[0].as_dict()
    assert payload["note"] == "计划"
    assert payload["scratchpad_chars"] == len("计划")


def test_scratchpad_is_per_policy_instance():
    client = _FakeClient(['{"choice": 0, "note": "我这一局的路线"}', '{"choice": 0}'])
    first = _agent(client, scratchpad=True)
    first.choose(_built(3))
    second = _agent(client, scratchpad=True)
    second.choose(_built(3))
    assert second._scratchpad == ""
    assert client.calls[1][1]["content"].startswith(
        "本局记录板（上一决策）：\n（空；请先写本局路线与当前轮计划）"
    )


# -- optional round-level plan ----------------------------------------------
def _round_view(round_number: int):
    player = SimpleNamespace(
        characters=(), dice=(), hand_cards=(), declared_end=False,
    )
    return SimpleNamespace(
        phase="action", round_number=round_number, current_turn=0,
        winner=None, players=(player, player),
    )


def _built_round(n: int, round_number: int) -> BuiltDecisionContext:
    built = _built(n)
    context = built.context
    return BuiltDecisionContext(
        context=DecisionContext(
            acting_player=context.acting_player,
            request_type=context.request_type,
            step_index=context.step_index,
            full_state=context.full_state,
            legal_low_level_codes=context.legal_low_level_codes,
            legal_low_level_specs=context.legal_low_level_specs,
            legal_low_level_mask=context.legal_low_level_mask,
            player_view=_round_view(round_number),
        ),
        payload_by_low_level_code=built.payload_by_low_level_code,
        label_by_low_level_code=built.label_by_low_level_code,
        low_to_high_code=built.low_to_high_code,
    )


def test_round_plan_reminds_once_per_round_and_replays_note():
    client = _FakeClient([
        '{"choice": 0, "note": "目标：抢血/路线：铺装备/风险：爆发/留骰：2"}',
        '{"choice": 1}',
        '{"choice": 2, "note": "目标：收尾/路线：打脸/风险：反打/留骰：0"}',
    ])
    agent = _agent(client, scratchpad=True, round_plan=True)

    agent.choose(_built_round(3, 1))
    first = client.calls[0][1]["content"]
    assert first.startswith("新一轮：请更新记录板")
    assert "每轮第一次决策" in client.calls[0][0]["content"]

    agent.choose(_built_round(3, 1))
    second = client.calls[1][1]["content"]
    assert "新一轮" not in second
    assert "第一版" not in second
    assert "目标：抢血/路线：铺装备/风险：爆发/留骰：2" in second

    agent.choose(_built_round(3, 2))
    third = client.calls[2][1]["content"]
    assert third.startswith("新一轮：请更新记录板")
    assert "本局记录板（上一决策）：\n目标：抢血" in third
    assert agent._last_plan_round == 2


def test_round_plan_requires_scratchpad():
    client = _FakeClient('{"choice": 0}')
    agent = _agent(client, round_plan=True)          # scratchpad off
    agent.choose(_built_round(3, 1))
    assert "新一轮" not in client.calls[0][1]["content"]
    assert "记录板" not in client.calls[0][0]["content"]


# -- optional base guard -----------------------------------------------------
def _guard_lib() -> SkillLibrary:
    return SkillLibrary.from_skills([
        Skill(skill_id="strat_x", skill_name="策略", description="策略层打法", layer="strategy"),
    ])


def test_base_guard_falls_back_without_evidence():
    lib = _guard_lib()
    # No citation, or a citation the model invented (not in the injected block):
    # neither justifies overriding the deck expert.
    for used in ((), ("unknown_skill",)):
        client = _FakeClient(
            '{"choice": 2' + (', "used": ["unknown_skill"]' if used else "") + "}"
        )
        agent = _agent(client, library=lib, pinned_skills=("strat_x",), base_guard=True)
        code = agent.choose(_built(3))
        assert code == 100                       # deck expert, not the model's 102
        decision = agent.decisions[-1]
        assert decision.guarded is True
        assert decision.final_code == 100
        assert decision.choice == 2              # model's raw pick is still recorded


def test_base_guard_keeps_model_choice_with_strategy_evidence():
    lib = _guard_lib()
    client = _FakeClient('{"choice": 2, "used": ["strat_x"]}')
    agent = _agent(client, library=lib, pinned_skills=("strat_x",), base_guard=True)
    assert agent.choose(_built(3)) == 102
    decision = agent.decisions[-1]
    assert decision.guarded is False
    assert decision.final_code == 102
    assert decision.as_dict()["guarded"] is False
    assert decision.as_dict()["final_code"] == 102


def test_base_guard_strict_requires_stage_evidence():
    lib = SkillLibrary.from_skills([
        Skill(skill_id="strat_x", skill_name="策略", description="策略层打法", layer="strategy"),
        Skill(skill_id="skill_wagner", skill_name="瓦格纳打法", description="本关打法", layer="strategy"),
    ])
    # 通用策略不算依据 -> 回退 base
    client = _FakeClient('{"choice": 2, "used": ["strat_x"]}')
    agent = _agent(
        client, library=lib, pinned_skills=("strat_x", "skill_wagner"),
        base_guard=True, base_guard_strict=True,
    )
    assert agent.choose(_built(3)) == 100
    assert agent.decisions[-1].guarded is True
    # 带当前关卡名的技能 -> 允许模型选择
    client = _FakeClient('{"choice": 2, "used": ["skill_wagner"]}')
    agent = _agent(
        client, library=lib, pinned_skills=("strat_x", "skill_wagner"),
        base_guard=True, base_guard_strict=True,
    )
    assert agent.choose(_built(3)) == 102
    assert agent.decisions[-1].guarded is False


def test_base_guard_strict_matches_stage_name_by_suffix_only():
    """``lan`` must not match ``skill_blanche`` through a substring."""
    lib = SkillLibrary.from_skills([
        Skill(skill_id="skill_blanche", skill_name="布兰奇打法", description="别的关卡", layer="strategy"),
    ])
    task = TaskSpec(stage="lan", display="蓝", objectives=("5回合内胜利",), deck="x")
    client = _FakeClient('{"choice": 2, "used": ["skill_blanche"]}')
    agent = SkillAgentPolicy(
        _Base(),
        client,
        renderer=StateRenderer(_FakeAssets(), opponent_name="NPC"),
        task=task,
        library=lib,
        config=AgentConfig(
            pinned_skills=("skill_blanche",),
            base_guard=True, base_guard_strict=True,
        ),
    )
    assert agent.choose(_built(3)) == 100
    assert agent.decisions[-1].guarded is True


# -- optional hard kind gate -------------------------------------------------
def test_override_kinds_blocks_other_candidate_kinds():
    client = _FakeClient('{"choice": 1}')
    agent = _agent(client, override_kinds=("action_use_skill",))
    assert agent.choose(_built_cards((100, 101))) == 200   # expert card play
    assert agent.decisions[-1].guarded is True


def test_override_kinds_allows_listed_kind():
    client = _FakeClient('{"choice": 2}')
    agent = _agent(client, override_kinds=("action_use_skill",))
    assert agent.choose(_built(3)) == 102
    assert agent.decisions[-1].guarded is False


# -- optional stage allowlist ------------------------------------------------
def test_override_stages_skips_the_model_outside_the_allowlist():
    client = _FakeClient('{"choice": 2}')
    agent = _agent(client, override_stages=("buyun",))
    assert agent.choose(_built(3)) == 100          # expert, wagner not allowed
    assert client.calls == []
    assert agent.decisions == []


def test_override_stages_calls_the_model_inside_the_allowlist():
    client = _FakeClient('{"choice": 2}')
    agent = _agent(client, override_stages=("wagner",))
    assert agent.choose(_built(3)) == 102
    assert len(client.calls) == 1


# -- provider reasoning (debug only) -----------------------------------------
def test_decision_records_reasoning_excerpt_and_finish_reason():
    client = _FakeClient('{"choice": 1}')
    client.last_reasoning = "先铺场再抢血"
    client.last_finish_reason = "stop"
    agent = _agent(client)
    agent.choose(_built(3))
    decision = agent.decisions[-1]
    assert decision.reasoning == "先铺场再抢血"
    assert decision.finish_reason == "stop"
    assert decision.as_dict()["reasoning"] == "先铺场再抢血"


# -- optional expert hint ----------------------------------------------------
def test_expert_hint_puts_the_base_recommendation_first():
    client = _FakeClient('{"choice": 0}')
    agent = _agent(client, expert_hint=True)
    agent.choose(_built(3))
    user = client.calls[0][1]["content"]
    assert user.startswith("脚本 expert 建议：")
    assert "skill0" in user.split("\n", 1)[0]


def test_base_guard_off_lets_model_choice_stand_without_citations():
    client = _FakeClient('{"choice": 2}')
    agent = _agent(client)
    assert agent.choose(_built(3)) == 102
    assert agent.decisions[0].guarded is False
    assert agent.decisions[0].final_code == 102


# -- per-decision match history ----------------------------------------------
def test_history_is_absent_on_the_first_decision_and_lands_before_legal_actions():
    client = _FakeClient('{"choice": 1}')
    agent = _agent(client)

    agent.choose(_built(3))
    first = client.calls[0][1]["content"]
    assert "对局历史" not in first

    agent.choose(_built(3))
    second = client.calls[1][1]["content"]
    assert "对局历史（仅你方可见信息" in second
    assert second.index("（无状态）") < second.index("对局历史") < second.index("合法动作：")
    # The label comes from ``describe_candidate`` (candidate index stripped).
    assert "R0 我方 · 使用技能：skill1" in second
    # The system prefix is still byte-identical.
    assert client.calls[0][0]["content"] == client.calls[1][0]["content"]


def test_script_fallback_does_not_claim_an_我方_history_line():
    client = _FakeClient('{"choice": 0}')
    agent = _agent(client, max_calls_per_game=1)

    agent.choose(_built(3))                       # real model call -> recorded
    assert agent.history.render().count("我方") == 1

    code = agent.choose(_built(3))                # budget exhausted -> script
    assert code == 100
    assert len(client.calls) == 1                 # no second prompt was built
    assert agent.history.render().count("我方") == 1


# -- decision attribution ("who picked this?") --------------------------------
def test_last_decider_is_script_on_early_returns_and_llm_on_a_real_call():
    client = _FakeClient('{"choice": 1}')
    agent = _agent(client)
    agent.choose(_built(1))                                    # forced pick
    assert agent.last_decider == "script"
    agent.choose(_built(3, request=DecisionType.SELECT_CARD))  # not an LLM request
    assert agent.last_decider == "script"
    agent.choose(_built(3))                                    # real model call
    assert agent.last_decider == "llm"
    assert len(client.calls) == 1


def test_run_match_records_decider_per_request_type():
    deck0, deck1 = "superconduct_aggro", "natlan_battleship"
    client = _FakeClient('{"choice": 0}')
    task = TaskSpec(
        stage="wagner",
        display="瓦格纳",
        objectives=("赢得胜利",),
        deck=deck0,
        objective_types=("win",),
    )
    policy0 = SkillAgentPolicy(
        expert_policy(deck0, seed=derive_seed(1, "p0", deck0)),
        client,
        renderer=StateRenderer(_FakeAssets(), opponent_name="NPC"),
        task=task,
        config=AgentConfig(),
    )
    policy1 = expert_policy(deck1, seed=derive_seed(1, "p1", deck1))
    record = run_match(
        deck_spec(deck0),
        deck_spec(deck1),
        policy0,
        policy1,
        seed=1,
        max_steps=800,
        record_decisions=True,
        record_views=True,
    )
    by_type: dict[str, set[str]] = {}
    for decision in record.decisions:
        if decision.player != 0:          # P1 is the scripted expert
            continue
        by_type.setdefault(decision.request_type, set()).add(decision.decider)
    # The sync runner sends these three to the model; forced picks stay script.
    assert by_type.get("action") == {"llm"}
    assert by_type.get("switch_hands") == {"llm"}
    assert "llm" in by_type.get("choose_active", set())
    assert by_type.get("reroll_dice") == {"script"}
    # The attribution survives the dataclass/asdict projection.
    assert asdict_decision(record.decisions[0])["decider"] in ("llm", "script")


# -- mixed thinking: one plan call per round --------------------------------
def test_plan_effort_issues_one_call_per_round_and_injects_plan():
    client = _FakeClient(['{"plan": "先铺场，R2 再爆发"}', '{"choice": 1}', '{"choice": 2}'])
    agent = _agent(client, plan_effort="low")
    agent.choose(_built(3))
    agent.choose(_built(3))
    assert len(client.calls) == 3                      # one plan + two actions
    assert client.kwargs[0]["reasoning_effort"] == "low"
    assert client.kwargs[1]["reasoning_effort"] == "none"
    assert client.kwargs[2]["reasoning_effort"] == "none"
    assert "第0轮既定路线：先铺场，R2 再爆发" in client.calls[1][1]["content"]
    assert "第0轮既定路线：先铺场，R2 再爆发" in client.calls[2][1]["content"]
    assert agent.decisions[0].http_calls == 2
    assert agent.decisions[1].http_calls == 1
    assert agent.plan_calls == 1


def test_plan_effort_replans_when_round_changes():
    client = _FakeClient(
        ['{"plan": "R1 路线"}', '{"choice": 0}', '{"plan": "R2 路线"}', '{"choice": 0}']
    )
    agent = _agent(client, plan_effort="low")
    agent.choose(_built(3))
    agent._plan_round = -1        # the next decision belongs to a new round
    agent.choose(_built(3))
    assert len(client.calls) == 4
    assert "R2 路线" in client.calls[3][1]["content"]
    assert agent.plan_calls == 2


def test_plan_effort_off_keeps_the_cheap_prompt():
    client = _FakeClient('{"choice": 1}')
    agent = _agent(client)
    agent.choose(_built(3))
    assert len(client.calls) == 1
    assert client.kwargs[0]["reasoning_effort"] == "none"
    assert "既定路线" not in client.calls[0][1]["content"]
    assert agent.plan_calls == 0


def test_plan_failure_falls_back_to_no_plan():
    client = _FakeClient([None, '{"choice": 2}'])
    agent = _agent(client, plan_effort="low")
    code = agent.choose(_built(3))
    assert code == 102
    assert agent.plan_calls == 1
    assert "既定路线" not in client.calls[1][1]["content"]


def test_plan_text_is_flattened_and_capped():
    client = _FakeClient(['{"plan": "第一行\\n第二行  ' + "x" * 400 + '"}', '{"choice": 0}'])
    agent = _agent(client, plan_effort="low", plan_max_chars=20)
    agent.choose(_built(3))
    plan_line = client.calls[1][1]["content"].splitlines()[0]
    assert plan_line.startswith("第0轮既定路线：第一行 第二行")
    assert len(plan_line) <= len("第0轮既定路线：") + 20
