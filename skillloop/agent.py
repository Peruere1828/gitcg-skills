"""The LLM decision policy: one model call per strategic decision, with a fallback.

Two design choices worth stating because they shape every experiment:

* **Fallback, not replacement** — mechanical decisions (forced picks, card selection,
  dice rerolls) go to the deck's scripted expert. Only strategic request types are
  sent to the model. This keeps the agent legal and cheap, and it makes the
  *marginal* contribution of the skill library measurable instead of being confounded
  by a weak executor.
* **Stable prefix** — the system message (role + task + injected skills) is built
  once per game, so consecutive decisions share a byte-identical prefix and can hit
  the provider's prompt cache.

INNOVATION: per-decision logging with prompt hash + skill citation, so a library
version can be audited after the fact (``skillloop.gate``).
"""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from common.llm import extract_json_object
from reps.action_adapter import BuiltDecisionContext
from reps.schema import OptionKind
from skillloop.cards import card_kind, skill_kind
from skillloop.history import MatchHistory
from skillloop.library import SkillLibrary
from skillloop.reroll import preferred_reroll_code
from common.llm import set_trace_context

from skillloop.render import (
    ProgressSignals,
    StateRenderer,
    TaskSpec,
    progress_block,
    select_candidates,
)
from skillloop.schema import Skill


@dataclass(frozen=True)
class AgentConfig:
    model: str | None = None            # None -> whatever the client/config says
    # In-game decisions run with ``reasoning_effort="none"``, so the reply is a bare
    # ``{"choice": i, "used": [...]}`` JSON object (~10-20 tokens); 64 leaves margin.
    # Raising this without re-measuring is how hidden reasoning once inflated
    # completion tokens and cost per game ~10x.
    reasoning_effort: str | None = "none"
    max_tokens: int = 64
    temperature: float = 0.0            # determinism is what makes paired seeds valid
    max_calls_per_game: int = 80
    request_types: tuple[str, ...] = ("action", "switch_hands", "choose_active")
    candidate_cap: int = 16
    top_k: int = 5                      # skill retrieval depth (the course's "Top-k" factor)
    # Frozen stage loadout (see ``skillloop.loadout``). When non-empty, these exact
    # skills replace BM25 retrieval for the whole game; order is prompt order.
    pinned_skills: tuple[str, ...] = ()
    # Optional in-game notebook (A/B arm). Off by default so the prompt, system hash
    # and response contract stay byte-identical to earlier runs. When on, the model
    # may add a ``note`` to its JSON; the latest note is echoed in the *user* message
    # of the next decision (never in the cached system prefix).
    scratchpad: bool = False
    scratchpad_max_chars: int = 600
    note_max_chars: int = 240
    # Debug/UI excerpt of the provider's hidden reasoning (never parsed).
    reasoning_max_chars: int = 2000
    # Round-level planning (requires ``scratchpad``). The first decision of each
    # round must refresh the notebook with goal/route/risk/dice, and the user
    # message carries a one-line per-round reminder. Off by default.
    round_plan: bool = False
    # Mixed thinking ("think once per round, act cheaply"): at the first decision
    # of every round, spend one extra provider call at ``plan_effort`` to write the
    # round's route; that text is prepended to the user message of every decision
    # in the round, while the action calls keep ``reasoning_effort`` (none by
    # default). ``plan_max_tokens`` must be large enough for hidden reasoning plus
    # the JSON answer, or a low-effort call returns empty content.
    plan_effort: str | None = None
    plan_max_tokens: int = 4096
    plan_max_chars: int = 240
    # Base guard: only let the model's choice stand when it cites at least one
    # injected skill; otherwise fall back to the deck expert. Off by default.
    base_guard: bool = False
    # Strict base guard: only a stage-specific skill (or a skill id carrying the
    # current stage name, e.g. ``skill_liusu``) counts as evidence. Generic
    # ``strat_*`` advice no longer overrides the scripted expert.
    base_guard_strict: bool = False
    # Hard kind gate: when non-empty, the model may only override on these
    # high-level option kinds (``OptionKind`` values). Everything else keeps the
    # deck expert's action. Empty means no restriction.
    override_kinds: tuple[str, ...] = ()
    # Stage allowlist: when non-empty, the model is not called at all on other
    # stages and the deck expert plays the whole game (exact scripted parity).
    override_stages: tuple[str, ...] = ()
    # Show the deck expert's scripted recommendation in the user message. The
    # expert is also the fallback, so this anchors the model to a strong prior
    # without restricting its choice.
    expert_hint: bool = False
    # Diagnostic A/B: override the skill-block header.  The default header says
    # the skills are lower priority than the objective; the strong variant says
    # they must be followed unless they conflict.  None keeps the default.
    skills_header: str | None = None


