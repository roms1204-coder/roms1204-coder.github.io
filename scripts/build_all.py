#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bodychecknote.com — SSOT 단일 빌더 (C안 1단계 · 격리 작업 폴더 work/ssot-c-plan/).

  data/site.json · data/categories.json · data/tools/*.json
        ↓  validate (스키마·경로·번들 앵커)
  templates/tool.html (Jinja2 마스터 템플릿 1개)
        ↓  render
  {out}/{slug}/index.html + 공통 자산(assets/tool.css · tool.js · fonts · preview · {slug}/assets)
        ↓  gate
  work/check_free_web_leaks.py {out}  →  위반 1건이라도 있으면 exit 1

사용:
  python3 scripts/build_all.py                 # data/tools/*.json 전체 → dist/
  python3 scripts/build_all.py --only sijd     # 1종만
  python3 scripts/build_all.py --out /tmp/x    # 다른 출력 폴더
  python3 scripts/build_all.py --activate-bundle [URL]   # 검증용: 번들 visible=true 강제(실제 발행 아님)
  python3 scripts/build_all.py --only mortons-neuroma --out . --post
        # 사이트 루트로 빌드한 뒤 build_ia.py → build_geo.py 를 자동 후처리(GEO·IA 블록 복원)
        #   순서: ia-style → geo 블록 — 현재 라이브 페이지의 <head> 블록 순서와 같다
종료 코드: 0 = 빌드·게이트 PASS, 1 = 검증/게이트 실패
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import jinja2

HERE = Path(__file__).resolve().parent.parent        # work/ssot-c-plan 또는 work/bodychecknote-pages
WORK = HERE.parent                                    # work
# 저장소 안 사본(scripts/check_free_web_leaks.py)을 우선 사용, 없으면 work/check_free_web_leaks.py
LEAK_CHECKER = HERE / "scripts" / "check_free_web_leaks.py"
if not LEAK_CHECKER.exists():
    LEAK_CHECKER = WORK / "check_free_web_leaks.py"
DATA = HERE / "data"
TEMPLATES = HERE / "templates"
ASSETS = HERE / "assets"
KST_TODAY = "2026-12-26"


class GateError(SystemExit):
    pass


def fail(msg: str) -> None:
    print(f"[GATE FAIL] {msg}", file=sys.stderr)
    raise SystemExit(1)


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def fmt(n: int) -> str:
    return f"{n:,}"


def strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


# ────────────────────────────────────────────────────────────── validate (G1-lite)
def validate_tool(t: dict) -> None:
    slug = t.get("slug", "?")
    need = ["schema", "slug", "status", "lang", "region", "nature", "title", "meta",
            "reviewed", "hero", "bluf_html", "why", "alert", "flags", "quiz",
            "one_move", "sales", "disclaimer_html", "evidence", "related"]
    for k in need:
        if k not in t:
            fail(f"{slug}: 필수 키 누락 '{k}'")
    q = t["quiz"]
    qids = [x["id"] for x in q["questions"]]
    if len(qids) < 3:
        fail(f"{slug}: 문항이 3개 미만")
    if len(q.get("fields", [])) != len(qids):
        fail(f"{slug}: quiz.fields 개수({len(q.get('fields', []))}) != 문항 수({len(qids)})")
    for qq in q["questions"]:
        if len(qq.get("options", [])) < 2:
            fail(f"{slug}: {qq['id']} 선택지 부족")
        for o in qq["options"]:
            if o["v"] not in q["answer_scores"].get(qq["id"], {}):
                fail(f"{slug}: answer_scores[{qq['id']}][{o['v']}] 없음")
    types = [r["type"] for r in q["type_rule"]]
    if types[-1:] != ["C"] or q["type_rule"][-1]["when"].strip() != "true":
        # 폴백 규칙(항상 참)이 마지막에 있어야 판정이 빠지지 않는다
        if q["type_rule"][-1]["when"].strip() != "true":
            fail(f"{slug}: type_rule 마지막 폴백이 'true'가 아님")
    for ty in types:
        if ty not in q["results"]:
            fail(f"{slug}: type_rule '{ty}'의 results 정의 없음")
        r = q["results"][ty]
        for k in ("badge", "color", "name", "desc", "lines", "warn"):
            if k not in r:
                fail(f"{slug}: results.{ty}.{k} 누락")
    for k in ("notes", "func_note", "sub", "labels"):
        if k not in q:
            fail(f"{slug}: quiz.{k} 누락")
    # 미리보기·도해 파일 존재 확인 (원본 assets/ 기준)
    for th in t["sales"].get("preview", {}).get("thumbs", []):
        src = th["src"]                       # ../assets/preview/{slug}/xxx.png
        fn = src.split("/")[-1]
        if not (ASSETS / "preview" / slug / fn).exists():
            fail(f"{slug}: 미리보기 이미지 없음 assets/preview/{slug}/{fn}")
    fig = t["why"].get("figure", {}).get("web", {}).get("src", "")
    if fig:
        fn = fig.split("/")[-1]
        if not (ASSETS / "tools" / slug / fn).exists():
            fail(f"{slug}: Why 도해 없음 assets/tools/{slug}/{fn}")
    mv_fig = t["one_move"].get("figure") or {}
    if mv_fig.get("src"):
        mv = mv_fig["src"].split("/")[-1]
        if not (ASSETS / "tools" / slug / mv).exists():
            fail(f"{slug}: 1동작 도해 없음 assets/tools/{slug}/{mv}")
    # P0-1 목차 마스킹(운동명 금지) — 누수 검사와 별개로 데이터 단계에서 한 번 더
    banned = re.compile(r"글루트\s*브리지|클램셸|스텝\s*다운|데드\s*버그|버드\s*독|미니\s*스쿼트")
    for row in t["sales"].get("toc", []):
        if banned.search(row["text"]):
            fail(f"{slug}: toc에 운동명 노출 '{row['text']}'")


# ────────────────────────────────────────────────────────────── derive
def derive_bundle_card(t: dict, activate_url: str | None) -> dict | None:
    """P0-2: bundle.visible=false 면 None(카드 자체 렌더 안 함).
    true 면 URL·가격·쪽수 필수, 단품 합계(=단가×종수)·절약액은 실제 단가로 계산(앵커 규칙)."""
    b = t.get("bundle")
    if not b:
        return None
    visible = bool(b.get("visible"))
    url = b.get("url")
    if activate_url is not None:            # 검증용 강제 활성화(테스트 빌드에서만)
        visible = True
        url = activate_url
    if not visible:
        return None
    if not url:
        fail(f"{t['slug']}: bundle.visible=true 인데 url 없음")
    if not b.get("price") or not b.get("pages"):
        fail(f"{t['slug']}: bundle.visible=true 인데 price/pages 없음")
    single = int(t["sales"]["price"])
    count = len(b.get("members", []))
    if count < 2:
        fail(f"{t['slug']}: bundle.members 2종 미만")
    list_total = single * count
    price = int(b["price"])
    if price >= list_total:
        fail(f"{t['slug']}: bundle 가격({price}) >= 단품 합계({list_total}) — 앵커 규칙 위반")
    save = list_total - price
    per_unit = round(price / count)
    return {
        "kicker": b["kicker"], "name": b["name"], "pages": b["pages"],
        "recommend": bool(b.get("recommend")), "price_num": fmt(price),
        "price_label": b.get("price_label") or f"{fmt(price)}원",
        "list_total_label": f"{fmt(list_total)}원",
        "per_unit_label": f"{fmt(per_unit)}원",
        "save_label": f"{fmt(save)}원", "count": count,
        "url": url, "cta_label": b.get("cta_label", "올인원 팩 보기"),
    }


def build_faq(t: dict, site: dict) -> list[dict]:
    pages = t["sales"].get("pages", "")
    items = []
    # 도구별 FAQ가 있으면 그것을 그대로 쓴다(예: sijd P1-3 — 환불·결제·나에게 맞나 포함 5문항)
    custom = t.get("faq")
    if custom:
        for f in custom:
            items.append({"q": f["q"], "a": f["a"].replace("{pages}", str(pages))})
        return items
    for f in site["common_faq"]:
        items.append({"q": f["q"], "a": f["a"].replace("{pages}", str(pages))})
    for f in t["sales"].get("faq_extra", []):
        items.append({"q": f["q"], "a": f["a"]})
    return items


def build_jsonld(t: dict, site: dict, region_label: str, faq: list[dict]) -> tuple[str, str, str]:
    origin = site["site"]["origin"].rstrip("/")
    canon = t["meta"]["canonical"]
    rev = t["reviewed"]
    cite = t.get("citation") or {}
    med = {
        "@context": "https://schema.org",
        "@type": "MedicalWebPage",
        "@id": canon + "#webpage",
        "url": canon,
        "name": t["meta"]["title"],
        "description": t["meta"]["description"],
        "inLanguage": "ko-KR",
        "isPartOf": {"@id": origin + "/#website"},
        "about": {
            "@type": "MedicalCondition",
            "name": t["title"]["ko"],
            "alternateName": t["alias"],
            "signOrSymptom": [{"@type": "MedicalSignOrSymptom", "name": s} for s in t["symptoms"]],
        },
        "mainEntity": {
            "@type": "WebApplication",
            "name": t["meta"].get("webapp_name") or t["title"]["short"],
            "applicationCategory": "HealthApplication",
            "operatingSystem": "Web",
            "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
        },
        "medicalAudience": {"@type": "MedicalAudience", "audienceType": "Patient"},
        "reviewedBy": {"@id": origin + "/about/#author"},
        "author": {"@id": origin + "/about/#author"},
        "publisher": {"@id": origin + "/#organization"},
        "dateModified": rev["dateModified"],
        "lastReviewed": rev["lastReviewed"],
    }
    if cite:
        med["citation"] = [{
            "@type": "CreativeWork", "name": cite["name"],
            "isPartOf": {"@type": "Periodical", "name": cite["journal"]},
            "datePublished": cite["year"],
        }]
    crumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": origin + "/"},
            {"@type": "ListItem", "position": 2, "name": "전체 도구", "item": origin + "/directory/"},
            {"@type": "ListItem", "position": 3, "name": region_label, "item": f"{origin}/directory/#{t['region']}"},
            {"@type": "ListItem", "position": 4, "name": t["title"]["short"], "item": canon},
        ],
    }
    dump = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")
    # FAQPage JSON-LD는 Google FAQ 리치결과 폐지(2023)로 미출력 — 화면의 FAQ 본문만 유지한다.
    faq_ld = ""
    return dump(med), dump(crumb), faq_ld


def build_client_data(t: dict) -> str:
    q = t["quiz"]
    results = {}
    for ty, r in q["results"].items():
        results[ty] = {k: r.get(k) for k in ("badge", "color", "name", "desc", "lines", "warn", "cta_line", "result_cta")}
    client = {
        "slug": t["slug"],
        "qids": [x["id"] for x in q["questions"]],
        "fields": q["fields"],
        "answer_scores": q["answer_scores"],
        "type_rule": q["type_rule"],
        "results": results,
        "labels": q["labels"],
        "notes": q["notes"],
        "note_rules": q.get("note_rules") or [],
        "func_note": q["func_note"],
        "sub": q["sub"],
        "sticky": t["sales"].get("sticky", {}),
        "sales": {
            "visible": bool(t["sales"].get("visible", True)),
            "url": t["sales"].get("groble_url") if t["sales"].get("visible", True) else None,
            "price_label": t["sales"].get("price_label"),
            "cta_label": t["sales"].get("cta_label"),
        },
    }
    s = json.dumps(client, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return s.replace("<!--", "<\\!--")


# ────────────────────────────────────────────────────────────── render
def render_tool(t: dict, site: dict, cats: dict, env: jinja2.Environment, activate_url: str | None) -> str:
    slug = t["slug"]
    region_label = next((r["label"] for r in cats["regions"] if r["key"] == t["region"]), t["region"])
    faq = build_faq(t, site)
    labels = dict(site["labels"])
    labels["bluf_kicker"] = labels["bluf_kicker"].format(date=t["reviewed"]["lastReviewed"])
    labels["quiz_title"] = labels["quiz_title"].format(n=len(t["quiz"]["questions"]))
    labels["faq_title"] = labels["faq_title"].format(n=len(faq))

    bundle_card = derive_bundle_card(t, activate_url)
    single_card = {"price_num": fmt(int(t["sales"]["price"]))}
    coupang_items = [c for c in t.get("coupang", []) if c.get("visible", True) and c.get("url")]
    med, crumb, faq_ld = build_jsonld(t, site, region_label, faq)

    tpl = env.get_template("tool.html")
    out = tpl.render(
        site=site["site"], labels=labels, counts=site["counts"], tool=t,
        region_label=region_label, footer_nav=site["footer_nav"],
        faq_items=faq, bundle_card=bundle_card, single_card=single_card,
        coupang_items=coupang_items,
        jsonld_medical=med, jsonld_breadcrumb=crumb, jsonld_faq=faq_ld,
        tool_data_json=build_client_data(t),
    )
    # G4-lite: 템플릿 잔여물·구조 검사
    if "{{" in out or "{%" in out or "{#" in out:
        fail(f"{slug}: 템플릿 잔여물({{{{ / {{% ) 남음")
    if out.count("<h1") != 1:
        fail(f"{slug}: <h1> 개수 {out.count('<h1')} != 1")
    if 'rel="canonical"' not in out:
        fail(f"{slug}: canonical 누락")
    # P0-2 카드가 꺼져 있으면 마커 자체가 없어야 한다(허위 노출 0)
    if not bundle_card and 'id="priceCard"' in out:
        fail(f"{slug}: bundle.visible=false 인데 가격비교 카드 렌더됨")
    return out


def _copy_if_needed(src: Path, dst: Path) -> bool:
    """원본과 대상이 같은 파일이면(저장소에서 --out . 실행) 건너뛴다."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and src.resolve() == dst.resolve():
        return False
    shutil.copy2(src, dst)
    return True


def copy_assets(slugs: list[str], out_dir: Path) -> list[str]:
    copied = []
    (out_dir / "assets").mkdir(parents=True, exist_ok=True)
    for name in ("tool.css", "tool.js"):
        if _copy_if_needed(ASSETS / name, out_dir / "assets" / name):
            copied.append(f"assets/{name}")
    fonts_src = ASSETS / "fonts"
    if fonts_src.exists():
        (out_dir / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
        for f in sorted(fonts_src.glob("*.woff2")):
            if _copy_if_needed(f, out_dir / "assets" / "fonts" / f.name):
                copied.append(f"assets/fonts/{f.name}")
    for slug in slugs:
        prev = ASSETS / "preview" / slug
        if prev.exists():
            (out_dir / "assets" / "preview" / slug).mkdir(parents=True, exist_ok=True)
            for f in sorted(prev.iterdir()):
                if f.is_file() and _copy_if_needed(f, out_dir / "assets" / "preview" / slug / f.name):
                    copied.append(f"assets/preview/{slug}/{f.name}")
        tool_assets = ASSETS / "tools" / slug
        if tool_assets.exists():
            (out_dir / slug / "assets").mkdir(parents=True, exist_ok=True)
            for f in sorted(tool_assets.iterdir()):
                if f.is_file() and _copy_if_needed(f, out_dir / slug / "assets" / f.name):
                    copied.append(f"{slug}/assets/{f.name}")
    return copied


def run_leak_gate(out_dir: Path) -> int:
    if not LEAK_CHECKER.exists():
        fail(f"누수 검사기 없음: {LEAK_CHECKER}")
    print("\n" + "─" * 66)
    print(f"[GATE G2] 유료 누수 검사: python3 {LEAK_CHECKER} {out_dir}")
    print("─" * 66)
    r = subprocess.run([sys.executable, str(LEAK_CHECKER), str(out_dir)])
    return r.returncode


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="slug 1종만 빌드")
    ap.add_argument("--out", default=str(HERE / "dist"), help="출력 폴더(기본 dist/)")
    ap.add_argument("--activate-bundle", nargs="?", const="https://www.groble.im/products/TEST-ACTIVATE",
                    default=None, help="검증 전용: 번들 visible=true + 이 URL로 강제 활성화")
    ap.add_argument("--post", action="store_true",
                    help="빌드·누수 게이트 PASS 후 build_ia.py → build_geo.py 사이트 전역 후처리 실행(GEO·IA 블록 복원; --out 이 이 사이트 루트일 때만)")
    args = ap.parse_args()

    out_dir = Path(args.out).resolve()
    site = load_json(DATA / "site.json")
    cats = load_json(DATA / "categories.json")
    files = sorted((DATA / "tools").glob("*.json"))
    tools = [load_json(f) for f in files]
    if args.only:
        tools = [t for t in tools if t["slug"] == args.only]
        if not tools:
            fail(f"--only {args.only}: data/tools/{args.only}.json 없음")

    print(f"[load] site.json · categories.json · tools {len(tools)}종: {', '.join(t['slug'] for t in tools)}")
    for t in tools:
        validate_tool(t)
        print(f"  ✓ {t['slug']} schema={t['schema']} status={t['status']} questions={len(t['quiz']['questions'])} "
              f"results={''.join(t['quiz']['results'].keys())} bundle.visible={bool(t.get('bundle', {}).get('visible'))}")

    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(TEMPLATES)),
        autoescape=False, keep_trailing_newline=True, undefined=jinja2.Undefined,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    slugs, report = [], []
    for t in tools:
        slug = t["slug"]
        page = render_tool(t, site, cats, env, args.activate_bundle)
        target = out_dir / slug / "index.html"
        if target.exists():
            target.unlink()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding="utf-8")
        slugs.append(slug)
        report.append((slug, len(page)))
    copied = copy_assets(slugs, out_dir)

    print("\n[render]")
    for slug, n in report:
        print(f"  → {out_dir / slug / 'index.html'}  ({n:,} chars)")
    print(f"[assets] 복사 {len(copied)}개: " + ", ".join(copied))

    rc = run_leak_gate(out_dir)
    if rc != 0:
        print("\n[RESULT] FAIL — 유료 누수 검사에서 위반이 있어 빌드를 중단합니다.", file=sys.stderr)
        raise SystemExit(1)

    if args.post:
        # build_all 렌더 결과에는 build_geo/build_ia 가 넣는 블록(GEO 헤드·BLUF·답변 캡슐·IA crumb/same)이 없다.
        # 사이트 루트 빌드일 때만 후처리를 이어 달아, 재빌드 후 블록이 빠진 페이지가 남지 않게 한다.
        if out_dir != HERE.resolve():
            fail(f"--post 는 사이트 루트(--out {HERE})에서만 쓸 수 있습니다.")
        for script in ("build_ia.py", "build_geo.py"):
            print(f"\n[post] python3 scripts/{script} --site {out_dir}")
            r = subprocess.run([sys.executable, str(HERE / "scripts" / script), "--site", str(out_dir)])
            if r.returncode != 0:
                fail(f"후처리 실패: {script} (exit {r.returncode})")

    print(f"\n[RESULT] PASS — {len(slugs)}종 빌드 · 유료 누수 0건 · 출력: {out_dir}")


if __name__ == "__main__":
    main()
