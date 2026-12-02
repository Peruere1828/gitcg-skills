from __future__ import annotations

from skillloop.proposal import MAX_DESCRIPTION_CHARS, MAX_DESCRIPTION_TOKENS, validate_candidates
from skillloop.schema import Skill, SkillConditions


def _skill(skill_id: str, *, description: str = "先手打武器，再留骰子给爆发。",
           replaces: str = "", stage: str = "timmie") -> Skill:
    return Skill(
        skill_id=skill_id,
        skill_name=skill_id,
        description=description,
        conditions=SkillConditions(stages=(stage,)),
        layer="stage_specific",
        status="candidate",
        replaces=replaces,
    )


def test_duplicate_id_rejected_without_renaming():
    accepted, violations = validate_candidates(
        [_skill("a_timmie"), _skill("a_timmie", description="另一条规则。")],
        stage="timmie",
    )
    assert [skill.skill_id for skill in accepted] == ["a_timmie"]
    assert [item.code for item in violations] == ["duplicate_id"]
    assert not any(item.skill_id.endswith("_2") for item in accepted)


def test_description_over_char_limit_rejected():
    accepted, violations = validate_candidates(
        [_skill("long_timmie", description="长" * (MAX_DESCRIPTION_CHARS + 1))],
        stage="timmie",
    )
    assert accepted == []
    assert violations[0].code == "description_too_long"
    assert str(MAX_DESCRIPTION_CHARS) in violations[0].message


def test_description_over_token_limit_rejected():
    accepted, violations = validate_candidates(
        [_skill("token_timmie", description="长" * (MAX_DESCRIPTION_TOKENS + 100))],
        stage="timmie",
    )
    assert accepted == []
    assert violations[0].code == "description_too_many_tokens"
    assert "estimated tokens" in violations[0].message


def test_bad_replaces_can_be_cleared_or_rejected():
    index = {
        "old_strategy": ("strategy", ()),
        "old_other": ("stage_specific", ("chefmao",)),
        "old_timmie": ("stage_specific", ("timmie",)),
    }
    cleared, warnings = validate_candidates(
        [_skill("new_timmie", replaces="old_strategy")],
        stage="timmie",
        existing_ids=tuple(index),
        replaces_index=index,
        invalid_replaces="clear",
    )
    assert cleared[0].replaces == ""
    assert warnings[0].code == "bad_replaces" and warnings[0].accepted is True

    rejected, errors = validate_candidates(
        [_skill("new_timmie", replaces="old_other")],
        stage="timmie",
        existing_ids=tuple(index),
        replaces_index=index,
        invalid_replaces="reject",
    )
    assert rejected == []
    assert errors[0].code == "bad_replaces" and errors[0].accepted is False

    kept, none = validate_candidates(
        [_skill("new_timmie", replaces="old_timmie")],
        stage="timmie",
        existing_ids=tuple(index),
        replaces_index=index,
    )
    assert kept[0].replaces == "old_timmie" and none == []


def test_existing_id_needs_replaces():
    accepted, violations = validate_candidates(
        [_skill("old_timmie")],
        stage="timmie",
        existing_ids=("old_timmie",),
    )
    assert accepted == []
    assert violations[0].code == "id_taken"


def test_long_playbook_up_to_4k_tokens_accepted():
    text = "长" * 4000
    accepted, violations = validate_candidates(
        [_skill("long_ok", description=text)],
        stage="timmie",
    )
    assert [skill.skill_id for skill in accepted] == ["long_ok"]
    assert violations == []