@dataclass
class Decision:
    step: int
    request: str
    n_candidates: int
    choice: int | None
    used: tuple[str, ...] = ()
    error: str | None = None
    latency: float = 0.0
    system_hash: str = ""
    http_calls: int = 0
    note: str = ""
    scratchpad_chars: int = 0
    guarded: bool = False
    final_code: int | None = None
    # Provider hidden reasoning excerpt + finish reason (debug/UI only).
    reasoning: str = ""
    finish_reason: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "request": self.request,
            "n_candidates": self.n_candidates,
            "choice": self.choice,
            "used": list(self.used),
            "error": self.error,
            "latency": round(self.latency, 3),
            "system_hash": self.system_hash,
            "http_calls": self.http_calls,
            "note": self.note,
            "scratchpad_chars": self.scratchpad_chars,
            "guarded": self.guarded,
            "final_code": self.final_code,
            "reasoning": self.reasoning,
            "finish_reason": self.finish_reason,
        }


def parse_choice(raw: str | None, n_candidates: int) -> tuple[int | None, tuple[str, ...], str | None]:
    """Parse ``{"choice": i, "used": [...]}``; returns ``(index, used, error)``."""
    if raw is None:
        return None, (), "empty_response"
    parsed = extract_json_object(raw)
    if parsed is None:
        return None, (), "unparseable"
    try:
        index = int(parsed.get("choice"))
    except (TypeError, ValueError):
        return None, (), "choice_not_int"
    if not 0 <= index < n_candidates:
        return None, (), "choice_out_of_range"
    used = parsed.get("used") or []
    if isinstance(used, str):
        used = [used]
    used_ids = tuple(str(item) for item in used if isinstance(item, (str, int)))[:2]
    return index, used_ids, None


def parse_note(raw: str | None) -> str:
    """Extract the optional scratchpad ``note``; never raises and never gates choice.

    The note is flattened to one line so a multi-line reply cannot restructure the
    next prompt. Missing/non-string notes simply return ``""`` (keep the old note).
    """
    parsed = extract_json_object(raw)
    if parsed is None:
        return ""
    note = parsed.get("note")
    if not isinstance(note, str):
        return ""
    return " ".join(note.split())


def scratchpad_instruction(note_max_chars: int, round_plan: bool = False) -> str:
    """Stable system suffix that widens the output contract when scratchpad is on.

    Kept as a module function so the parked runner (``skillloop.parked``) builds the
    byte-identical prefix when it mirrors ``SkillAgentPolicy``. With ``round_plan``
    the notebook is scoped to the current round instead of the whole game.
    """
    if round_plan:
        return (
            "记录板：每轮第一次决策必须写 note，格式为"
            '"目标/本轮路线/下一轮风险/留骰"'
            f"（≤{note_max_chars}字）；同一轮后续决策可简写；下次决策会回看。"
        )
    return (
        '记录板：可在 JSON 的 "note" 字段写 1–3 句本局整体思路/当前轮计划/下一手意图'
        f"（≤{note_max_chars}字）；下次决策会原样回看；可省略。"
    )


_CANDIDATE_PREFIX = re.compile(r"^\[\d+\]\s*")
#: Markers that separate the plain action label from dynamic advice/forecast text.
_LABEL_STOPS = ("（", "；预计", " 需求")


def _own_action_label(
    renderer: Any,
    context: Any,
    candidates: Sequence[tuple[int, Any]],
    code: int,
) -> str:
    """Short label of the action actually committed, for the match history.

    ``describe_candidate`` is the single source of naming (skill / card / target),
    so a history line always matches the candidate list the model just saw. The
    trailing cost/preview blocks are dropped: the history is a record of fact.
    """
    for index, (candidate, spec) in enumerate(candidates):
        if int(candidate) != int(code):
            continue
        try:
            text = renderer.describe_candidate(context, spec, index)
        except Exception:
            return ""
        text = _CANDIDATE_PREFIX.sub("", str(text or "")).strip()
        for marker in _LABEL_STOPS:
            cut = text.find(marker)
            if cut > 0:
                text = text[:cut]
        text = text.strip()
        if text.endswith("换掉"):
            # "起手换牌：换掉" means the mask was 0 (keep everything).
            text = text[: -len("换掉")] + "全部保留"
        return text
    return ""


