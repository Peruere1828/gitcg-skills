#!/usr/bin/env python3
"""Prompt-sufficiency probe: a 25-question rules exam built from GAME_RULES_V2.

Arms:
  --rules with      the exact in-game GAME_RULES_V2 text is the system prefix
  --rules without   no rules text (tests prior knowledge / guessing)

The correct option position is shuffled deterministically, so "always B" is not
a strategy.  The exam is one JSON call; we report accuracy, the answer key and
the raw reply so the result is auditable.

Usage::

    source scripts/qoder_env.sh
    python -m scripts.probe_rules --rules with --reasoning none
    python -m scripts.probe_rules --rules without --reasoning none
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys

from common.llm import build_llm_client, extract_json_object
from skillloop.prompt_v2 import GAME_RULES_V2

# (question, correct option text, [distractors])
QUESTIONS = [
    ("每回合投掷阶段，双方各投掷多少个元素骰？", "8 个", ["5 个", "10 个", "16 个"]),
    ("元素骰的数量上限是多少？", "16 个", ["8 个", "10 个", "20 个"]),
    ("手牌上限是多少张？", "10 张", ["5 张", "8 张", "12 张"]),
    ("每个结束阶段，每位牌手从牌堆抓几张牌？", "2 张", ["1 张", "3 张", "5 张"]),
    ("切换出战角色需要支付多少元素骰？", "1 个任意元素骰", ["0 个", "2 个任意元素骰", "3 个同色元素骰"]),
    ("超载反应的基础效果是？", "本伤害 +2，并强制目标切换出战角色",
     ["本伤害 +1，并对其他敌方造成穿透", "本伤害 +1，并冻结目标", "本伤害 +2，并治疗我方"]),
    ("超导反应的效果是？", "本伤害 +1，并对目标以外的所有敌方角色造成 1 点穿透伤害",
     ["本伤害 +2", "冻结目标", "提供 1 点护盾"]),
    ("冻结状态的效果是？", "角色无法使用技能；受到火元素或物理伤害时伤害 +2 并移除",
     ["角色无法切换", "每回合结束掉 1 血", "角色无法被治疗"]),
    ("结晶反应提供多少护盾，最多叠加到多少？", "1 点护盾，最多 2 点",
     ["2 点护盾，最多 2 点", "1 点护盾，最多 3 点", "2 点护盾，最多 3 点"]),
    ("「草原核」在哪种伤害下使伤害 +2？", "火元素或雷元素", ["冰元素或水元素", "风元素或岩元素", "草元素或雷元素"]),
    ("「激化领域」在哪种伤害下使伤害 +1？", "雷元素或草元素", ["火元素或水元素", "冰元素或岩元素", "风元素或草元素"]),
    ("融化/蒸发反应使本次伤害增加多少？", "+2", ["+1", "+3", "不变"]),
    ("风元素和岩元素伤害能否造成元素附着？", "都不能", ["都能", "只有风元素能", "只有岩元素能"]),
    ("支援区最多放置几张支援牌？", "4 张", ["2 张", "3 张", "5 张"]),
    ("召唤物区最多放置几个召唤物？", "4 个", ["2 个", "3 个", "5 个"]),
    ("先宣布回合结束的牌手，下回合行动阶段？", "先手行动", ["后手行动", "随机行动", "不行动"]),
    ("使用元素爆发的条件是？", "充能已满，并花费所有充能",
     ["任意时候都可以", "只能第 3 回合使用", "需要额外弃 2 张手牌"]),
    ("「重击」的触发条件是？", "行动开始前元素骰总数为偶数时的普通攻击",
     ["元素骰总数为奇数时的普通攻击", "切换角色后的普通攻击", "充能满时的普通攻击"]),
    ("「下落攻击」的触发条件是？", "角色被切换为出战后，本回合下一个战斗行动为普通攻击",
     ["从后台被击倒时", "第 5 回合的普通攻击", "使用元素战技后的普通攻击"]),
    ("第 15 轮结束仍未分出胜负时？", "双方都输掉对局", ["生命值高者胜", "进入加时", "随机判胜"]),
    ("角色被击倒后，其装备、状态与充能？", "装备和状态弃置，充能清空",
     ["全部保留", "全部转移给后台角色", "只清空装备"]),
    ("「免于被击倒」是否视为被击倒过？", "否", ["是", "只算一次", "只在 PvE 算"]),
    ("穿透伤害是否会被护盾抵消？", "不会", ["会", "只抵消一半", "只看元素类型"]),
    ("打出手牌和元素调和属于？", "快速行动", ["战斗行动", "结束行动", "投掷行动"]),
    ("使用技能、切换角色、宣布结束属于？", "战斗行动", ["快速行动", "免费行动", "结束行动"]),
]


def build_exam(seed: int = 42):
    rng = random.Random(seed)
    exam = []
    for question, correct, distractors in QUESTIONS:
        options = [correct, *distractors]
        rng.shuffle(options)
        exam.append({
            "question": question,
            "options": options,
            "answer": "ABCD"[options.index(correct)],
        })
    return exam


def parse_answers(raw: str, n: int) -> list[str] | None:
    parsed = extract_json_object(raw or "")
    if isinstance(parsed, dict):
        values = parsed.get("answers") or parsed.get("answer")
        if isinstance(values, list) and len(values) == n:
            return [str(v).strip().upper()[:1] for v in values]
        if isinstance(values, str) and len(values.replace(",", "").replace(" ", "")) == n:
            return list(values.replace(",", "").replace(" ", "").upper())
    text = (raw or "").upper()
    letters = re.findall(r"(?<![A-Z])[ABCD](?![A-Z])", text)
    if len(letters) == n:
        return letters
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rules", choices=("with", "without"), default="with")
    ap.add_argument("--reasoning", choices=("none", "low", "high"), default="none")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--model", default=None)
    args = ap.parse_args(argv)

    exam = build_exam()
    n = len(exam)
    lines = [f"共 {n} 题。每题只选一个选项，按题号顺序输出 JSON："
             f"{{\"answers\": [\"A\", ...]}}（{n} 个字母）。", ""]
    for i, item in enumerate(exam, 1):
        lines.append(f"{i}. {item['question']}")
        for j, option in enumerate(item["options"]):
            lines.append(f"   {'ABCD'[j]}. {option}")
    user = "\n".join(lines)
    system = (
        (GAME_RULES_V2 + "\n\n" if args.rules == "with" else "")
        + "你是《七圣召唤》的规则助手。只输出 JSON，不要解释。"
    )

    client = build_llm_client()
    if client is None:
        print("[rules] no LLM client", file=sys.stderr)
        return 1
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": user}]
    results = []
    for _ in range(args.repeats):
        started = json.dumps(client.usage.as_dict())
        raw = client.chat(messages, max_tokens=4096, temperature=0.0,
                          response_format_json=True, model=args.model,
                          reasoning_effort=args.reasoning)
        answers = parse_answers(raw, n)
        if answers is None:
            results.append({"parsed": False, "raw": (raw or "")[:400]})
            continue
        correct = sum(1 for got, item in zip(answers, exam) if got == item["answer"])
        results.append({
            "parsed": True,
            "correct": correct,
            "n": n,
            "accuracy": round(correct / n, 4),
            "answers": answers,
            "expected": [item["answer"] for item in exam],
            "raw": (raw or "")[:1200],
        })
    payload = {
        "rules": args.rules,
        "reasoning": args.reasoning,
        "model": args.model,
        "n": n,
        "results": results,
        "usage": client.usage.as_dict(),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if all(r.get("parsed") for r in results) else 2


if __name__ == "__main__":
    raise SystemExit(main())
