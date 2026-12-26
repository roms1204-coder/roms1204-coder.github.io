#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G5-lite — 자가 점검 판정 동치성: 라이브 sijd computeResult(원문 규칙) == sijd.json type_rule.

선택지 3개 × 5문항 = 3^5 = 243개 전 조합을 전수 비교한다.
  사용: python3 tests/test_quiz_parity.py
"""
from __future__ import annotations

import itertools
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
TOOL = HERE / "data/tools/sijd.json"

# 라이브 sijd(live_sijd_2026-12-26.html) ANSWER_SCORES·computeResult 원문 규칙
LIVE_SCORES = {
    "q1": {"a": 2, "b": 1, "c": 0},
    "q2": {"a": 2, "b": 1, "c": 0},
    "q3": {"a": 2, "b": 1, "c": 0},
    "q4": {"a": 0, "b": 2, "c": 2},
    "q5": {"a": 0, "b": 1, "c": 2},
}
KEYS = ["q1", "q2", "q3", "q4", "q5"]
FIELDS = ["loc", "when", "dur", "other", "sign"]


def live_type(answers: dict) -> tuple[str, dict]:
    s = {"loc": 0, "when": 0, "dur": 0, "other": 0, "sign": 0}
    for k, f in zip(KEYS, FIELDS):
        pick = answers.get(k)
        add = LIVE_SCORES[k]
        s[f] = add[pick] if pick in add else 0
    s["total"] = s["loc"] + s["when"] + s["dur"] + s["other"] + s["sign"]
    if s["other"] == 2 or s["sign"] == 2 or answers.get("q1") == "c":
        t = "A"
    elif s["sign"] == 1 or s["when"] == 0 or s["dur"] == 0 or (s["loc"] + s["when"] + s["dur"]) < 4:
        t = "B"
    else:
        t = "C"
    return t, s


class _NS:
    def __init__(self, d):
        for k, v in d.items():
            setattr(self, k, v)


def to_py(expr: str) -> str:
    e = expr.replace("===", "==").replace("!==", "!=")
    e = e.replace("&&", " and ").replace("||", " or ")
    e = re.sub(r"\btrue\b", "True", e)
    e = re.sub(r"\bfalse\b", "False", e)
    return e


def rule_type(tool: dict, answers: dict, scores: dict) -> str:
    s = _NS(dict(scores))
    a = _NS(dict(answers))
    for r in tool["quiz"]["type_rule"]:
        if eval(to_py(r["when"]), {"__builtins__": {}}, {"s": s, "a": a}):
            return r["type"]
    return ""


def main() -> None:
    tool = json.loads(TOOL.read_text(encoding="utf-8"))
    assert tool["quiz"]["answer_scores"] == LIVE_SCORES, "answer_scores가 라이브와 다릅니다"
    combos = list(itertools.product(["a", "b", "c"], repeat=5))
    mismatches = []
    counts = {"A": 0, "B": 0, "C": 0}
    for combo in combos:
        answers = dict(zip(KEYS, combo))
        lt, ls = live_type(answers)
        rt = rule_type(tool, answers, ls)
        counts[lt] += 1
        if lt != rt:
            mismatches.append((answers, lt, rt))
    print(f"전 조합 {len(combos)}개 · 라이브 분포 {counts} · 불일치 {len(mismatches)}")
    if mismatches:
        for m in mismatches[:5]:
            print("  MISMATCH", m)
        print("RESULT: FAIL")
        raise SystemExit(1)
    print("RESULT: PASS — type_rule 이 라이브 computeResult와 243/243 동치")


if __name__ == "__main__":
    main()