class SkillAgentPolicy:
    """LLM policy over the legal candidates, with the deck expert as fallback."""

    def __init__(
        self,
        base: Any,
        client: Any,
        *,
        renderer: StateRenderer,
        task: TaskSpec,
        library: SkillLibrary | None = None,
        config: AgentConfig | None = None,
        on_decision: Callable[[Decision], None] | None = None,
    ) -> None:
        self.base = base
        self.client = client
        self.renderer = renderer
        self.task = task
        self.library = library
        self.config = config or AgentConfig()
        self.on_decision = on_decision
        self.decisions: list[Decision] = []
        self.calls = 0
        self.name = f"llm+{getattr(base, 'name', 'base')}"
        # ``envs.match.PolicyPlayer`` reads this on every decision to label the
        # recorded row as an LLM or script choice. Default to script and flip it
        # only right before a real model call.
        self.last_decider = "script"
        self._system: dict[str, str] | None = None
        self._system_hash = ""
        self._skills: list[Skill] = []
        self._signals = ProgressSignals()
        # Per-game working memory (``scratchpad`` arm only). Never persisted to the
        # skill library and never shared across ``SkillAgentPolicy`` instances.
        self._scratchpad: str = ""
        # Last round for which the round-plan reminder was emitted. ``-1`` means
        # no decision yet, so the first decision always gets the reminder.
        self._last_plan_round: int | None = -1
        # Mixed-thinking state: the plan for the current round, and the number of
        # extra plan calls issued this game (recorded in the row).
        self._plan_text: str = ""
        self._plan_round: int | None = None
        self.plan_calls: int = 0
        # Public, own-seat-only log of what both sides did between decisions.
        # It is per-game working memory like the scratchpad: never persisted.
        self.history = MatchHistory()

    # -- prompt ---------------------------------------------------------------
    def _scratchpad_instruction(self) -> str:
        """Stable suffix appended after ``render.OUTPUT_CONTRACT`` (contract untouched)."""
        return scratchpad_instruction(
            self.config.note_max_chars,
            round_plan=self.config.round_plan,
        )

    def _system_message(self, context: Any) -> dict[str, str]:
        """Build the stable prefix once per game (or when the library changes)."""
        if self._system is None:
            if self.library is not None:
                if self.config.pinned_skills:
                    # Frozen loadout: exactly these ids, in order; unknown ids
                    # skipped. Only learned advice may be pinned; the game rules
                    # are not a library layer any more, and a legacy ``rule_*`` pin
                    # from an old loadout is dropped the same way.
                    self._skills = [
                        skill
                        for skill_id in self.config.pinned_skills
                        if (skill := self.library.get(skill_id)) is not None
                        and skill.layer != "rule"
                    ]
                elif self.config.top_k > 0:
                    self._skills = self.library.retrieve(
                        self.task.describe(), self._context_dict(context), k=self.config.top_k
                    )
            system = self.renderer.system_message(
                task=self.task, skills=self._skills,
                skills_header=self.config.skills_header,
            )
            if self.config.scratchpad:
                system = {
                    **system,
                    "content": system["content"] + "\n" + self._scratchpad_instruction(),
                }
            self._system = system
            self._system_hash = hashlib.sha1(self._system["content"].encode("utf-8")).hexdigest()[:12]
        return self._system

    def _context_dict(self, context: Any) -> dict[str, Any]:
        stage = self.task.stage
        # retrieval matches machine types (``win_within_rounds``), not the prompt text
        objectives = tuple(self.task.objective_types) or tuple(self.task.objectives)
        round_number = None
        if context.player_view is not None:
            round_number = int(context.player_view.round_number)
        return {"stage": stage, "objective_types": objectives, "round": round_number}

    # -- progress -------------------------------------------------------------
    def _observe(self, context: Any, code: int) -> None:
        """Count only what we can know from our own final action.

        Called for *every* final choice (model or expert fallback), so forced card
        plays and off-policy requests still count toward objective progress.
        """
        spec = next(
            (
                spec
                for candidate, spec in zip(
                    context.legal_low_level_codes, context.legal_low_level_specs
                )
                if int(candidate) == int(code)
            ),
            None,
        )
        if spec is not None:
            if spec.kind == OptionKind.ACTION_PLAY_CARD:
                kind = card_kind(int(spec.subject_definition_id or 0))
                if kind == "weapon":
                    self._signals.played_weapon += 1
                elif kind == "artifact":
                    self._signals.played_artifact += 1
                elif kind == "event":
                    self._signals.played_event += 1
                elif kind == "support":
                    self._signals.played_support += 1
                else:
                    self._signals.played_other += 1
            elif spec.kind == OptionKind.ACTION_USE_SKILL:
                if skill_kind(int(spec.subject_definition_id or 0)) == "burst":
                    self._signals.bursts += 1
        state = context.player_view
        if state is not None and 0 <= int(context.acting_player) < len(state.players):
            self._signals.defeated = sum(
                1 for character in state.players[int(context.acting_player)].characters
                if character.defeated
            )

    def _finish(self, context: Any, code: int) -> int:
        self._observe(context, int(code))
        return int(code)

    def _has_strategy_evidence(self, used: Sequence[str]) -> bool:
        """True when at least one cited skill can justify overriding the expert.

        Normal mode: any injected skill. Strict mode: only ``stage_specific`` or
        an id carrying this stage's name (the dyn libraries name stage skills
        ``skill_<stage>``); generic ``strat_*`` advice is not enough.
        """
        by_id = {skill.skill_id: skill for skill in self._skills}
        stage = str(getattr(self.task, "stage", "") or "")
        for skill_id in used:
            skill = by_id.get(skill_id)
            if skill is None:
                continue
            if not self.config.base_guard_strict:
                return True
            if skill.layer == "stage_specific" or (
                stage and skill.skill_id.endswith(f"_{stage}")
            ):
                return True
        return False

    def _think_round_plan(self, system: dict[str, str], user: dict[str, str], round_number: int) -> str:
        """One extra call at ``plan_effort``: write this round's route.

        The reply is free text or ``{"plan": "..."}``; it is flattened to one line
        so a multi-line answer cannot restructure the next prompt. Any failure
        returns ``""`` and the decision proceeds without a plan.
        """
        instruction = (
            f"先思考第{round_number}轮的整体路线（≤{self.config.plan_max_chars}字）："
            "本轮目标、推进路线、下一轮风险、留骰。只输出 JSON：{\"plan\": \"...\"}\n\n"
        )
        plan_user = {**user, "content": instruction + user["content"]}
        self.plan_calls += 1
        try:
            raw = self.client.chat(
                [system, plan_user],
                max_tokens=self.config.plan_max_tokens,
                temperature=self.config.temperature,
                response_format_json=True,
                model=self.config.model,
                reasoning_effort=self.config.plan_effort,
            )
        except Exception:
            return ""
        if not raw:
            return ""
        parsed = extract_json_object(raw)
        text = ""
        if isinstance(parsed, dict) and isinstance(parsed.get("plan"), str):
            text = parsed["plan"]
        if not text:
            text = str(raw)
        text = " ".join(text.split())
        return text[: self.config.plan_max_chars]

    # -- policy ---------------------------------------------------------------
    def choose(self, built: BuiltDecisionContext) -> int:
        # Every early return below keeps the base/script choice; only the branch
        # that really builds the prompt and calls the model flips this to "llm".
        self.last_decider = "script"
        context = built.context
        # Consume the public events/state delta *before* any early return so the
        # history stays complete even across script-only decisions (a mulligan or
        # a forced pick still happened, it is just not attributed to the model).
        try:
            self.history.consume(context)
        except Exception:
            # The log is auxiliary: a surprising snapshot must never cost a game.
            pass
        base_code = int(self.base.choose(built))
        if context.request_type.value == "reroll_dice":
            # Fixed rule, not a model decision: keep omni + our team's elements.
            code = preferred_reroll_code(built)
            return self._finish(context, base_code if code is None else code)
        if context.request_type.value not in self.config.request_types:
            return self._finish(context, base_code)
        if self.config.override_stages and str(self.task.stage) not in self.config.override_stages:
            return self._finish(context, base_code)
        if self.calls >= self.config.max_calls_per_game:
            return self._finish(context, base_code)
        candidates = select_candidates(context, max_candidates=self.config.candidate_cap)
        if len(candidates) < 2:
            return self._finish(context, base_code)  # forced decision: no information for the LLM to add

        system = self._system_message(context)
        progress = progress_block(self.task, context, self._signals)
        user = self.renderer.user_message(
            context, candidates, progress=progress, history=self.history.render()
        )
        if self.config.expert_hint:
            for index, (code, spec) in enumerate(candidates):
                if int(code) == base_code:
                    hint = self.renderer.describe_candidate(context, spec, index)
                    user = {**user, "content": f"脚本 expert 建议：{hint}\n\n" + user["content"]}
                    break
        if self.config.scratchpad:
            # Dynamic tail (user message), so the cached system prefix is untouched.
            previous = self._scratchpad or "（空；请先写本局路线与当前轮计划）"
            board = f"本局记录板（上一决策）：\n{previous}\n\n"
            if self.config.round_plan:
                round_number = None
                if context.player_view is not None:
                    round_number = int(context.player_view.round_number)
                if round_number != self._last_plan_round:
                    board = (
                        "新一轮：请更新记录板（目标/本轮路线/风险/留骰）。\n" + board
                    )
                    self._last_plan_round = round_number
            user = {**user, "content": board + user["content"]}
        plan_called = False
        if self.config.plan_effort:
            round_number = 0
            view = getattr(context, "player_view", None)
            if view is not None:
                round_number = int(getattr(view, "round_number", 0) or 0)
            if round_number != self._plan_round:
                plan_called = True
                self._plan_text = ""          # a stale route is worse than none
                plan = self._think_round_plan(system, user, round_number)
                self._plan_round = round_number
                if plan:
                    self._plan_text = plan
            if self._plan_text:
                user = {
                    **user,
                    "content": f"第{round_number}轮既定路线：{self._plan_text}\n\n" + user["content"],
                }
        started = time.perf_counter()
        set_trace_context(
            stage=str(self.task.stage),
            step=int(context.step_index),
            method=context.request_type.value,
        )
        # From here on a model call is actually issued (a raising client still
        # counts as an LLM attempt, matching the recorded ``http_calls``).
        self.last_decider = "llm"
        raw = self.client.chat(
            [system, user],
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
            response_format_json=True,
            model=self.config.model,
            reasoning_effort=self.config.reasoning_effort,
        )
        latency = time.perf_counter() - started
        self.calls += 1
        reasoning = str(getattr(self.client, "last_reasoning", "") or "")
        finish_reason = getattr(self.client, "last_finish_reason", None)

        index, used, error = parse_choice(raw, len(candidates))
        retrieved = [skill.skill_id for skill in self._skills]
        used = tuple(skill_id for skill_id in used if skill_id in retrieved)
        guarded = False
        if index is None:
            final_code = base_code
        elif (
            self.config.override_kinds
            and candidates[index][1].kind.value not in self.config.override_kinds
        ):
            # Hard kind gate: keep the expert for card play/switch/tuning unless
            # the caller explicitly allows the model to override that kind.
            final_code = base_code
            guarded = True
        elif self.config.base_guard and not self._has_strategy_evidence(used):
            # No injected skill cited: the model's pick is unsupported, so keep the
            # deck expert's scripted (era/expert) action instead.
            final_code = base_code
            guarded = True
        else:
            final_code = int(candidates[index][0])
        note = ""
        if self.config.scratchpad:
            note = parse_note(raw)
            if note:
                # Overwrite with the model's latest plan; a missing note keeps the
                # previous one. Note parsing never changes ``index``/``used``.
                note = note[: self.config.note_max_chars]
                self._scratchpad = note[: self.config.scratchpad_max_chars]
        decision = Decision(
            step=int(context.step_index),
            request=context.request_type.value,
            n_candidates=len(candidates),
            choice=index,
            used=used,
            error=error,
            latency=latency,
            system_hash=self._system_hash,
            http_calls=2 if plan_called else 1,
            note=note,
            scratchpad_chars=len(self._scratchpad),
            guarded=guarded,
            final_code=final_code,
            reasoning=reasoning[: self.config.reasoning_max_chars],
            finish_reason=finish_reason,
        )
        self.decisions.append(decision)
        if self.on_decision is not None:
            self.on_decision(decision)
        # Only a real prompt-injected choice is attributed to "我方" here; the
        # expert/script fallbacks above return before this point, so a scripted
        # action is never presented to the model as its own past decision.
        self.history.record_own(
            context, _own_action_label(self.renderer, context, candidates, final_code)
        )
        return self._finish(context, final_code)
