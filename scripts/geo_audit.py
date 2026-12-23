#!/usr/bin/env python3
"""geo_audit.py — GEO(생성형 검색 인용) 월 1회 수동 점검 템플릿 생성

data/geo-questions.json(국문 12 + 영문 4 + 엔티티 프로브 3)을 읽어
수동 캡처 기록용 마크다운 템플릿을 만든다. 외부 API·키·네트워크를 쓰지 않는다.

  - 질문 세트는 동결(frozen) — 같은 문구로 매달 반복해야 추세가 이어진다.
  - 관찰한 답변만 분모로 센다. 캡처 실패는 NOT OBSERVED (ABSENT 아님).
  - 4상태: CITED(내 사이트가 출처) / MENTIONED(이름만) / ABSENT(관찰·없음) / NOT OBSERVED(관찰 못 함)
  - 표면 라벨(AI Overview / ChatGPT Search / Perplexity / 검색 상위 결과 프록시 / 모델 지식)을 섞지 않는다.

사용:
  python3 scripts/geo_audit.py --dry-run              # 검증 + 템플릿을 표준출력(파일 안 씀)
  python3 scripts/geo_audit.py                        # 이번 달 템플릿을 downloads/geo-audit-YYYY-MM.md 로 생성
  python3 scripts/geo_audit.py --month 2026-12        # 월 지정
  python3 scripts/geo_audit.py --force                # 이미 있는 파일덮어쓰기(기본은 보존)
  python3 scripts/geo_audit.py --out PATH             # 출력 경로 지정
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
SITE = "https://bodychecknote.com"
EXPECT = {"ko": 12, "en": 4, "probes": 3}
STATES = ["CITED", "MENTIONED", "ABSENT", "NOT_OBSERVED"]

# ────────────────────────────── 검증 ──────────────────────────────
def validate(data: dict) -> list[str]:
    errs: list[str] = []
    if not isinstance(data, dict):
        return ["최상위가 객체가 아님"]
    for key in ("version", "created_at", "site", "brand", "states", "capture_surfaces", "questions", "entity_probes"):
        if key not in data:
            errs.append(f"필수 키 없음: {key}")
    if errs:
        return errs
    for st in STATES:
        if st not in data["states"]:
            errs.append(f"상태 정의 없음: {st}")
    if data.get("site") != SITE:
        errs.append(f"site 값이 {SITE} 가 아님: {data.get('site')!r}")
    qs = data["questions"]
    ids = [q.get("id") for q in qs]
    if len(ids) != len(set(ids)):
        errs.append("질문 id 중복")
    ko = [q for q in qs if q.get("lang") == "ko"]
    en = [q for q in qs if q.get("lang") == "en"]
    if len(ko) != EXPECT["ko"]:
        errs.append(f"국문 질문 {len(ko)}개 (기대 {EXPECT['ko']})")
    if len(en) != EXPECT["en"]:
        errs.append(f"영문 질문 {len(en)}개 (기대 {EXPECT['en']})")
    for q in qs:
        for f in ("id", "lang", "question", "page"):
            if not q.get(f):
                errs.append(f"질문 필드 누락: {q.get('id')}.{f}")
        if q.get("page") and not str(q["page"]).startswith(SITE + "/"):
            errs.append(f"page가 {SITE} 도메인이 아님: {q.get('id')} {q.get('page')}")
        if q.get("lang") not in ("ko", "en"):
            errs.append(f"lang 값 오류: {q.get('id')} {q.get('lang')!r}")
    probes = data["entity_probes"]
    if len(probes) != EXPECT["probes"]:
        errs.append(f"엔티티 프로브 {len(probes)}개 (기대 {EXPECT['probes']})")
    pids = [p.get("id") for p in probes]
    if len(pids) != len(set(pids)):
        errs.append("프로브 id 중복")
    for p in probes:
        if not p.get("question"):
            errs.append(f"프로브 질문 누락: {p.get('id')}")
    # 질문 문구에 옛 도메인 표기가 섞이지 않았는지(브랜드 메타의 금지 도메인 기재는 허용)
    old = (data.get("brand") or {}).get("old_domain_forbidden")
    if old:
        for q in qs:
            if old in str(q.get("question", "")):
                errs.append(f"질문에 옛 도메인 표기: {q.get('id')}")
        for p in probes:
            if old in str(p.get("question", "")):
                errs.append(f"프로브에 옛 도메인 표기: {p.get('id')}")
    return errs


# ────────────────────────────── 월·경로 ──────────────────────────────
def this_month() -> str:
    return datetime.now(KST).strftime("%Y-%m")


def prev_month(month: str) -> str:
    y, m = int(month[:4]), int(month[5:7])
    if m == 1:
        return f"{y - 1:04d}-12"
    return f"{y:04d}-{m - 1:02d}"


def valid_month(month: str) -> bool:
    return bool(re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month))


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def default_out(site: Path, month: str) -> Path:
    """워크스페이스면 <workspace>/downloads/geo-audit-YYYY-MM.md, 아니면 <repo>/downloads/…"""
    for d in (site.parent.parent / "downloads", site.parent / "downloads"):
        if d.is_dir():
            return d / f"geo-audit-{month}.md"
    return site / "downloads" / f"geo-audit-{month}.md"


# ────────────────────────────── 템플릿 ──────────────────────────────
def build_markdown(data: dict, month: str) -> str:
    qs = data["questions"]
    probes = data["entity_probes"]
    ko = [q for q in qs if q.get("lang") == "ko"]
    en = [q for q in qs if q.get("lang") == "en"]
    pm = prev_month(month)

    L: list[str] = []
    L.append(f"# AI 인용 월간 점검 — {month}")
    L.append("")
    L.append(f"> 생성: `python3 scripts/geo_audit.py --month {month}` · 질문 세트: `data/geo-questions.json` (v{data['version']}, {data['created_at']} 동결 · 국문 {len(ko)} + 영문 {len(en)} + 엔티티 프로브 {len(probes)})")
    L.append(f"> 사이트: {SITE} · 브랜드: 다정한 하루 / Gentle Day / BodyCheckNote")
    L.append("> 규칙: **관찰한 답변만 분모로 센다.** 캡처 실패는 `NOT OBSERVED`(ABSENT 아님). 표면 라벨을 섞지 않는다(라이브 답변만 지상 진실). 한 달 변화는 날씨 — 3개월 추세만 신호.")
    L.append("")
    L.append(f"- 점검 월: {month}")
    L.append("- 캡처일(YYYY-MM-DD): ")
    L.append("- 기록자: ")
    L.append("- 사용한 표면(1개 이상, 라벨 그대로): " + " / ".join(data["capture_surfaces"]))
    L.append("")
    L.append("## 0. 엔티티 프로브 (먼저 확인 — 여기서 섞이면 1순위 문제)")
    L.append("")
    L.append("| # | 질문 | 관찰 표면 | 관찰된 답변 요약 | 틀린 사실·혼동 | 조치 |")
    L.append("|---|---|---|---|---|---|")
    for p in probes:
        L.append(f"| {p['id']} | {p['question']} |  |  |  |  |")
    L.append("")
    L.append("확인 항목:")
    for p in probes:
        chk = p.get("what_to_check", "")
        if chk:
            L.append(f"- **{p['id']}**: {chk}")
    L.append("")
    L.append("## 1. 질문별 4상태 기록")
    L.append("")
    L.append("상태: `CITED` 내 사이트가 출처로 인용 / `MENTIONED` 이름만 노출 / `ABSENT` 관찰했고 없음 / `NOT OBSERVED` 관찰 못 함")
    L.append("")
    L.append("| # | 언어 | 질문 | 대상 페이지 | 관찰 표면 | 상태 | 근거 메모 |")
    L.append("|---|---|---|---|---|---|---|")
    for q in qs:
        L.append(
            f"| {q['id']} | {q['lang']} | {q['question']} | {q.get('page', '')} |  | NOT OBSERVED |  |"
        )
    L.append("")
    L.append("## 2. Share of model (관찰 분모로 수동 집계)")
    L.append("")
    L.append("| 항목 | 값 |")
    L.append("|---|---:|")
    L.append(f"| 관찰 문항 수 (CITED + MENTIONED + ABSENT) | / {len(qs)} |")
    L.append("| CITED |  |")
    L.append("| MENTIONED |  |")
    L.append("| ABSENT |  |")
    L.append("| NOT OBSERVED |  |")
    L.append("| CITED 비율 = CITED ÷ 관찰 | % |")
    L.append("| 브랜드 노출 비율 = (CITED + MENTIONED) ÷ 관찰 | % |")
    L.append("")
    L.append("언어별:")
    L.append("")
    L.append("| 언어 | 관찰 | CITED | MENTIONED | ABSENT | CITED 비율 |")
    L.append("|---|---:|---:|---:|---:|---:|")
    L.append(f"| 국문 ko ({len(ko)}) |  |  |  |  |  |")
    L.append(f"| 영문 en ({len(en)}) |  |  |  |  |  |")
    L.append("")
    L.append("## 3. 틀린 사실 점검 (답변에 틀리게 나오면 즉시 수정)")
    for item in data.get("wrong_facts_to_check", []):
        L.append(f"- [ ] {item}")
    L.append("")
    L.append("## 4. 지난달 대비 추세 (기록이 3개월 이상 쌓였을 때만 판단)")
    L.append("")
    L.append(f"- 지난달 기록: `downloads/geo-audit-{pm}.md`")
    L.append("- 3개월 CITED 비율:  /  / ")
    L.append("- 메모: ")
    L.append("")
    L.append("## 5. 이번 달 조치 메모")
    L.append("")
    L.append("- ")
    L.append("")
    L.append("## 6. 근거 링크·캡처 파일")
    L.append("")
    L.append("- ")
    L.append("")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description="GEO 월 1회 수동 인용 점검 템플릿 생성")
    ap.add_argument("--questions", default=str(repo_root() / "data" / "geo-questions.json"))
    ap.add_argument("--month", default=this_month(), help="YYYY-MM (기본: 이번 달 KST)")
    ap.add_argument("--out", default=None, help="기본: downloads/geo-audit-YYYY-MM.md")
    ap.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 표준출력")
    ap.add_argument("--force", action="store_true", help="이미 있는 기록 파일을 덮어쓴다(기본은 보존)")
    args = ap.parse_args()

    if not valid_month(args.month):
        raise SystemExit("--month 는 YYYY-MM 형식이어야 합니다.")

    qp = Path(args.questions)
    if not qp.exists():
        raise SystemExit(f"질문 파일이 없습니다: {qp}")
    try:
        data = json.loads(qp.read_text(encoding="utf-8"))
    except Exception as e:  # JSON 파싱 실패
        raise SystemExit(f"질문 세트 JSON 파싱 실패: {e}")

    errs = validate(data)
    ko = sum(1 for q in data.get("questions", []) if q.get("lang") == "ko")
    en = sum(1 for q in data.get("questions", []) if q.get("lang") == "en")
    pr = len(data.get("entity_probes", []))
    print(f"[geo_audit] questions={len(data.get('questions', []))} (ko={ko}, en={en}) probes={pr} month={args.month}")
    if errs:
        for e in errs:
            print("  [INVALID]", e)
        raise SystemExit(1)
    print("[geo_audit] validate OK")

    md = build_markdown(data, args.month)

    if args.dry_run:
        print("----- BEGIN TEMPLATE -----")
        print(md)
        print("----- END TEMPLATE -----")
        print(f"[geo_audit] --dry-run: 파일 쓰지 않음 (기본 출력 경로: {args.out or default_out(repo_root(), args.month)})")
        return

    out = Path(args.out) if args.out else default_out(repo_root(), args.month)
    if out.exists() and not args.force:
        print(f"[geo_audit] 이미 기록이 있습니다: {out} — 덮어쓰지 않음 (--force 로만 덮어쓰기)")
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(f"[geo_audit] wrote {out} ({len(md.splitlines())} lines)")


if __name__ == "__main__":
    main()
