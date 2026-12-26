#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""무료 웹 도구 '유료 누수(leak)' 자동 검출기 — bodychecknote.com 공개 웹 도구 전용.

원칙: 무료 웹 = Why + 대표 1동작 '자세·안전 범위'만 / 유료 PDF = How(운동명·세트·주차·기록·근거 상세).
아래 금지 패턴을 HTML(인라인 JS 포함) 전체에서 찾는다.

사용:
  python3 work/check_free_web_leaks.py work/bodychecknote-pages/sijd/index.html
  python3 work/check_free_web_leaks.py work/bodychecknote-pages          # 도구 25종(geo-meta tools) 스캔
  python3 work/check_free_web_leaks.py work/bodychecknote-pages --all-pages
  python3 work/check_free_web_leaks.py <target> --json out.json --samples 3
종료 코드: 위반 0(PASS)=0, 위반 있음(FAIL)=1, 사용법 오류=2
"""
from __future__ import annotations

import argparse
import bisect
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (id, 이름, 심각도, 정규식) — 순서가 보고서 정렬 기준
RULES = [
    ("dose_sets", "세트·횟수 처방", "High",
     r"회\s*[×xX]\s*\d+\s*세트"),
    ("dose_reduce", "감량 처방 수치(20~30% 줄이기)", "High",
     r"20\s*~\s*30\s*%\s*(?:줄이|감량|이내)"),
    ("week_split", "주차별 루틴 구조(1~2주→2~6주/6~10주/10~12주)", "High",
     r"1\s*~\s*2\s*주.{0,80}?2\s*~\s*6\s*주|6\s*~\s*10\s*주|10\s*~\s*12\s*주"),
    ("extra_exercise", "후속 운동 추가 제안(익숙해지면 ~ 더합니다)", "High",
     r"익숙해지면.{0,80}?더합니다|익숙해지면.{0,60}?(?:추가|더하|이어서)"),
    ("paper_id", "논문 식별자(PMID·DOI·pubmed 링크)", "High",
     r"PMID|\bDOI\b|pubmed\.ncbi\.nlm\.nih\.gov|논문\s*번호"),
    ("effect_size", "효과크기 수치(SMD·95% CI)", "High",
     r"SMD\s*[−\-–]|95\s*%\s*(?:CI|신뢰구간)"),
    ("exercise_name", "후속 운동명 노출(글루트 브리지·클램셸·스텝 다운 등)", "High",
     r"글루트\s*브리지|클램셸|스텝\s*다운|데드\s*버그|버드\s*독|미니\s*스쿼트|"
     r"스플릿\s*스쿼트|파머\s*캐리|밴드\s*옆걸음|옆으로\s*누워\s*(?:밴드\s*)?다리\s*들기|스텝\s*업|"
     r"엉덩이\s*짜기|무릎[을]?\s*가슴(?:으로|쪽으로)\s*당기"),
    ("towel_position", "수건 위치 옛 표현(허벅지 아래~무릎 뒤 사이)", "Med",
     r"허벅지\s*아래(?:에서|~|-)\s*무릎\s*뒤(?:쪽)?\s*사이"),
]
COMPILED = [(rid, name, sev, re.compile(rx)) for rid, name, sev, rx in RULES]
SEV_ORDER = {"High": 0, "Med": 1}


def text_index(raw: str):
    """HTML을 줄 단위로 태그 제거한 텍스트와 (offset→원본 줄 번호) 매핑을 만든다.

    <script> 안의 문자열(JS 결과 카드)도 태그가 아니므로 그대로 남는다.
    여러 줄에 걸친 패턴(예: 1~2주 ... 2~6주)을 잡기 위해 줄 텍스트를 공백으로 이어 붙인다.
    """
    spans = []   # (start, end, line_no) in joined text
    parts = []
    pos = 0
    for i, line in enumerate(raw.splitlines(), 1):
        t = re.sub(r"<[^>]+>", " ", line)
        t = html.unescape(t)
        t = re.sub(r"\s+", " ", t).strip()
        if not t:
            continue
        if parts:
            pos += 1  # space separator
        spans.append((pos, pos + len(t), i))
        parts.append(t)
        pos += len(t)
    return " ".join(parts), spans


def line_of(spans, starts, idx: int) -> int:
    k = bisect.bisect_right(starts, idx) - 1
    if k < 0:
        return spans[0][2]
    return spans[k][2]


def scan_html(path: Path, samples: int = 3) -> dict:
    raw = path.read_text(encoding="utf-8")
    full, spans = text_index(raw)
    starts = [s[0] for s in spans]
    per_rule = {}
    total = 0
    high = med = 0
    for rid, name, sev, rx in COMPILED:
        hits = []
        for m in rx.finditer(full):
            ms, me = m.start(), m.end()
            k = bisect.bisect_right(starts, ms) - 1
            if k < 0:
                k = 0
            s0, s1, line_no = spans[k]
            text = full[s0:s1]
            a = max(0, ms - s0 - 35)
            b = min(len(text), me - s0 + 35)
            snip = ("…" if a > 0 else "") + text[a:b] + ("…" if b < len(text) else "")
            hits.append({"line": line_no, "match": m.group(0)[:80], "snippet": snip})
        if hits:
            total += len(hits)
            if sev == "High":
                high += len(hits)
            else:
                med += len(hits)
            uniq, seen = [], set()
            for h in hits:
                key = (h["line"], h["snippet"])
                if key in seen:
                    continue
                seen.add(key)
                uniq.append(h)
                if len(uniq) >= samples:
                    break
            per_rule[rid] = {
                "name": name, "severity": sev, "count": len(hits), "samples": uniq,
                "all_lines": sorted({h["line"] for h in hits}),
            }
    return {
        "path": str(path), "file": path.name, "total": total, "high": high, "medium": med,
        "pass": total == 0, "rules": per_rule,
    }


def rel_name(path: Path, base: Path) -> str:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except Exception:
        return path.name


def discover(target: Path, all_pages: bool):
    """(files, base, mode) — 단일 파일 / 도구 목록(geo-meta) / 전체 index.html."""
    if target.is_file():
        return [target], target.parent, "file"
    if not target.is_dir():
        raise SystemExit(f"[err] 대상이 없습니다: {target}")
    meta_path = target / "data" / "geo-meta.json"
    if meta_path.exists() and not all_pages:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        files = []
        for slug in meta.get("tools", {}):
            p = target / slug / "index.html"
            if p.exists():
                files.append(p)
            else:
                print(f"  [warn] 도구 페이지 없음: {p}", file=sys.stderr)
        return files, target, "tools"
    files = sorted(p for p in target.rglob("index.html") if ".git" not in p.parts)
    return files, target, "all"


def main():
    ap = argparse.ArgumentParser(description="무료 웹 도구 유료 누수 검출기")
    ap.add_argument("target", help="HTML 파일 또는 사이트 디렉터리")
    ap.add_argument("--json", dest="json_out", help="결과 JSON 저장 경로")
    ap.add_argument("--samples", type=int, default=3, help="규칙별 샘플 매칭 줄 수(기본 3)")
    ap.add_argument("--all-pages", action="store_true", help="geo-meta 도구 목록 대신 모든 index.html 스캔")
    ap.add_argument("--quiet", action="store_true", help="위반 없는 파일은 출력 생략")
    args = ap.parse_args()

    target = Path(args.target)
    if not target.is_absolute():
        target = (Path.cwd() / target).resolve()
    files, base, mode = discover(target, args.all_pages)
    if not files:
        raise SystemExit(f"[err] 스캔할 HTML이 없습니다: {target}")

    results = []
    for f in files:
        r = scan_html(f, args.samples)
        r["rel"] = rel_name(f, base)
        results.append(r)

    # 콘솔 출력: 경로 순서
    for r in results:
        if args.quiet and r["pass"]:
            continue
        status = "PASS" if r["pass"] else "FAIL"
        print(f"== {r['rel']} — {status} (위반 {r['total']}건 · High {r['high']} · Med {r['medium']}) ==")
        for rid, name, sev, _rx in RULES:
            info = r["rules"].get(rid)
            if not info:
                continue
            print(f"  [{sev}] {rid} ({info['name']}): {info['count']}건")
            for h in info["samples"]:
                print(f"     · L{h['line']}: {h['snippet']}")
        print()

    n_files = len(results)
    n_fail = sum(1 for r in results if not r["pass"])
    n_pass = n_files - n_fail
    tot = sum(r["total"] for r in results)
    tot_high = sum(r["high"] for r in results)
    tot_med = sum(r["medium"] for r in results)
    by_rule = {}
    for rid, name, sev, _rx in RULES:
        c = sum(r["rules"].get(rid, {}).get("count", 0) for r in results)
        if c:
            by_rule[rid] = {"name": name, "severity": sev, "count": c}
    print("─" * 60)
    print(f"스캔 파일 {n_files}개 (mode={mode}) · 위반 파일 {n_fail}개 · PASS {n_pass}개")
    print(f"총 위반 {tot}건 (High {tot_high} · Med {tot_med})")
    if by_rule:
        print("유형별: " + " · ".join(f"{k} {v['count']}" for k, v in sorted(
            by_rule.items(), key=lambda kv: (-kv[1]["count"], kv[0]))))
    verdict = "PASS" if tot == 0 else "FAIL"
    print(f"RESULT: {verdict}")

    if args.json_out:
        payload = {
            "target": str(target), "mode": mode, "scanned_at_file_count": n_files,
            "files": n_files, "fail_files": n_fail, "pass_files": n_pass,
            "total": tot, "high": tot_high, "medium": tot_med,
            "by_rule": by_rule, "result": verdict,
            "results": sorted(results, key=lambda r: (-r["total"], -r["high"], r["rel"])),
        }
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"JSON 저장: {out}")

    sys.exit(0 if tot == 0 else 1)


if __name__ == "__main__":
    main()
