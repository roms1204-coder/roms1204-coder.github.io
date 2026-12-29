#!/usr/bin/env python3
"""build_geo.py — bodychecknote.com GEO(생성형 엔진 최적화) A안 일괄 빌드 스크립트

한 번 실행하면 아래를 멱등하게 재생성/갱신한다(반복 실행해도 중복·손상 없음).
  1. HTML 52페이지(홈·도구 26·가이드 9·영문 10·디렉토리·가이드 목록·정책 4) <head>에
     <!-- geo:start --> … <!-- geo:end --> 블록 주입/교체
       - JSON-LD: 홈 WebSite+Organization+Person / 도구 MedicalWebPage /
                  가이드 MedicalWebPage / 영문 MedicalWebPage(en-US) / 정책·목록 WebPage
       - hreflang 5쌍(ko-KR / en-US / x-default) 상호 연결
       - og:url 누락 페이지 보완(canonical 값) — og:image·twitter 카드는 2주 차(B안)
       - 도구 페이지 BLUF 요약 스타일(geo-style), 영문 페이지 Gumroad CTA 숨김 플래그 스타일
  2. 도구 19종 본문: 히어로 직후에 BLUF 3줄 요약 + 가시 검수/수정일 블록(BLUF) 주입/교체
  2-b. 도구 중 answer_blocks 가 있는 6종: 해설 소제목 직후에 40~80어절 자기완결 답변 캡슐 주입/교체
     (문안은 data/geo-meta.json tools.<slug>.answer_blocks. 형식은 boringmarketer/boring-marketing-skills
      v4.1.1 — MIT © 2026 Boring Marketing, LLC seo-content 지침 발췌·적용)
  3. 영문 10편: 깨진 Gumroad 404 CTA에 data-geo-gumroad-cta="hidden" 플래그 부여(삭제 아님)
  4. en/index.html: 영문 10종 허브(EN_PAIRS) 재생성(빌드 산출물, HTTP 404 해소)
  5. sitemap.xml: /en/ 허브 등록
  6. .indexnow-urls.txt: 이번 실행에서 바뀐 URL 목록(IndexNow 제출용)

원천 데이터: data/geo-meta.json (사람이 적은 값만 사용).
  - lastReviewed: HTML에 이미 명시된 검수·확인일만. 자동으로 오늘 날짜로 올리지 않는다.
  - 날짜 갱신이 실제로 있었을 때만: python3 scripts/build_geo.py --set-reviewed tool:wrist-check 2026-12-22
  - Gumroad 상품 발행 후 CTA 켜기: data/geo-meta.json 의 en.<slug>.gumroad_live 를 true 로 바꾸고 재실행.

사용: python3 scripts/build_geo.py [--site PATH] [--check]
      python3 scripts/build_geo.py --set-reviewed KIND:SLUG YYYY-MM-DD
      (KIND = tool | guide | en)
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

SITE = "https://bodychecknote.com"
HEAD_START = "<!-- geo:start (scripts/build_geo.py 자동 생성 — 수정은 data/geo-meta.json에서) -->"
HEAD_END = "<!-- geo:end -->"
BLUF_START = "<!-- GEO:BLUF-START (scripts/build_geo.py 자동 생성 — 문안은 data/geo-meta.json의 bluf) -->"
BLUF_END = "<!-- GEO:BLUF-END -->"
ANS_START = "<!-- GEO:ANS-START (scripts/build_geo.py 자동 생성 — 문안은 data/geo-meta.json의 answer_blocks) -->"
ANS_END = "<!-- GEO:ANS-END -->"

# 영문 ↔ 국문 짝 (hreflang 상호 지정 · /en/ 허브 카드 순서)
#   라이브 en/ 하위 폴더 기준 10종(구 5종 + 2026-12-27 rcrsp·koa·neck·tkr + 2026-12-28 tennis-elbow).
#   새 영문 페이지가 배포되면 여기에 추가한다(없는 페이지는 main 에서 즉시 실패, 미등재 en/ 폴더는 경고).
EN_PAIRS = [
    "achilles", "pttd", "cnslbp", "trigger-finger", "wrist-check",
    "rcrsp", "koa", "neck", "tkr", "tennis-elbow",
]
NUM_WORDS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve"]


def num_word(n: int) -> str:
    return NUM_WORDS[n] if 0 <= n < len(NUM_WORDS) else str(n)

# data/geo-meta.json 의 en.<slug> 가 아직 없는 영문 페이지(2026-12-27 rcrsp·koa·neck·tkr, 2026-12-28 tennis-elbow)는
#   라이브 en/index.html 카드 문안을 그대로 유지한다(geo-meta 에 en.<slug> 를 추가하면 그 값이 우선).
EN_HUB_CARD_FALLBACK = {
    "rcrsp": {
        "card_title": "Shoulder pain when lifting your arm (RCRSP)",
        "card_desc": "Sharp catch reaching for the seatbelt or aching at night? Free 5-question self-check, red-flag screen, and one gentle starter move.",
    },
    "koa": {
        "card_title": "Knee osteoarthritis self-check",
        "card_desc": "Stiff, sore knee going down stairs or after sitting? Free 5-question self-check, red-flag screen, and one gentle starter move.",
    },
    "neck": {
        "card_title": "Stiff, heavy neck self-check",
        "card_desc": "Heavy, stiff neck after hours at a desk? Free 5-question self-check, red-flag screen, and one gentle starter move.",
    },
    "tkr": {
        "card_title": "Knee replacement recovery check",
        "card_desc": "Stiff knee after knee replacement surgery? Free 5-question recovery check, red-flag screen, and one gentle starter move.",
    },
    "tennis-elbow": {
        "card_title": "Outer elbow pain (tennis elbow) self-check",
        "card_desc": "Sharp, stabbing pain on the outside of the elbow when you grip a cup or shake hands? Free 5-question self-check, red-flag screen, and one gentle starter move.",
    },
}


def en_card(meta: dict, slug: str) -> dict:
    """en 허브 카드 문안: geo-meta.json en.<slug> 우선, 없으면 라이브 카드 대체 문안."""
    if slug in meta["en"]:
        return meta["en"][slug]
    if slug in EN_HUB_CARD_FALLBACK:
        return EN_HUB_CARD_FALLBACK[slug]
    raise SystemExit(f"en/{slug}: data/geo-meta.json 의 en.{slug} 항목도, 카드 대체 문안도 없습니다.")

# 도구 페이지 BLUF 스타일 — 두 팔레트(틸·네이비/테라) 모두와 맞는 중립 흰 카드
GEO_STYLE = """<style id="geo-style">
/* GEO: BLUF 3줄 요약 (scripts/build_geo.py) */
.geo-bluf{max-width:740px;margin:18px auto 6px;padding:16px 18px 15px;background:#FFFFFF;border:1px solid #E3D5C2;border-radius:16px;box-shadow:0 1px 0 rgba(21,43,71,.04);color:#33332F;font-size:15px;line-height:1.74;letter-spacing:-.01em;word-break:keep-all}
.geo-bluf *{box-sizing:border-box}
.geo-bluf p{margin:0;font-size:15px;line-height:1.74}
.geo-bluf .geo-bluf-list{margin:0;padding:0;list-style:none}
.geo-bluf .geo-bluf-list li{position:relative;margin:0 0 5px;padding-left:15px;font-size:15px;line-height:1.74;color:#33332F}
.geo-bluf .geo-bluf-list li:last-child{margin-bottom:0}
.geo-bluf .geo-bluf-list li::before{content:"";position:absolute;left:1px;top:.74em;width:5px;height:5px;border-radius:50%;background:#155851}
.geo-bluf .geo-bluf-kicker{display:block;margin:0 0 6px;font-size:12px;font-weight:800;line-height:1.5;color:#155851;letter-spacing:0}
.geo-bluf strong{color:#0F2238;font-weight:800}
.geo-bluf .geo-bluf-lang{margin:9px 0 0;font-size:13px;line-height:1.5}
.geo-bluf .geo-bluf-lang a{color:#155851;font-weight:700;text-decoration:underline;text-underline-offset:2px}
@media(max-width:480px){.geo-bluf{margin:14px 10px 4px;padding:14px 15px 13px;border-radius:14px}.geo-bluf p,.geo-bluf .geo-bluf-list li{font-size:15px;line-height:1.72}}
/* GEO: 해설 소제목 직후 답변 캡슐 (scripts/build_geo.py — data/geo-meta.json answer_blocks) */
.geo-answer{max-width:100%;margin:0 0 14px;padding:12px 14px 12px 15px;background:#FBF8F3;border:1px solid #E3D5C2;border-left:4px solid #B65C43;border-radius:10px;color:#33332F;font-size:15px;line-height:1.74;letter-spacing:-.01em;word-break:keep-all}
.geo-answer p{margin:0;font-size:15px;line-height:1.74}
.geo-answer strong{color:#0F2238;font-weight:800}
@media(max-width:480px){.geo-answer{margin:0 0 12px;padding:11px 12px 11px 13px;border-radius:9px}.geo-answer p{font-size:15px;line-height:1.72}}
@media(prefers-reduced-motion:reduce){.geo-answer{transition:none}}
</style>"""

GUMROAD_FLAG_STYLE = """<style id="geo-gumroad-flag">
/* GEO: Gumroad 상품 미발행(HTTP 404) 동안 깨진 CTA를 숨긴다(삭제 아님).
   상품 발행 시 data/geo-meta.json 의 en.<slug>.gumroad_live=true 로 바꾸고 build_geo.py 재실행 → data-geo-gumroad-cta="live" */
[data-geo-gumroad-cta="hidden"]{display:none !important}
/* CTA 상자만 남아 빈 박스가 되지 않도록, CTA가 숨겨진 2칸 상자는 1칸으로 */
.offer-box:has(> .offer-cta[data-geo-gumroad-cta="hidden"]){grid-template-columns:1fr}
</style>"""

EN_HUB_STYLE = """<style id="en-hub-style">
  :root{--bg:#FAF7F2;--surface:#FFFFFF;--surface-soft:#F3EDE3;--ink:#1D2B36;--ink-muted:#52606B;--line:#E2D9CB;--accent:#155851;--accent-deep:#0F423C;--accent-soft:#EAF2EF;--warm:#B65C43;--radius:16px}
  *{box-sizing:border-box}
  html{-webkit-text-size-adjust:100%}
  body{margin:0;background:var(--bg);color:var(--ink);font-family:"Pretendard Variable",Pretendard,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;font-size:16px;line-height:1.68;-webkit-font-smoothing:antialiased}
  a{color:var(--accent)}
  .wrap{max-width:860px;margin:0 auto;padding:0 18px}
  header.site-head{border-bottom:1px solid var(--line);background:rgba(250,247,242,.96)}
  .head-row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 0;flex-wrap:wrap}
  .brand{display:inline-flex;align-items:baseline;gap:8px;text-decoration:none;color:var(--ink)}
  .brand b{font-size:16px;font-weight:800;letter-spacing:-.01em}
  .brand span{font-size:12.5px;color:var(--ink-muted)}
  .head-links{display:flex;gap:14px;flex-wrap:wrap;font-size:13.5px;font-weight:700}
  .head-links a{text-decoration:none;color:var(--accent)}
  .head-links a:hover{text-decoration:underline}
  main{padding:8px 0 40px}
  .hero{padding:30px 0 8px}
  .eyebrow{display:inline-block;font-size:12px;font-weight:800;letter-spacing:.04em;color:var(--accent);background:var(--accent-soft);border:1px solid #CFE0DA;border-radius:999px;padding:4px 10px}
  h1{margin:12px 0 10px;font-size:clamp(26px,5.4vw,36px);line-height:1.24;letter-spacing:-.035em;color:var(--ink);font-weight:800}
  .lead{margin:0 0 12px;color:var(--ink-muted);font-size:16px;max-width:640px}
  .badges{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 6px;padding:0;list-style:none}
  .badges li{font-size:12.5px;font-weight:700;color:var(--accent);background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:5px 11px}
  .lang-note{margin:14px 0 0;font-size:13.5px;color:var(--ink-muted)}
  .lang-note a{font-weight:800;color:var(--accent);text-decoration:underline;text-underline-offset:2px}
  h2{font-size:clamp(19px,3.6vw,22px);line-height:1.35;letter-spacing:-.03em;margin:30px 0 4px;color:var(--ink)}
  .sec-lead{margin:0 0 12px;font-size:13.5px;color:var(--ink-muted)}
  .cards{display:grid;grid-template-columns:1fr;gap:12px;margin:0;padding:0;list-style:none}
  @media(min-width:640px){.cards{grid-template-columns:1fr 1fr}}
  .card{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:18px 18px 16px;display:flex;flex-direction:column;gap:8px;box-shadow:0 1px 0 rgba(29,43,54,.03)}
  .card h3{margin:0;font-size:17px;line-height:1.4;letter-spacing:-.02em}
  .card h3 a{color:var(--accent);text-decoration:none;font-weight:800}
  .card h3 a:hover{text-decoration:underline}
  .card p{margin:0;font-size:14px;line-height:1.68;color:var(--ink-muted)}
  .card .card-foot{margin-top:4px;display:flex;flex-wrap:wrap;gap:10px;font-size:13px;font-weight:700}
  .card .card-foot a{text-decoration:none}
  .card .card-foot a:hover{text-decoration:underline}
  .card .card-foot .ko{color:var(--ink-muted);font-weight:600}
  .note{background:var(--surface-soft);border:1px solid var(--line);border-radius:var(--radius);padding:18px 18px 16px;margin:26px 0 0}
  .note h2{margin:0 0 8px;font-size:19px}
  .note p{margin:0 0 10px;font-size:14px;line-height:1.72;color:var(--ink-muted)}
  .note p:last-child{margin-bottom:0}
  .note b{color:var(--ink)}
  .note ul{margin:0;padding-left:18px;font-size:14px;line-height:1.75;color:var(--ink-muted)}
  .note li{margin:2px 0}
  footer.site-foot{border-top:1px solid var(--line);padding:18px 0 34px;font-size:12.5px;color:var(--ink-muted)}
  footer.site-foot .foot-links{display:flex;flex-wrap:wrap;gap:6px 14px;margin:0 0 10px;font-weight:700}
  footer.site-foot a{color:var(--accent);text-decoration:none}
  footer.site-foot a:hover{text-decoration:underline}
  footer.site-foot p{margin:0 0 6px}
  @media(max-width:480px){.hero{padding-top:22px}.card{padding:16px 15px 14px}}
</style>"""


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or ""))).strip()


# ────────────────────────────── page parsing ──────────────────────────────
def page_info(path: Path) -> dict:
    s = path.read_text(encoding="utf-8")
    t = re.search(r"<title[^>]*>(.*?)</title>", s, re.S)
    d = re.search(r'<meta\s+name="description"\s+content="(.*?)"', s, re.S)
    c = re.search(r'<link\s+rel="canonical"\s+href="(.*?)"', s, re.S)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", s, re.S)
    return {
        "html": s,
        "title": strip_tags(t.group(1)) if t else "",
        "description": html.unescape(d.group(1)).strip() if d else "",
        "canonical": c.group(1).strip() if c else "",
        "h1": strip_tags(h1.group(1)) if h1 else "",
    }


def classify(rel: str, meta: dict):
    """rel = 'achilles/index.html' 형태. 페이지 종류 반환."""
    if rel == "index.html":
        return ("home", None)
    if rel == "en/index.html":
        return ("en-hub", None)
    parts = rel.split("/")
    if parts[0] == "en" and len(parts) == 3 and parts[1] in meta["en"]:
        return ("en", parts[1])
    if parts[0] == "guides" and len(parts) == 3 and parts[1] in meta["guides"]:
        return ("guide", parts[1])
    if parts[0] == "guides" and rel == "guides/index.html":
        return ("guides-hub", None)
    if len(parts) == 2 and parts[0] in meta["tools"]:
        return ("tool", parts[0])
    if len(parts) == 2 and parts[0] in meta["pages"]:
        return ("page", parts[0])
    return ("other", None)


def all_pages(site: Path, meta: dict):
    """사이트의 index.html을 문서 순서(홈 → 도구 → 가이드 → 영문 → 나머지)로 정렬해 반환."""
    rels = sorted(
        p.relative_to(site).as_posix()
        for p in site.rglob("index.html")
        if ".git" not in p.parts
    )
    order = {"home": 0, "tool": 1, "guide": 2, "en": 3, "en-hub": 4, "guides-hub": 5, "page": 6, "other": 9}
    out = []
    for rel in rels:
        kind, slug = classify(rel, meta)
        out.append((order[kind], rel, kind, slug))
    if not any(r == "en/index.html" for r in rels):  # en/index.html 허브는 빌드 산출물(없으면 생성)
        out.append((order["en-hub"], "en/index.html", "en-hub", None))
    out.sort()
    return out


# ────────────────────────────── JSON-LD builders ──────────────────────────────
def jld(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(", ", ": "))


def organization_node(meta: dict) -> dict:
    s = meta["site"]
    return {
        "@type": "Organization",
        "@id": s["organization_id"],
        "name": s["name"],
        "alternateName": s["alternate_name"],
        "url": s["url"],
        "email": s["email"],
        "founder": {"@id": s["author_id"]},
        "sameAs": s["same_as"],
    }


def website_node(meta: dict) -> dict:
    s = meta["site"]
    return {
        "@type": "WebSite",
        "@id": s["website_id"],
        "url": s["url"],
        "name": s["name"],
        "alternateName": s["alternate_name"],
        "inLanguage": "ko-KR",
        "publisher": {"@id": s["organization_id"]},
    }


def person_node(meta: dict) -> dict:
    s = meta["site"]
    return {
        "@type": "Person",
        "@id": s["author_id"],
        "name": s["author_name"],
        "jobTitle": s["author_job_title"],
        "description": "근골격계 재활을 다루는 현직 물리치료사(대한민국 면허 보유). 실명·소속 비공개 원칙에 따라 활동명으로 표기합니다.",
        "url": SITE + "/about/",
        "worksFor": {"@id": s["organization_id"]},
        "knowsAbout": ["근골격계 물리치료", "재활 운동", "환자 교육"],
    }


def citation_node(c: dict) -> dict:
    node = {"@type": "CreativeWork", "name": c["name"]}
    if c.get("journal"):
        node["isPartOf"] = {"@type": "Periodical", "name": c["journal"]}
    if c.get("publisher"):
        node["publisher"] = {"@type": "Organization", "name": c["publisher"]}
    node["datePublished"] = str(c["year"])
    return node


def tool_ld(slug: str, meta: dict, info: dict) -> dict:
    t = meta["tools"][slug]
    url = f"{SITE}/{slug}/"
    obj = {
        "@context": "https://schema.org",
        "@type": "MedicalWebPage",
        "@id": f"{url}#webpage",
        "url": url,
        "name": info["title"],
        "description": info["description"],
        "inLanguage": "ko-KR",
        "isPartOf": {"@id": meta["site"]["website_id"]},
        "about": {
            "@type": "MedicalCondition",
            "name": t["condition_ko"],
            "alternateName": t["alias"],
            "signOrSymptom": [
                {"@type": "MedicalSignOrSymptom", "name": x} for x in t["symptoms_ko"]
            ],
        },
        "mainEntity": {
            "@type": "WebApplication",
            "name": t["webapp_name"],
            "applicationCategory": "HealthApplication",
            "operatingSystem": "Web",
            "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
        },
        "medicalAudience": {"@type": "MedicalAudience", "audienceType": "Patient"},
        "reviewedBy": {"@id": meta["site"]["author_id"]},
        "author": {"@id": meta["site"]["author_id"]},
        "publisher": {"@id": meta["site"]["organization_id"]},
        "dateModified": t["date_modified"],
    }
    if t.get("last_reviewed"):
        obj["lastReviewed"] = t["last_reviewed"]
    if t.get("citation"):
        obj["citation"] = [citation_node(t["citation"])]
    return obj


def guide_ld(slug: str, meta: dict, info: dict) -> dict:
    g = meta["guides"][slug]
    url = f"{SITE}/guides/{slug}/"
    return {
        "@context": "https://schema.org",
        "@type": "MedicalWebPage",
        "@id": f"{url}#webpage",
        "url": url,
        "name": info["title"],
        "description": info["description"],
        "inLanguage": "ko-KR",
        "isPartOf": {"@id": meta["site"]["website_id"]},
        "about": {"@type": "MedicalCondition", "name": g["about_ko"], "alternateName": g["alias"]},
        "relatedLink": f"{SITE}/{g['related_tool']}/",
        "lastReviewed": g["last_reviewed"],
        "reviewedBy": {"@id": meta["site"]["author_id"]},
        "author": {"@id": meta["site"]["author_id"]},
        "publisher": {"@id": meta["site"]["organization_id"]},
        "dateModified": g["date_modified"],
    }


def en_ld(slug: str, meta: dict, info: dict) -> dict:
    e = meta["en"][slug]
    url = f"{SITE}/en/{slug}/"
    obj = {
        "@context": "https://schema.org",
        "@type": "MedicalWebPage",
        "@id": f"{url}#webpage",
        "url": url,
        "name": info["title"],
        "description": info["description"],
        "inLanguage": "en-US",
        "isPartOf": {"@id": meta["site"]["website_id"]},
        "about": {
            "@type": "MedicalCondition",
            "name": e["condition_en"],
            "alternateName": e["alias"],
            "signOrSymptom": [
                {"@type": "MedicalSignOrSymptom", "name": x} for x in e["symptoms"]
            ],
        },
        "mainEntity": {
            "@type": "WebApplication",
            "name": e["webapp_name"],
            "applicationCategory": "HealthApplication",
            "operatingSystem": "Web",
            "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        },
        "medicalAudience": {"@type": "MedicalAudience", "audienceType": "Patient"},
        "reviewedBy": {"@id": meta["site"]["author_id"]},
        "author": {"@id": meta["site"]["organization_id"]},
        "publisher": {"@id": meta["site"]["organization_id"]},
        "dateModified": e["date_modified"],
    }
    if e.get("last_reviewed"):
        obj["lastReviewed"] = e["last_reviewed"]
    return obj


def simple_page_ld(name: str, meta: dict, info: dict) -> dict:
    p = meta["pages"][name]
    url = f"{SITE}/{name}/"
    obj = {
        "@context": "https://schema.org",
        "@type": p["type"],
        "@id": f"{url}#webpage",
        "url": url,
        "name": info["title"],
        "description": info["description"],
        "inLanguage": "ko-KR",
        "isPartOf": {"@id": meta["site"]["website_id"]},
        "about": {"@id": meta["site"]["organization_id"]},
        "publisher": {"@id": meta["site"]["organization_id"]},
        "dateModified": p["date_modified"],
    }
    if name == "directory":
        obj["mainEntity"] = {"@id": f"{SITE}/directory/#collection"}
    return obj


def guides_hub_ld(meta: dict, info: dict, guide_infos: dict) -> dict:
    url = f"{SITE}/guides/"
    guide_slugs = list(meta["guides"].keys())
    items = []
    for i, slug in enumerate(guide_slugs, 1):
        items.append({
            "@type": "ListItem",
            "position": i,
            "name": guide_infos[slug]["h1"] or meta["guides"][slug]["about_ko"],
            "url": f"{SITE}/guides/{slug}/",
        })
    return {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "@id": f"{url}#webpage",
        "url": url,
        "name": info["title"],
        "description": info["description"],
        "inLanguage": "ko-KR",
        "isPartOf": {"@id": meta["site"]["website_id"]},
        "about": {"@id": meta["site"]["organization_id"]},
        "publisher": {"@id": meta["site"]["organization_id"]},
        "mainEntity": {
            "@type": "ItemList",
            "@id": f"{url}#itemlist",
            "numberOfItems": len(items),
            "itemListElement": items,
        },
        "dateModified": meta["pages"]["guides"]["date_modified"],
    }


EN_HUB = {
    "url": SITE + "/en/",
    "title": "Free 3-Minute Self-Checks (English) | Gentle Day · BodyCheckNote",
    "description": (
        "Ten free 3-minute self-checks in English — Achilles tendon pain, low back pain, "
        "inner ankle pain (PTTD), trigger finger, thumb-side wrist pain, shoulder pain when "
        "lifting your arm (RCRSP), knee osteoarthritis, stiff heavy neck, knee replacement "
        "recovery, and outer elbow pain (tennis elbow). Reviewed by a licensed physical therapist. Educational only."
    ),
}


def en_hub_ld(meta: dict) -> dict:
    slugs = EN_PAIRS
    items = [
        {
            "@type": "ListItem",
            "position": i,
            "name": en_card(meta, slug)["card_title"],
            "url": f"{SITE}/en/{slug}/",
        }
        for i, slug in enumerate(slugs, 1)
    ]
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "@id": f"{EN_HUB['url']}#webpage",
                "url": EN_HUB["url"],
                "name": "Free 3-Minute Self-Checks (English)",
                "description": EN_HUB["description"],
                "inLanguage": "en-US",
                "isPartOf": {"@id": meta["site"]["website_id"]},
                "about": {"@id": meta["site"]["organization_id"]},
                "publisher": {"@id": meta["site"]["organization_id"]},
                "mainEntity": {
                    "@type": "ItemList",
                    "@id": f"{EN_HUB['url']}#itemlist",
                    "numberOfItems": len(items),
                    "itemListElement": items,
                },
                "dateModified": meta["updated_at"],
            },
            {
                "@type": "BreadcrumbList",
                "@id": f"{EN_HUB['url']}#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "다정한 하루 (Korean)", "item": SITE + "/"},
                    {"@type": "ListItem", "position": 2, "name": "English self-checks", "item": EN_HUB["url"]},
                ],
            },
        ],
    }


# ────────────────────────────── head geo block ──────────────────────────────
def hreflang_links(slug: str, meta: dict) -> str:
    ko = f"{SITE}/{slug}/"
    en = f"{SITE}/en/{slug}/"
    return "\n".join([
        f'<link rel="alternate" hreflang="ko-KR" href="{ko}" />',
        f'<link rel="alternate" hreflang="en-US" href="{en}" />',
        f'<link rel="alternate" hreflang="x-default" href="{ko}" />',
    ])


def og_url_meta(info: dict) -> str:
    return f'<meta property="og:url" content="{esc(info["canonical"])}" />'


def head_block(kind: str, slug, meta: dict, info: dict, extra: dict | None = None) -> str:
    parts = [HEAD_START]
    has_og_url = bool(re.search(r'<meta\s+property="og:url"', info["html"]))

    if kind == "home":
        obj = {
            "@context": "https://schema.org",
            "@graph": [website_node(meta), organization_node(meta), person_node(meta)],
        }
        parts.append(f'<script type="application/ld+json" id="geo-site-graph">{jld(obj)}</script>')
    elif kind == "tool":
        if meta["tools"][slug].get("en_slug"):
            parts.append(hreflang_links(slug, meta))
        if not has_og_url:
            parts.append(og_url_meta(info))
        parts.append(GEO_STYLE)
        if 'id="ld-medical-webpage"' not in info["html"]:
            parts.append(f'<script type="application/ld+json" id="geo-medical-webpage">{jld(tool_ld(slug, meta, info))}</script>')
    elif kind == "guide":
        if not has_og_url:
            parts.append(og_url_meta(info))
        parts.append(f'<script type="application/ld+json" id="geo-medical-webpage">{jld(guide_ld(slug, meta, info))}</script>')
    elif kind == "en":
        parts.append(hreflang_links(slug, meta))
        if not has_og_url:
            parts.append(og_url_meta(info))
        parts.append(GUMROAD_FLAG_STYLE)
        parts.append(f'<script type="application/ld+json" id="geo-medical-webpage">{jld(en_ld(slug, meta, info))}</script>')
    elif kind == "guides-hub":
        if not has_og_url:
            parts.append(og_url_meta(info))
        guide_infos = extra["guide_infos"] if extra else {}
        parts.append(f'<script type="application/ld+json" id="geo-collection-page">{jld(guides_hub_ld(meta, info, guide_infos))}</script>')
    elif kind == "page":
        if not has_og_url:
            parts.append(og_url_meta(info))
        parts.append(f'<script type="application/ld+json" id="geo-webpage">{jld(simple_page_ld(slug, meta, info))}</script>')
    elif kind == "en-hub":
        parts.append(f'<script type="application/ld+json" id="geo-collection-page">{jld(en_hub_ld(meta))}</script>')
    else:
        return ""

    parts.append(HEAD_END)
    return "\n".join(parts)


HEAD_BLOCK_RE = re.compile(r"<!-- geo:start.*?<!-- geo:end -->", re.S)


def strip_head_block(html_text: str) -> str:
    """기존 geo 블록을 뺀 HTML(og:url 누락 판정 등은 블록 밖의 원래 머리글만 본다)."""
    return re.sub(r"\n?<!-- geo:start.*?<!-- geo:end -->\n?", "\n", html_text, flags=re.S)


def apply_head_block(html_text: str, block: str) -> str:
    if not block:
        return html_text
    # 이미 geo 블록이 있으면 그 자리에서 내용만 교체한다 — 매번 지웠다가 </head> 직전에 다시 넣으면
    # build_ia.py 가 뒤에 넣은 ia-style 뒤로 블록이 밀려(hip-oa 등) 불필요한 배치 diff 가 생긴다.
    if HEAD_BLOCK_RE.search(html_text):
        return HEAD_BLOCK_RE.sub(lambda _: block, html_text, count=1)
    if "</head>" not in html_text:
        raise SystemExit("</head>를 찾지 못했습니다.")
    return html_text.replace("</head>", block + "\n</head>", 1)


# ────────────────────────────── BLUF (도구 19종) ──────────────────────────────
def find_hero_end(s: str) -> tuple[int, int] | None:
    """첫 <section class="hero"...> 블록의 시작·끝(닫는 태그 다음 위치) 인덱스."""
    m = re.search(r'<section class="hero"', s)
    if not m:
        return None
    i = m.start()
    depth = 0
    for t in re.finditer(r"<(/?)section\b[^>]*>", s[i:]):
        if t.group(1):
            depth -= 1
        else:
            depth += 1
        if depth == 0:
            return i, i + t.end()
    return None


def bluf_block(slug: str, meta: dict, wrap: bool = False) -> str:
    t = meta["tools"][slug]
    if t.get("last_reviewed"):
        kicker = f"3줄 요약 · 최종 검수 {t['last_reviewed']} · 현직 물리치료사 검수"
    else:
        kicker = f"3줄 요약 · 최종 수정 {t['date_modified']} · 현직 물리치료사 검수"
    pts = t.get("bluf_points") or []
    if pts:
        # 가독성 A안: 진짜 3불릿(각 ≤55자). bluf_points 가 있으면 기존 장문 bluf 대신 노출한다.
        lis = "".join(f"<li>{esc(x)}</li>" for x in pts)
        summary = f'    <ul class="geo-bluf-list">{lis}</ul>'
    else:
        summary = f'    <p>{t["bluf"]}</p>'
    lines = [
        f'  <section class="geo-bluf" aria-label="3줄 요약">',
        f'    <p class="geo-bluf-kicker">{esc(kicker)}</p>',
        summary,
    ]
    if t.get("en_slug"):
        en_url = f"/en/{t['en_slug']}/"
        lines.append(
            f'    <p class="geo-bluf-lang"><a href="{en_url}" hreflang="en-US" lang="en-US">Read this self-check in English →</a></p>'
        )
    lines.append("  </section>")
    body = "\n".join(lines)
    if wrap:  # 넓은 레이아웃(틸 계열): wrap 으로 감싸 가운데 정렬 (마커 안에 포함해 재실행 시 함께 제거)
        body = '  <div class="wrap">\n' + body.replace("\n", "\n  ") + "\n  </div>"
    return f"  {BLUF_START}\n" + body + f"\n  {BLUF_END}"


def apply_bluf(html_text: str, slug: str, meta: dict) -> str:
    # 기존 블록(감싸는 wrap 포함) 제거 — 블록 밖에는 히어로의 </section>\n\n 와 다음 내용만 남는다
    s = re.sub(r"\n?\s*<!-- GEO:BLUF-START.*?<!-- GEO:BLUF-END -->\n?", "\n\n", html_text, flags=re.S)
    # 템플릿에 하드코딩돼 있던 둘째 "3줄 요약" 블록(마커 없음) 제거 — GEO:BLUF 1개만 노출(가독성 A안)
    s = re.sub(r"\n?[ \t]*<!-- BLUF 3줄 요약 -->\s*<section class=\"geo-bluf\".*?</section>\n?", "\n\n", s, flags=re.S)
    s = re.sub(r"\n{3,}", "\n\n", s)
    span = find_hero_end(s)
    if not span:
        raise SystemExit(f"{slug}: <section class=\"hero\">를 찾지 못했습니다.")
    start, end = span
    hero = s[start:end]
    block = bluf_block(slug, meta, wrap=('<div class="wrap">' in hero))
    return s[:end] + "\n\n" + block + "\n" + s[end:]


# ────────────────────────────── 답변 캡슐 (G1) ──────────────────────────────
HEADING_TAG_RE = re.compile(r"<(h2|h3)\b[^>]*>(.*?)</\1>", re.S)


def answer_block_block(text: str) -> str:
    """해설 소제목 직후에 넣는 자기완결 답변 캡슐(40~80어절). 문안은 geo-meta.json 발췌·압축본."""
    return (
        f"  {ANS_START}\n"
        f'  <div class="geo-answer" role="note">\n'
        f"    <p>{text}</p>\n"
        f"  </div>\n"
        f"  {ANS_END}"
    )


def strip_ans_blocks(html_text: str) -> str:
    """기존 답변 캡슐(마커 포함)을 모두 걷어낸다 — 재실행해도 같은 결과(멱등)."""
    return re.sub(r"\n?[ \t]*<!-- GEO:ANS-START.*?<!-- GEO:ANS-END -->[ \t]*\n?", "\n", html_text, flags=re.S)


def find_heading_hits(s: str, needle: str) -> list[tuple[int, int]]:
    """h2/h3 요소 텍스트에 needle(공백 정규화)을 포함하는 제목의 (시작, 끝) 인덱스 목록."""
    n = re.sub(r"\s+", " ", strip_tags(needle)).strip()
    hits = []
    for m in HEADING_TAG_RE.finditer(s):
        if n in re.sub(r"\s+", " ", strip_tags(m.group(2))).strip():
            hits.append((m.start(), m.end()))
    return hits


def apply_answer_blocks(html_text: str, slug: str, meta: dict) -> str:
    """tools.<slug>.answer_blocks 를 각 소제목 직후에 주입. heading 이 페이지에 정확히 1번 매칭돼야 한다."""
    blocks = meta["tools"][slug].get("answer_blocks") or []
    s = strip_ans_blocks(html_text)
    if not blocks:
        return s
    # 가독성 A안: answer_blocks 가 본문(.ans·운동 단계)과 같은 내용을 두 번 노출하는 페이지는 주입 생략
    # (data 는 보존, tools.<slug>.answer_blocks_inject=false 로 끈다)
    if meta["tools"][slug].get("answer_blocks_inject", True) is False:
        return s
    inserts = []
    for b in blocks:
        needle = b.get("heading", "")
        text = (b.get("text") or "").strip()
        if not needle or not text:
            raise SystemExit(f"{slug}: answer_blocks heading/text 비어 있음")
        if "<" in text or ">" in text:
            raise SystemExit(f"{slug}: answer_blocks text에 HTML 태그 문자 금지 — {needle!r}")
        hits = find_heading_hits(s, needle)
        if len(hits) != 1:
            raise SystemExit(f"{slug}: answer_blocks heading 매칭 {len(hits)}건(정확히 1건이어야 함) — {needle!r}")
        inserts.append((hits[0][1], answer_block_block(text)))
    # 뒤에서부터 끼워 넣어 앞쪽 인덱스가 밀리지 않게 한다
    for end, block in sorted(inserts, key=lambda x: -x[0]):
        s = s[:end] + "\n" + block + s[end:]
    return s


# ────────────────────────────── Gumroad CTA 플래그 ──────────────────────────────
def apply_gumroad_flag(html_text: str, live: bool) -> str:
    """영문 페이지의 깨진 Gumroad CTA(링크·가격 안내)에 숨김 플래그 부여. 삭제·href 변경 없음."""
    val = "live" if live else "hidden"
    s = html_text

    def tag_flag(m):
        tag = m.group(0)
        if re.search(r'\sdata-geo-gumroad-cta="[^"]*"', tag):
            return re.sub(r'(\sdata-geo-gumroad-cta=")[^"]*(")', lambda x: x.group(1) + val + x.group(2), tag)
        return tag[:-1] + f' data-geo-gumroad-cta="{val}">'

    s = re.sub(r'<a\b[^>]*href="https://gentleday\.gumroad\.com/[^"]*"[^>]*>', tag_flag, s)
    s = re.sub(r'<p\b[^>]*class="offer-meta"[^>]*>', tag_flag, s)
    s = re.sub(r'<div\b[^>]*class="offer-cta"[^>]*>', tag_flag, s)
    return s


# ────────────────────────────── /en/ 허브 ──────────────────────────────
def build_en_hub(meta: dict) -> str:
    cards = []
    for slug in EN_PAIRS:
        e = en_card(meta, slug)
        cards.append(
            f'      <li class="card">\n'
            f'        <h3><a href="/en/{slug}/">{esc(e["card_title"])}</a></h3>\n'
            f'        <p>{esc(e["card_desc"])}</p>\n'
            f'        <div class="card-foot"><a href="/en/{slug}/">Start the self-check →</a>'
            f'<a class="ko" href="/{slug}/" hreflang="ko-KR" lang="ko-KR">한국어로 보기</a></div>\n'
            f'      </li>'
        )
    cards_html = "\n".join(cards)
    info = {"html": "", "title": EN_HUB["title"], "description": EN_HUB["description"], "canonical": EN_HUB["url"], "h1": ""}
    block = head_block("en-hub", None, meta, info)
    return f"""<!DOCTYPE html>
<html lang="en-US">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(EN_HUB["title"])}</title>
<meta name="description" content="{esc(EN_HUB["description"])}">
<meta name="robots" content="index,follow">
<meta name="author" content="Gentle Day (BodyCheckNote) · Licensed physical therapist">
<meta name="theme-color" content="#155851">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(EN_HUB["title"])}">
<meta property="og:description" content="{esc(EN_HUB["description"])}">
<meta property="og:locale" content="en_US">
<meta property="og:url" content="{EN_HUB["url"]}">
<meta property="og:site_name" content="Gentle Day · BodyCheckNote">
<link rel="canonical" href="{EN_HUB["url"]}">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<meta name="google-adsense-account" content="ca-pub-7978295697158447">
<!-- Google AdSense -->
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-7978295697158447" crossorigin="anonymous"></script>
{EN_HUB_STYLE}
{block}
</head>
<body>
<header class="site-head">
  <div class="wrap">
    <div class="head-row">
      <a class="brand" href="/en/"><b>Gentle Day</b><span>BodyCheckNote · English self-checks</span></a>
      <nav class="head-links" aria-label="Site navigation">
        <a href="/">다정한 하루 (Korean home)</a>
        <a href="/directory/">All tools</a>
        <a href="/disclaimer/">Disclaimer</a>
      </nav>
    </div>
  </div>
</header>

<main>
  <div class="wrap">
    <section class="hero">
      <span class="eyebrow">ENGLISH · FREE · 3 MINUTES</span>
      <h1>Free 3-Minute Self-Checks</h1>
      <p class="lead">{num_word(len(EN_PAIRS))} short, plain-English self-checks from <b>Gentle Day (BodyCheckNote)</b>. Each one screens safety red flags first, asks 5 questions, and shows one gentle starter exercise you can preview today.</p>
      <ul class="badges">
        <li>Reviewed by a licensed physical therapist</li>
        <li>No login · no install · nothing sent to a server</li>
        <li>Educational only — not a diagnosis</li>
      </ul>
      <p class="lang-note">Looking for the full Korean library of 19 self-checks and 9 health guides? <a href="/" hreflang="ko-KR" lang="ko-KR">Go to 다정한 하루 (Korean home) →</a></p>
    </section>

    <section aria-labelledby="checks-heading">
      <h2 id="checks-heading">Choose your self-check</h2>
      <p class="sec-lead">Each self-check takes about 3 minutes and works on a phone. Results are educational reference points, not a medical diagnosis.</p>
      <ul class="cards">
{cards_html}
      </ul>
    </section>

    <section class="note" aria-labelledby="about-heading">
      <h2 id="about-heading">About Gentle Day (BodyCheckNote)</h2>
      <p>Gentle Day is the English-language branch of <b>다정한 하루 (BodyCheckNote)</b>, a patient-education project written by a licensed physical therapist in Korea who works with musculoskeletal pain and rehabilitation. The name is kept private on purpose — trust is meant to come from the content and its references, not from a personal name.</p>
      <p><b>What these pages do not do:</b></p>
      <ul>
        <li>They do not diagnose a condition or prescribe medication, injections, or surgery.</li>
        <li>They do not replace an in-person exam. If a red flag applies, see a clinician first.</li>
        <li>They do not promise a cure. Recovery speed differs from person to person.</li>
      </ul>
      <p style="margin-top:10px">For educational purposes only; not a substitute for professional medical diagnosis or treatment. Read the full <a href="/disclaimer/">medical disclaimer</a> and <a href="/privacy/">privacy policy</a>.</p>
    </section>
  </div>
</main>

<footer class="site-foot">
  <div class="wrap">
    <nav class="foot-links" aria-label="Footer navigation">
      <a href="/">다정한 하루 (Korean home)</a>
      <a href="/directory/">All Korean tools</a>
      <a href="/guides/">Korean guides</a>
      <a href="/about/">About</a>
      <a href="/disclaimer/">Disclaimer</a>
      <a href="/privacy/">Privacy</a>
      <a href="/contact/">Contact</a>
    </nav>
    <p>&copy; 2026 Gentle Day (BodyCheckNote) &middot; @BodyCheckNote &middot; Patient education reviewed by a licensed physical therapist.</p>
    <p>Educational only; not a substitute for medical diagnosis or treatment.</p>
  </div>
</footer>
</body>
</html>
"""


# ────────────────────────────── sitemap ──────────────────────────────
def patch_sitemap(s: str, meta: dict) -> str:
    if f"<loc>{EN_HUB['url']}</loc>" in s:
        return s
    entry = (
        f'  <url><loc>{EN_HUB["url"]}</loc><lastmod>{meta["updated_at"]}</lastmod>'
        f'<changefreq>weekly</changefreq><priority>0.8</priority></url>\n'
    )
    # 영문 도구 첫 항목 앞에 넣는다(없으면 홈 뒤).
    anchor = re.search(rf'  <url><loc>{re.escape(SITE)}/en/[^<]+</loc>.*?</url>\n', s, re.S)
    if not anchor:
        anchor = re.search(rf'  <url><loc>{re.escape(SITE)}/</loc>.*?</url>\n', s, re.S)
    if not anchor:
        raise SystemExit("sitemap.xml 삽입 위치를 찾지 못했습니다.")
    return s[: anchor.start()] + entry + s[anchor.start():]


# ────────────────────────────── 검증 ──────────────────────────────
def collect_types(obj, out):
    if isinstance(obj, dict):
        if "@type" in obj:
            t = obj["@type"]
            if isinstance(t, str):
                out.append(t)
            elif isinstance(t, list):
                out.extend([x for x in t if isinstance(x, str)])
        for v in obj.values():
            collect_types(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect_types(v, out)


def validate(site: Path, meta: dict) -> dict:
    pages = [p for p in site.rglob("index.html") if ".git" not in p.parts]
    n_scripts = n_ok = n_fail = 0
    deprecated = []
    defined = {}   # @id -> file
    dup_ids = []
    refs = []
    date_errors = []
    last_reviewed_count = 0
    hreflang_map = {}
    for p in sorted(pages):
        rel = p.relative_to(site).as_posix()
        s = p.read_text(encoding="utf-8")
        links = re.findall(r'<link\s+rel="alternate"\s+hreflang="([^"]+)"\s+href="([^"]+)"', s)
        if links:
            hreflang_map[rel] = links
        for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', s, re.S):
            n_scripts += 1
            try:
                obj = json.loads(m.group(1))
            except Exception as e:
                n_fail += 1
                print(f"  [JSON FAIL] {rel}: {e}")
                continue
            n_ok += 1
            types = []
            collect_types(obj, types)
            for t in types:
                if t in ("FAQPage", "HowTo"):
                    deprecated.append((rel, t))
            # 정의 노드(@id + @type) 중복 검사
            def walk(o):
                if isinstance(o, dict):
                    if "@id" in o and "@type" in o:
                        i = o["@id"]
                        if i in defined and defined[i] != rel:
                            dup_ids.append((i, defined[i], rel))
                        elif i in defined and defined[i] == rel:
                            dup_ids.append((i, rel, rel))
                        else:
                            defined[i] = rel
                    if "@id" in o and "@type" not in o:
                        refs.append((o["@id"], rel))
                    if "lastReviewed" in o:
                        v = o["lastReviewed"]
                        if not (isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)):
                            date_errors.append((rel, "lastReviewed", v))
                    if "dateModified" in o:
                        v = o["dateModified"]
                        if not (isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)):
                            date_errors.append((rel, "dateModified", v))
                    for x in o.values():
                        walk(x)
                elif isinstance(o, list):
                    for x in o:
                        walk(x)
            walk(obj)
            txt = m.group(1)
            last_reviewed_count += txt.count('"lastReviewed"')
    unresolved = sorted({i for i, _ in refs if i not in defined})
    # hreflang 검증: 상호 일치 — geo-meta.json en 항목이 있는 짝만 검사(없는 영문 페이지는 pending 으로 보고)
    pair_status = {}
    for slug in EN_PAIRS:
        if slug not in meta["en"]:
            continue
        ko = f"{slug}/index.html"
        en = f"en/{slug}/index.html"
        ko_links = hreflang_map.get(ko, [])
        en_links = hreflang_map.get(en, [])
        want = {
            ("ko-KR", f"{SITE}/{slug}/"),
            ("en-US", f"{SITE}/en/{slug}/"),
            ("x-default", f"{SITE}/{slug}/"),
        }
        pair_status[slug] = (set(ko_links) == want and set(en_links) == want)
    stray_hreflang = sorted(set(hreflang_map) - {f"{s}/index.html" for s in EN_PAIRS} - {f"en/{s}/index.html" for s in EN_PAIRS})
    stats = {
        "pages": len(pages),
        "scripts": n_scripts,
        "ok": n_ok,
        "fail": n_fail,
        "deprecated": deprecated,
        "dup_ids": dup_ids,
        "unresolved_refs": unresolved,
        "date_errors": date_errors,
        "lastReviewed": last_reviewed_count,
        "hreflang_pairs": pair_status,
        "hreflang_pending": [s for s in EN_PAIRS if s not in meta["en"]],
        "stray_hreflang": stray_hreflang,
        "defined_ids": len(defined),
    }
    return stats


def print_validation(st: dict):
    pairs_ok = sum(1 for v in st["hreflang_pairs"].values() if v)
    print(
        f"[validate] pages={st['pages']} jsonld={st['ok']}/{st['scripts']} (fail={st['fail']}) "
        f"deprecated(FAQPage/HowTo)={len(st['deprecated'])} dup_ids={len(st['dup_ids'])} "
        f"unresolved_refs={len(st['unresolved_refs'])} date_errors={len(st['date_errors'])} "
        f"lastReviewed={st['lastReviewed']} hreflang_pairs={pairs_ok}/{len(st['hreflang_pairs'])}"
    )
    for k in ("deprecated", "dup_ids", "unresolved_refs", "date_errors"):
        if st[k]:
            print("  ", k, st[k][:5])
    bad = [s for s, ok in st["hreflang_pairs"].items() if not ok]
    if bad:
        print("   hreflang pair mismatch:", bad)
    if st.get("hreflang_pending"):
        print(f"   hreflang pending(geo-meta.json en 미등재): {', '.join(st['hreflang_pending'])}")
    if st["stray_hreflang"]:
        print("   stray hreflang:", st["stray_hreflang"])


# ────────────────────────────── main ──────────────────────────────
def set_reviewed(site: Path, meta: dict, kind: str, slug: str, date: str) -> None:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise SystemExit("날짜는 YYYY-MM-DD 형식이어야 합니다.")
    key = {"tool": "tools", "guide": "guides", "en": "en"}.get(kind)
    if not key or slug not in meta[key]:
        raise SystemExit(f"알 수 없는 대상: {kind}:{slug}")
    meta[key][slug]["last_reviewed"] = date
    mp = site / "data" / "geo-meta.json"
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[set-reviewed] {kind}:{slug} last_reviewed={date} — {mp}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--check", action="store_true", help="파일을 쓰지 않고 바뀔 내용만 확인")
    ap.add_argument("--set-reviewed", nargs=2, metavar=("KIND:SLUG", "YYYY-MM-DD"),
                    help="실제 검토가 있었던 페이지만 검수일 갱신 (tool|guide|en):slug")
    args = ap.parse_args()
    site = Path(args.site).resolve()
    meta_path = site / "data" / "geo-meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    if args.set_reviewed:
        kind, slug = args.set_reviewed[0].split(":", 1)
        set_reviewed(site, meta, kind, slug, args.set_reviewed[1])
        return

    # EN_PAIRS 와 실제 라이브 en/ 폴더 정합성 점검(누락 슬러그는 실패, 미등재 영문 페이지는 경고)
    en_missing = [s for s in EN_PAIRS if not (site / "en" / s / "index.html").exists()]
    if en_missing:
        raise SystemExit(f"EN_PAIRS 중 라이브 en/<slug>/index.html 이 없는 슬러그: {en_missing}")
    en_dir = site / "en"
    en_extra = sorted(p.name for p in en_dir.iterdir() if p.is_dir() and p.name not in EN_PAIRS) if en_dir.is_dir() else []
    if en_extra:
        print(f"[build_geo] 경고: en/ 에 있으나 EN_PAIRS 에 없는 영문 페이지(허브·hreflang 누락): {en_extra}")

    pages = all_pages(site, meta)
    guide_infos = {}
    for _, rel, kind, slug in pages:
        if kind == "guide":
            guide_infos[slug] = page_info(site / rel)

    changed = []
    changed_urls = []
    print(f"[build_geo] site={site} pages={len(pages)} updated_at={meta['updated_at']}")

    for _, rel, kind, slug in pages:
        path = site / rel
        orig = path.read_text(encoding="utf-8") if path.exists() else ""
        info = page_info(path) if path.exists() else {"html": "", "title": "", "description": "", "canonical": "", "h1": ""}
        new = orig
        if kind == "en-hub":
            new = build_en_hub(meta)  # 자체적으로 geo 블록 포함
        else:
            # og:url 누락 판정은 기존 geo 블록을 뺀 원래 머리글 기준(재실행 시에도 같은 결과)
            head_info = dict(info, html=strip_head_block(info["html"]))
            new = apply_head_block(new, head_block(kind, slug, meta, head_info, {"guide_infos": guide_infos}))
            if kind == "tool":
                new = apply_bluf(new, slug, meta)
                new = apply_answer_blocks(new, slug, meta)
            elif kind == "en":
                new = apply_gumroad_flag(new, bool(meta["en"][slug].get("gumroad_live")))
        if new != orig:
            changed.append(rel)
            canon = info["canonical"] or (EN_HUB["url"] if kind == "en-hub" else "")
            if canon:
                changed_urls.append(canon)
            if not args.check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(new, encoding="utf-8")

    # sitemap
    sp = site / "sitemap.xml"
    so = sp.read_text(encoding="utf-8")
    sn = patch_sitemap(so, meta)
    if sn != so:
        changed.append("sitemap.xml")
        changed_urls.append(f"{SITE}/sitemap.xml")
        if not args.check:
            sp.write_text(sn, encoding="utf-8")

    # IndexNow 변경 URL 목록(쓰기 모드에서만, 변경이 있을 때만 갱신)
    if not args.check and changed_urls:
        (site / ".indexnow-urls.txt").write_text("\n".join(dict.fromkeys(changed_urls)) + "\n", encoding="utf-8")

    print(f"[build_geo] changed({len(changed)}): {', '.join(changed) if changed else 'none'}")
    if args.check and changed:
        print("(--check: 파일 미변경)")

    st = validate(site, meta)
    print_validation(st)
    if args.check:
        if changed:
            sys.exit(1) if False else None  # --check는 종료코드 0 유지(정보 출력용)
    if st["fail"] or st["deprecated"] or st["dup_ids"] or st["unresolved_refs"] or st["date_errors"]:
        raise SystemExit("검증 실패 — 위 오류를 확인하세요.")


if __name__ == "__main__":
    main()
