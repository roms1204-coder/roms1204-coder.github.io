#!/usr/bin/env python3
"""build_ia.py — bodychecknote.com 정보구조(IA) 일괄 생성 스크립트

한 번 실행하면 아래를 모두 재생성/갱신한다(반복 실행해도 중복·손상 없음).
  1. /directory/index.html  — 전체 자가체크 도구 부위별 디렉토리 (정적 HTML + 검색·증상 성격 필터)
                              CollectionPage / ItemList / BreadcrumbList JSON-LD 포함
  2. 도구 페이지 18종(한글) — breadcrumb(가시 + BreadcrumbList JSON-LD),
                              「같은 부위 다른 자가체크」 3개 상호링크, 푸터 /directory/ 링크 1개
  3. 메인·가이드·정책 페이지 — 푸터에 /directory/ 링크 1개 추가 (기존 링크는 그대로 유지)
  4. sitemap.xml            — /directory/ 등록 (priority 0.7)

원천 데이터: catalog.json(live만) + index.html 의 fallback-data JSON(region/natures/tag/h3/sym/ord).
손대지 않는 것: 도구 본문·deep-guide·그로블/쿠팡 링크·애드센스 스크립트·/en/ 페이지·메인 푸터의 도구 18링크.

사용: python3 scripts/build_ia.py [--site PATH] [--date YYYY-MM-DD]
      --date 를 생략하면 KST 오늘 날짜. 이미 더 늦은 날짜가 directory/index.html·sitemap.xml 에
      적혀 있으면 과거로 덮어쓰지 않고 그 날짜를 유지한다(날짜 회귀 방지).
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SITE_URL = "https://bodychecknote.com"
KST = timezone(timedelta(hours=9))
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def kst_today() -> str:
    """KST(Asia/Seoul) 오늘 날짜 YYYY-MM-DD — --date 미지정 시 기본값."""
    return datetime.now(KST).date().isoformat()


def current_directory_date(site: Path) -> str | None:
    """라이브 directory/index.html·sitemap.xml 이 이미 찍고 있는 최신 날짜(과거 덮어쓰기 방지용)."""
    found = []
    dpath = site / "directory" / "index.html"
    if dpath.exists():
        t = dpath.read_text(encoding="utf-8")
        found += re.findall(r"최종 업데이트 (\d{4}-\d{2}-\d{2})", t)
        found += re.findall(r"최종 검토 (\d{4}-\d{2}-\d{2})", t)
    sp = site / "sitemap.xml"
    if sp.exists():
        m = re.search(
            r"<loc>" + re.escape(SITE_URL + "/directory/") + r"</loc><lastmod>(\d{4}-\d{2}-\d{2})</lastmod>",
            sp.read_text(encoding="utf-8"),
        )
        if m:
            found.append(m.group(1))
    return max(found) if found else None

REGIONS = [
    ("neck", "목·어깨", "목·어깨의 뻐근함, 팔 저림, 굳은 어깨를 다루는 자가체크입니다."),
    ("arm", "팔꿈치·손목·손", "엄지 쪽 손목, 손가락 걸림, 손 저림, 손가락 마디·엄지 뿌리 관절염, 팔꿈치 통증을 다룹니다."),
    ("back-hip", "허리·엉덩이", "허리 통증과 디스크 수술 후 회복, 허벅지 뒤 햄스트링 손상을 모았습니다."),
    ("knee", "무릎", "계단·보행 시 무릎 통증과 무릎 수술 후 12주 회복을 모았습니다."),
    ("foot", "발목·발", "발바닥·뒤꿈치·아킬레스·발목 불안정을 다룹니다."),
    ("face", "안면·눈", "이마 주름·눈가 주름, 턱관절 장애처럼 얼굴과 눈 둘레 고민을 다루는 자가체크입니다."),
    ("other", "그 외 부위", "섬유근육통처럼 온몸이 아프고 늘 피곤한 전신·내장기 관련 자가체크입니다."),
]
REGION_LABEL = {k: label for k, label, _ in REGIONS}
REGION_LABEL["postop"] = "수술 후 재활"
NATURES = [("nerve", "저림·신경"), ("pain", "움직일 때 통증·근육"), ("postop", "수술 후 재활")]
NATURE_LABEL = dict(NATURES)

# 같은 부위 도구가 3개뿐인 부위(자신 제외 2개)에서 3번째 상호링크로만 채우는 인접 도구.
# 카드에는 해당 도구의 실제 부위 라벨을 함께 표시한다.
RELATED_EXTRA = {
    "rcrsp": ["cts"],
    "neck": ["cts"],
    "frozen-shoulder": ["cts"],
    "cnslbp": ["koa"],
    "lumbar-discectomy": ["tkr"],
    "hamstring": ["aclr"],
    "forehead-lines": ["neck", "cervical-radiculopathy", "frozen-shoulder"],
    "tmd": ["neck", "cervical-radiculopathy", "frozen-shoulder"],
    "fibromyalgia": ["cnslbp", "tmd", "neck"],
}

GUIDES = [
    ("wrist-check", "엄지 쪽 손목 통증 — 드퀘르벵 건초염"),
    ("trigger-finger", "손가락이 딸깍 — 방아쇠수지"),
    ("pttd", "발 안쪽 통증 — 후경골근 건기능장애"),
    ("cnslbp", "3개월 넘은 허리 통증 — 비특이적 요통"),
    ("rcrsp", "팔 들 때 찌릿한 어깨 — 회전근개 통증"),
    ("koa", "계단에서 시큰한 무릎 — 골관절염"),
    ("neck", "목이 뻐근하고 돌리기 힘들 때 — 경부통"),
    ("tkr", "무릎 인공관절 수술 후 12주"),
    ("tennis-elbow", "물건만 쥐어도 아픈 팔꿈치 — 테니스 엘보"),
]

IA_STYLE = """<style id="ia-style">
/* IA: breadcrumb + 같은 부위 다른 자가체크 (build_ia.py) */
.ia-crumbs{margin:0;line-height:1.5}
.ia-crumbs ol{list-style:none;display:flex;flex-wrap:wrap;align-items:center;gap:2px 8px;margin:0;padding:12px 0 2px;font-size:13px;color:#5E6B65;word-break:keep-all}
.ia-crumbs li{display:inline-flex;align-items:center;gap:8px;margin:0}
.ia-crumbs li+li::before{content:"\\203A";color:#B8B2A4;font-weight:700}
.ia-crumbs a{color:#155851;text-decoration:none;font-weight:700}
.ia-crumbs a:hover{text-decoration:underline}
.ia-crumbs [aria-current]{color:#4E5F58;font-weight:700}
.ia-same{padding:4px 0 8px;word-break:keep-all}
.ia-same h2{font-size:clamp(17px,3.6vw,20px);letter-spacing:-.03em;margin:20px 0 4px;color:#1E2B27;line-height:1.35}
.ia-same .ia-lead{margin:0 0 10px;font-size:13px;color:#5E6B65}
.ia-same-grid{display:grid;gap:8px;grid-template-columns:1fr;margin:0 0 10px}
@media(min-width:640px){.ia-same-grid{grid-template-columns:1fr 1fr}}
.ia-same-grid a{display:block;text-decoration:none;background:#FFFFFF;border:1px solid #E8E0D2;border-radius:13px;padding:13px 14px;transition:border-color .2s ease}
.ia-same-grid a:hover{border-color:#8FB3A2}
.ia-same-grid b{display:block;font-size:15px;font-weight:800;color:#155851;letter-spacing:-.02em;line-height:1.45}
.ia-same-grid span{display:block;font-size:13px;color:#5E6B65;margin-top:3px;line-height:1.5}
.ia-same-more{display:inline-flex;align-items:center;min-height:36px;font-size:14px;font-weight:800;color:#155851;text-decoration:none}
.ia-same-more:hover{text-decoration:underline}
</style>"""

DIR_STYLE = """<style id="dir-style">
.dirwrap{width:min(100% - 32px,760px);margin-inline:auto}
.dir-hero{padding:clamp(22px,5vw,44px) 0 4px}
.dir-hero h1{margin:14px 0 0;font-size:clamp(24px,6vw,34px);font-weight:900;letter-spacing:-.045em}
.dir-hero .lead{margin-top:12px;font-size:clamp(14.5px,3.8vw,16px);color:var(--ink-soft);max-width:none}
.howto{margin:16px 0 12px;padding:14px 16px;border-radius:14px;border:1px solid #CFE1D9;background:var(--teal-wash)}
.howto b{display:block;font-size:13px;font-weight:800;color:var(--teal);margin-bottom:4px}
.howto ul{margin:0;padding-left:18px;font-size:13.4px;color:var(--ink-soft);line-height:1.7}
.howto li{margin:2px 0}
.dir-meta{margin:10px 0 12px;font-size:12.4px;color:var(--ink-mute)}
.searchbox{display:flex;align-items:center;gap:8px;background:#fff;border:1px solid var(--line-strong);border-radius:14px;padding:0 12px;height:48px;margin:12px 0 10px}
.searchbox input{border:0;outline:0;flex:1;min-width:0;font-size:15px;background:transparent;font-family:inherit;color:var(--ink)}
.searchbox input::placeholder{color:var(--ink-mute)}
.filters{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 4px}
.chip{appearance:none;border:1px solid var(--line-strong);background:#fff;color:var(--ink-soft);border-radius:999px;padding:0 12px;min-height:38px;font-size:12.8px;font-weight:700;cursor:pointer;font-family:inherit}
.chip[aria-pressed="true"]{background:var(--teal);border-color:var(--teal);color:#fff}
.chip .n{font-weight:600;opacity:.78;margin-left:3px}
.jump{display:flex;flex-wrap:wrap;gap:2px 12px;font-size:12.8px;font-weight:700;margin:12px 0 4px;padding:8px 0 6px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.jump a{text-decoration:none;display:inline-flex;align-items:center;min-height:34px}
.jump span{color:var(--ink-mute);font-weight:600;margin-left:3px}
h2.sec{font-size:19px;letter-spacing:-.03em;margin:28px 0 4px;display:flex;align-items:baseline;gap:8px;scroll-margin-top:76px}
h2.sec .cnt{font-size:12.5px;color:var(--teal);font-weight:800}
.sec-lead{font-size:12.8px;color:var(--ink-mute);margin:0 0 8px}
.tcard{display:flex;align-items:center;gap:10px;background:#fff;border:1px solid var(--line);border-radius:14px;padding:12px 12px 12px 14px;margin:8px 0;word-break:keep-all}
.tcard-main{min-width:0;flex:1}
.tcard h3{margin:0;font-size:15.5px;line-height:1.4;letter-spacing:-.02em}
.tcard h3 a{color:var(--ink);text-decoration:none}
.tcard h3 a:hover{color:var(--teal);text-decoration:underline}
.tcard .sym{margin:3px 0 0;font-size:12.6px;color:var(--ink-soft);line-height:1.55}
.tcard .tmeta{margin:4px 0 0;font-size:11.4px;color:var(--ink-mute);line-height:1.6}
.tgo{flex:0 0 auto;font-size:12px;font-weight:800;color:var(--teal);text-decoration:none;border:1px solid #CFE0DA;background:var(--teal-wash);padding:8px 10px;border-radius:10px;white-space:nowrap}
.tag{display:inline-block;font-size:10.6px;font-weight:700;padding:1px 6px;border-radius:6px;margin-right:4px;background:var(--teal-wash);color:var(--teal)}
.tag-nerve{background:#EEF1FA;color:#3B4F9A}
.tag-postop{background:var(--clay-soft);color:var(--clay)}
.ghub{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin:18px 0 4px}
.ghub b{display:block;font-size:13px;margin-bottom:4px}
.ghub p{margin:0;font-size:12.8px;color:var(--ink-soft);line-height:1.8}
.ghub a{font-weight:700}
.hidden{display:none !important}
.empty{background:#fff;border:1px dashed var(--line-strong);border-radius:14px;padding:18px 14px;text-align:center;color:var(--ink-soft);font-size:13.2px;margin:12px 0}
@media(max-width:420px){.tcard{gap:8px;padding:11px 10px 11px 12px}.tgo{padding:7px 8px;font-size:11.6px}.tcard h3{font-size:14.8px}}
</style>"""


def load_items(site: Path):
    """live 도구 목록에 표시용 메타(region/natures/tag/h3/sym/kw/aliases/ord)를 합쳐 ord 순으로 반환."""
    catalog = json.loads((site / "catalog.json").read_text(encoding="utf-8"))
    live = {it["slug"]: it for it in catalog["items"] if it["status"] == "live"}
    index_html = (site / "index.html").read_text(encoding="utf-8")
    fb_raw = re.search(r'<script id="fallback-data" type="application/json">(.*?)</script>', index_html, re.S).group(1)
    fb = {it["slug"]: it for it in json.loads(fb_raw)}
    missing = sorted(set(live) - set(fb))
    if missing:
        raise SystemExit(f"fallback-data에 없는 live 도구: {missing} — index.html의 fallback-data를 먼저 갱신하세요.")
    items = []
    for slug, meta in fb.items():
        if slug not in live:
            continue
        it = dict(meta)
        it["catalog"] = live[slug]
        it.setdefault("title", live[slug]["title_ko"])
        it.setdefault("web_url", live[slug]["web_url"])
        items.append(it)
    items.sort(key=lambda x: x.get("ord", 99))
    return items, index_html


def region_bucket(it):
    r = it.get("region", "other")
    return "back-hip" if r in ("back", "hip") else r


def esc(s):
    return html.escape(s or "", quote=True)


# ────────────────────────────── /directory/ ──────────────────────────────
def card_html(it):
    slug = it["slug"]
    nat_badges = "".join(
        f'<span class="tag tag-{n}">{esc(NATURE_LABEL[n])}</span>' for n in it.get("natures", []) if n in NATURE_LABEL
    )
    q_parts = [
        it.get("tag", ""), it.get("title", ""), it.get("h3", ""), it.get("sym", ""),
        " ".join(it.get("aliases", [])), it.get("kw", ""), REGION_LABEL.get(region_bucket(it), ""),
        " ".join(NATURE_LABEL[n] for n in it.get("natures", []) if n in NATURE_LABEL),
    ]
    q = re.sub(r"\s+", "", " ".join(q_parts).lower())
    return (
        f'      <article class="tcard" data-region="{region_bucket(it)}" data-nature="{" ".join(it.get("natures", []))}" data-q="{esc(q)}">\n'
        f'        <div class="tcard-main">\n'
        f'          <h3><a href="/{slug}/">{esc(it.get("h3", ""))}</a></h3>\n'
        f'          <p class="sym">{esc(it.get("sym", ""))}</p>\n'
        f'          <p class="tmeta">{nat_badges}{esc(it.get("tag", ""))} · {esc(it.get("part", ""))}</p>\n'
        f'        </div>\n'
        f'        <a class="tgo" href="/{slug}/" aria-label="{esc(it.get("tag", ""))} 3분 자가체크로 이동">3분 자가체크 →</a>\n'
        f'      </article>\n'
    )


def build_directory(items, date):
    N = len(items)
    groups = {}
    for it in items:
        groups.setdefault(region_bucket(it), []).append(it)
    postop = [it for it in items if "postop" in it.get("natures", [])]
    order = [k for k, _, _ in REGIONS]

    jump = "".join(
        f'<a href="#{k}">{esc(REGION_LABEL[k])}<span>{len(groups.get(k, []))}</span></a>' for k in order
    )
    if postop:
        jump += f'<a href="#postop">수술 후 재활<span>{len(postop)}</span></a>'

    chips = (
        f'<button class="chip" type="button" data-n="all" aria-pressed="true">증상 성격 전체<span class="n">{N}</span></button>'
        + "".join(
            f'<button class="chip" type="button" data-n="{k}" aria-pressed="false">{esc(lbl)}'
            f'<span class="n">{sum(1 for it in items if k in it.get("natures", []))}</span></button>'
            for k, lbl in NATURES
        )
    )

    sections = []
    for k, label, lead in REGIONS:
        its = groups.get(k, [])
        if not its:
            continue
        sections.append(
            f'  <section class="dsec" data-sec="{k}">\n'
            f'    <h2 class="sec" id="{k}">{esc(label)} <span class="cnt">{len(its)}종</span></h2>\n'
            f'    <p class="sec-lead">{esc(lead)}</p>\n'
            + "".join(card_html(it) for it in its)
            + "  </section>\n"
        )
    if postop:
        sections.append(
            '  <section class="dsec" data-sec="postop">\n'
            f'    <h2 class="sec" id="postop">수술 후 재활 <span class="cnt">{len(postop)}종</span></h2>\n'
            '    <p class="sec-lead">수술 받은 부위가 아닌, 회복 단계별로 찾는 크로스 목록입니다.</p>\n'
            + "".join(card_html(it) for it in postop)
            + "  </section>\n"
        )

    guides_html = " · ".join(f'<a href="/guides/{s}/">{esc(t)}</a>' for s, t in GUIDES)
    title = f"전체 자가체크 도구 {N}종 — 부위별 디렉토리 | 다정한 하루"
    desc = (
        f"현직 물리치료사가 국제 진료지침과 임상 연구를 바탕으로 만든 무료 자가체크 도구 {N}종을 "
        "목·어깨, 팔꿈치·손목·손, 허리·엉덩이, 무릎, 발목·발, 안면·눈, 그 외 부위, 수술 후 재활로 정리한 디렉토리. "
        "부위를 고르거나 증상 성격(저림·신경 / 움직일 때 통증·근육 / 수술 후 재활)과 검색으로 3분 자가체크를 찾으세요."
    )

    ld_collection = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "@id": f"{SITE_URL}/directory/#collection",
        "name": title,
        "description": desc,
        "url": f"{SITE_URL}/directory/",
        "inLanguage": "ko-KR",
        "isPartOf": {"@type": "WebSite", "name": "다정한 하루", "url": f"{SITE_URL}/"},
        "mainEntity": {"@id": f"{SITE_URL}/directory/#itemlist"},
    }
    ld_itemlist = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "@id": f"{SITE_URL}/directory/#itemlist",
        "name": f"전체 자가체크 도구 {N}종",
        "numberOfItems": N,
        "itemListOrder": "https://schema.org/ItemListUnordered",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": i + 1,
                "name": f'{it.get("h3", "")} — {it.get("tag", "")}',
                "url": f'{SITE_URL}/{it["slug"]}/',
            }
            for i, it in enumerate(items)
        ],
    }
    ld_breadcrumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": "전체 도구", "item": f"{SITE_URL}/directory/"},
        ],
    }

    def ld_script(obj, sid):
        return f'<script type="application/ld+json" id="{sid}">{json.dumps(obj, ensure_ascii=False)}</script>'

    footer = footer_common(N, date, current="directory")

    page = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index,follow">
<meta name="author" content="다정한 하루 · 현직 물리치료사">
<meta name="theme-color" content="#155851">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:locale" content="ko_KR">
<meta property="og:url" content="{SITE_URL}/directory/">
<meta property="og:site_name" content="다정한 하루">
<link rel="canonical" href="{SITE_URL}/directory/">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<link rel="stylesheet" href="/assets/doc.css">
<meta name="google-adsense-account" content="ca-pub-7978295697158447">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-7978295697158447" crossorigin="anonymous"></script>
{DIR_STYLE}
{ld_script(ld_collection, "ld-collection")}
{ld_script(ld_itemlist, "ld-itemlist")}
{ld_script(ld_breadcrumb, "ld-breadcrumb")}
</head>
<body>
<header class="site-head">
  <div class="wrap">
    <a class="brand" href="/">
      <span class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v6M12 15v6M8 9h8M8 15h8"/></svg>
      </span>
      <span>다정한 하루<small>물리치료사가 만든 홈케어</small></span>
    </a>
    <nav class="site-nav" aria-label="주요 메뉴"><a href="/">자가체크 도구</a><a href="/directory/" aria-current="page">전체 도구</a><a href="/guides/">건강 가이드</a><a href="/about/">사이트 소개</a><a href="/privacy/">개인정보</a><a href="/disclaimer/">의학적 면책</a><a href="/contact/">문의</a></nav>
  </div>
</header>

<main>
  <div class="dirwrap dir-hero">
    <span class="eyebrow">전체 도구 디렉토리</span>
    <h1>전체 자가체크 도구</h1>
    <p class="lead">현직 물리치료사가 국제 진료지침과 임상 연구를 바탕으로 만든 무료 자가체크 도구 <b>{N}종</b>을 부위별로 정리했습니다. 질환명을 모르더라도 아픈 부위나 증상 성격(저림·신경 / 움직일 때 통증·근육 / 수술 후 재활)으로 찾을 수 있습니다. 각 도구는 5문항·약 3분이며, 결과는 진단이 아니라 병원에 가기 전 자신의 상태를 정리해 두는 참고 자료입니다.</p>
    <div class="howto">
      <b>이 디렉토리 활용법</b>
      <ul>
        <li><b>부위로 찾기</b> — 아래 점프 목차에서 부위를 누르면 해당 부위 도구만 모아 봅니다.</li>
        <li><b>증상 성격으로 좁히기</b> — ‘저림·신경’은 신경 압박·저림, ‘수술 후 재활’은 수술 뒤 회복 단계 도구입니다.</li>
        <li><b>검색</b> — ‘오십견’, ‘ATFL’, ‘아침 첫발’처럼 평소 쓰는 말이나 영문 약어로도 찾을 수 있습니다.</li>
      </ul>
    </div>
    <p class="dir-meta">{N}종 · 최종 업데이트 {date} · 도구 1개당 약 3분 · 로그인·설치 없음</p>
  </div>

  <div class="dirwrap">
    <div class="searchbox"><span aria-hidden="true">🔍</span><input id="q" type="search" inputmode="search" autocomplete="off" enterkeyhint="search" placeholder="검색  예) 무릎, 오십견, ATFL, 아침 첫발" aria-label="도구 검색"></div>
    <div class="filters" role="group" aria-label="증상 성격 필터">{chips}</div>
    <nav class="jump" aria-label="부위별 바로가기">{jump}</nav>

{''.join(sections)}
    <div class="empty hidden" id="empty">조건에 맞는 도구가 없습니다. 필터를 풀거나 다른 검색어로 찾아보세요.</div>

    <div class="ghub">
      <b>건강 가이드 9편 — 왜 아픈지, 무엇이 도움이 되는지</b>
      <p>{guides_html}</p>
      <p style="margin-top:6px"><a href="/guides/">건강 가이드 전체 보기 →</a></p>
    </div>
  </div>
</main>

{footer}
<script>
(function(){{
  var q=document.getElementById('q'), nBtns=[].slice.call(document.querySelectorAll('[data-n]'));
  var state={{q:'',n:'all'}};
  var secs=[].slice.call(document.querySelectorAll('.dsec'));
  function norm(s){{ return (s||'').toLowerCase().replace(/\\s+/g,''); }}
  function apply(){{
    var s=norm(state.q); var shown=0;
    secs.forEach(function(sec){{
      if(sec.dataset.sec==='postop' && state.n!=='all'){{ sec.classList.add('hidden'); return; }}
      var cards=[].slice.call(sec.querySelectorAll('.tcard')); var vis=0;
      cards.forEach(function(c){{
        var okQ=!s||c.dataset.q.indexOf(s)!==-1;
        var okN=state.n==='all'||(' '+c.dataset.nature+' ').indexOf(' '+state.n+' ')!==-1;
        var show=okQ&&okN; c.classList.toggle('hidden',!show); if(show) vis++;
      }});
      sec.classList.toggle('hidden',vis===0); if(vis) shown+=vis;
    }});
    document.getElementById('empty').classList.toggle('hidden',shown>0);
  }}
  nBtns.forEach(function(b){{b.addEventListener('click',function(){{state.n=b.dataset.n; nBtns.forEach(function(x){{x.setAttribute('aria-pressed', String(x===b));}}); apply();}});}});
  q.addEventListener('input',function(){{state.q=q.value; apply();}});
}})();
</script>
</body>
</html>
"""
    out = site_dir = None
    return page


# ────────────────────────────── 공통 푸터(가이드·정책·디렉토리) ──────────────────────────────
def footer_common(N, date, current=None):
    cur = ' aria-current="page"' if current == "directory" else ""
    return f"""<footer class="site-foot">
  <div class="wrap">
    <div class="foot-brand">다정한 하루 <span>· 물리치료사가 정리한 홈케어 정보</span></div>
    <p class="disclaimer">이 사이트의 모든 글과 자가체크는 교육·참고 목적의 정보이며, 의학적 진단이나 처방을 대신하지 않습니다. 증상이 갑자기 심해지거나 붓기·열감·감각 저하·마비·발열이 있으면 글을 읽는 것보다 진료가 먼저입니다. 개인의 상태에 맞는 판단은 담당 의료진과 상의해 주세요.</p>
    <nav class="foot-links" aria-label="바닥글 메뉴"><a href="/">자가체크 도구 {N}종</a><a href="/directory/"{cur}>전체 도구 디렉토리</a><a href="/guides/">건강 가이드</a><a href="/about/">사이트 소개</a><a href="/privacy/">개인정보처리방침</a><a href="/disclaimer/">의학적 면책 고지</a><a href="/contact/">문의·오류 제보</a></nav>
    <p class="foot-meta">© 2026 다정한 하루 · 무단 복제 및 재배포 금지</p>
    <p class="foot-meta">일부 링크는 제휴 활동(쿠팡 파트너스 등)의 일환이며, 구매 시 일정액의 수수료를 제공받습니다. 가격과 조건은 판매처에서 확인해 주세요.</p>
    <p class="foot-meta">최종 검토 {date}</p>
  </div>
</footer>"""


# ────────────────────────────── 도구 페이지 ──────────────────────────────
def related_for(it, items):
    """자신을 제외한 같은 부위 도구(최대 4) + 부족하면 RELATED_EXTRA로 3개까지 보충."""
    slug = it["slug"]
    bucket = region_bucket(it)
    same = [x for x in items if x["slug"] != slug and region_bucket(x) == bucket]
    out = same[:4]
    if len(out) < 3:
        have = {x["slug"] for x in out} | {slug}
        for extra in RELATED_EXTRA.get(slug, []):
            cand = next((x for x in items if x["slug"] == extra), None)
            if cand and extra not in have:
                out.append(cand)
                have.add(extra)
            if len(out) >= 3:
                break
    return bucket, out[:4]


def crumb_html(it, bucket, wrap=False):
    label = REGION_LABEL.get(bucket, "전체 도구")
    inner = (
        '<ol>'
        '<li><a href="/">홈</a></li>'
        '<li><a href="/directory/">전체 도구</a></li>'
        f'<li><a href="/directory/#{bucket}">{esc(label)}</a></li>'
        f'<li aria-current="page">{esc(it.get("tag", ""))}</li>'
        '</ol>'
    )
    if wrap:
        inner = '<div class="wrap">' + inner + '</div>'
    return '<nav class="ia-crumbs" aria-label="현재 위치" data-ia="crumbs">' + inner + '</nav>'


def crumbs_jsonld(it, bucket):
    label = REGION_LABEL.get(bucket, "전체 도구")
    obj = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{SITE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": "전체 도구", "item": f"{SITE_URL}/directory/"},
            {"@type": "ListItem", "position": 3, "name": label, "item": f"{SITE_URL}/directory/#{bucket}"},
            {"@type": "ListItem", "position": 4, "name": it.get("tag", ""), "item": f"{SITE_URL}/{it['slug']}/"},
        ],
    }
    return f'<script type="application/ld+json" id="ia-breadcrumb-jsonld">{json.dumps(obj, ensure_ascii=False)}</script>'


def same_html(it, bucket, related, items, wrap=False):
    label = REGION_LABEL.get(bucket, "")
    total = sum(1 for x in items if region_bucket(x) == bucket)
    cards = []
    for x in related:
        xb = region_bucket(x)
        xlabel = REGION_LABEL.get(xb, "")
        tag = x.get("tag", "")
        # 같은 부위면 훅(h3)만, 다른 부위 보충이면 부위 라벨을 앞에 붙여 투명하게 표시
        line = x.get("h3", "") if xb == bucket else f"{xlabel} · {x.get('h3', '')}"
        cards.append(
            f'<a href="/{x["slug"]}/"><b>{esc(tag)}</b><span>{esc(line)}</span></a>'
        )
    body = (
        '  <h2 id="ia-same-title">같은 부위 다른 자가체크</h2>\n'
        f'  <p class="ia-lead">{esc(label)} 자가체크 {total}종 중 함께 보면 좋은 도구입니다.</p>\n'
        '  <div class="ia-same-grid">\n    ' + "\n    ".join(cards) + "\n  </div>\n"
        f'  <a class="ia-same-more" href="/directory/#{bucket}">{esc(label)} 자가체크 {total}종 전체 보기 →</a>\n'
    )
    if wrap:
        body = '<div class="wrap">\n' + body + '</div>\n'
    return (
        '<!-- IA:SAME-START -->\n'
        '<section class="ia-same" aria-labelledby="ia-same-title" data-ia="same">\n'
        + body +
        '</section>\n'
        '<!-- IA:SAME-END -->'
    )


def add_footer_link_tool(s: str) -> str:
    if re.search(r'<nav[^>]*aria-label="사이트 안내"[^>]*>(?:(?!</nav>).)*href="/directory/"', s, re.S):
        return s
    m = re.search(r'(<nav[^>]*aria-label="사이트 안내"[^>]*>)(<a href="/"[^>]*>자가체크 도구</a>)', s, re.S)
    if not m:
        raise SystemExit("도구 페이지 푸터 nav(사이트 안내)를 찾지 못했습니다.")
    first_a = m.group(2)
    sm = re.search(r'style="([^"]*)"', first_a)
    style = f' style="{sm.group(1)}"' if sm else ""
    link = f'<a href="/directory/"{style}>전체 도구 디렉토리</a>'
    return s[:m.end(2)] + link + s[m.end(2):]


def add_footer_link_common(s: str) -> str:
    if re.search(r'<nav class="foot-links"[^>]*>(?:(?!</nav>).)*href="/directory/"', s, re.S):
        return s
    m = re.search(r'(<nav class="foot-links"[^>]*>)(<a href="/"[^>]*>자가체크 도구(?: \d+종)?</a>)', s, re.S)
    if not m:
        return s
    link = '<a href="/directory/">전체 도구 디렉토리</a>'
    return s[:m.end(2)] + link + s[m.end(2):]


def add_footer_link_index(s: str) -> str:
    if re.search(r'<div class="flinks" style="margin-top:2px">(?:(?!</div>).)*href="/directory/"', s, re.S):
        return s
    m = re.search(r'(<div class="flinks" style="margin-top:2px">\s*)(<a href="/">자가체크 도구\(홈\)</a>)', s, re.S)
    if not m:
        raise SystemExit("메인 푸터 flinks 블록을 찾지 못했습니다.")
    link = '\n      <a href="/directory/">전체 도구 디렉토리</a>'
    return s[:m.end(2)] + link + s[m.end(2):]


def patch_tool_page(s: str, it, bucket, related, items):
    # 1) 스타일
    if '<style id="ia-style">' in s:
        s = re.sub(r'<style id="ia-style">.*?</style>', lambda _: IA_STYLE, s, count=1, flags=re.S)
    else:
        s = s.replace("</head>", IA_STYLE + "\n</head>", 1)

    # 2-a) 가독성 A안: 템플릿에 남은 구형 breadcrumb(.crumbs)·추천 섹션(.related) 중복 제거 — IA 블록 1개만 노출
    s = re.sub(r'\s*<nav class="crumbs"[^>]*>.*?</nav>\s*', '\n\n  ', s, count=1, flags=re.S)
    s = re.sub(r'\s*(?:<!--\s*같은 부위 다른 자가체크\s*-->)?\s*<section class="related"[^>]*>.*?</section>\s*', '\n\n  ', s, count=1, flags=re.S)

    # 2) BreadcrumbList JSON-LD (교체 또는 </head> 직전 삽입)
    #    SSOT 템플릿 페이지가 이미 ld-breadcrumb 를 넣었다면 중복 주입하지 않고 기존 ia 블록만 제거한다.
    if 'id="ld-breadcrumb"' in s:
        s = re.sub(r'<script type="application/ld\+json" id="ia-breadcrumb-jsonld">.*?</script>\n?', '', s, count=1, flags=re.S)
    else:
        ld = crumbs_jsonld(it, bucket)
        if 'id="ia-breadcrumb-jsonld"' in s:
            s = re.sub(r'<script type="application/ld\+json" id="ia-breadcrumb-jsonld">.*?</script>', lambda _: ld, s, count=1, flags=re.S)
        else:
            s = s.replace("</head>", ld + "\n</head>", 1)

    family_b = ("<main" not in s)

    # 3) breadcrumb — 기존 블록(주변 공백 포함) 제거 후 결정적으로 재삽입
    s = re.sub(r'\s*<!-- IA:CRUMB-START -->.*?<!-- IA:CRUMB-END -->\s*', '', s, flags=re.S)
    if family_b:
        crumb = crumb_html(it, bucket, wrap=False)
        s = re.sub(r'(</header>)\s*', lambda m: m.group(1) + "\n\n  <!-- IA:CRUMB-START -->\n  " + crumb + "\n  <!-- IA:CRUMB-END -->\n\n  ", s, count=1)
    else:
        crumb = crumb_html(it, bucket, wrap=True)
        s = re.sub(r'(</header>)\s*(<main)', lambda m: m.group(1) + "\n\n<!-- IA:CRUMB-START -->\n" + crumb + "\n<!-- IA:CRUMB-END -->\n\n" + m.group(2), s, count=1)

    # 4) 같은 부위 다른 자가체크 — 기존 블록(주변 공백 포함) 제거 후 결정적으로 재삽입
    s = re.sub(r'\s*<!-- IA:SAME-START -->.*?<!-- IA:SAME-END -->\s*', '', s, flags=re.S)
    if family_b:
        same = same_html(it, bucket, related, items, wrap=False)
        s = re.sub(r'\s*(<div class="disclaimer">)', lambda m: "\n\n  " + same.replace("\n", "\n  ") + "\n\n  " + m.group(1), s, count=1)
    else:
        same = same_html(it, bucket, related, items, wrap=True)
        s = re.sub(r'\s*(</main>)', lambda m: "\n\n" + same + "\n" + m.group(1), s, count=1)

    # 5) 푸터 /directory/ 링크
    s = add_footer_link_tool(s)
    return s


# ────────────────────────────── sitemap ──────────────────────────────
def patch_sitemap(s: str, date: str) -> str:
    # 기존 lastmod 가 더 늦으면 과거 날짜로 덮어쓰지 않는다
    m = re.search(
        r"<loc>" + re.escape(SITE_URL + "/directory/") + r"</loc><lastmod>(\d{4}-\d{2}-\d{2})</lastmod>", s
    )
    if m and m.group(1) > date:
        date = m.group(1)
    entry = f'  <url><loc>{SITE_URL}/directory/</loc><lastmod>{date}</lastmod><changefreq>weekly</changefreq><priority>0.7</priority></url>\n'
    if f"<loc>{SITE_URL}/directory/</loc>" in s:
        return re.sub(r'  <url><loc>' + re.escape(SITE_URL + "/directory/") + r'</loc>.*?</url>\n?', entry, s, count=1, flags=re.S)
    m = re.search(rf'(  <url><loc>{re.escape(SITE_URL)}/</loc>.*?</url>\n)', s, re.S)
    if not m:
        raise SystemExit("sitemap.xml에서 홈 URL을 찾지 못했습니다.")
    return s[:m.end(1)] + entry + s[m.end(1):]


# ────────────────────────────── main ──────────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--date", default=None, help="기준일 YYYY-MM-DD (생략 시 KST 오늘)")
    ap.add_argument("--check", action="store_true", help="파일을 쓰지 않고 무엇이 바뀔지만 출력")
    args = ap.parse_args()
    site = Path(args.site).resolve()
    requested = args.date or kst_today()
    if not DATE_RE.match(requested):
        raise SystemExit("--date 는 YYYY-MM-DD 형식이어야 합니다.")
    existing = current_directory_date(site)
    date = max(requested, existing) if existing else requested

    items, index_html = load_items(site)
    N = len(items)
    by_slug = {it["slug"]: it for it in items}
    guarded = f" (요청 {requested} → 기존 최신 날짜 유지: 과거로 덮어쓰지 않음)" if date != requested else ""
    print(f"[build_ia] site={site} live={N} date={date}{guarded}")

    changed = []

    # 1) /directory/index.html
    #    build_geo.py가 주입한 <!-- geo:start -->…<!-- geo:end --> 블록은 템플릿에 없으므로,
    #    기존 파일에 있으면 그대로 보존해 재생성 시 GEO 블록이 사라지지 않게 한다.
    dpath = site / "directory" / "index.html"
    dhtml = build_directory(items, date)
    if dpath.exists():
        _prev = dpath.read_text(encoding="utf-8")
        _gm = re.search(r"<!-- geo:start.*?<!-- geo:end -->", _prev, re.S)
        if _gm and "<!-- geo:start" not in dhtml:
            dhtml = dhtml.replace("</head>", _gm.group(0) + "\n</head>", 1)
    if not dpath.exists() or dpath.read_text(encoding="utf-8") != dhtml:
        changed.append("directory/index.html")
        if not args.check:
            dpath.parent.mkdir(parents=True, exist_ok=True)
            dpath.write_text(dhtml, encoding="utf-8")

    # 2) 도구 페이지 18종
    for it in items:
        p = site / it["slug"] / "index.html"
        if not p.exists():
            raise SystemExit(f"도구 페이지 없음: {p}")
        orig = p.read_text(encoding="utf-8")
        bucket, related = related_for(it, items)
        new = patch_tool_page(orig, it, bucket, related, items)
        if new != orig:
            changed.append(f"{it['slug']}/index.html")
            if not args.check:
                p.write_text(new, encoding="utf-8")
        print(f"  {it['slug']:<22} region={bucket:<8} same={[x['slug'] for x in related]}")

    # 3) 메인 index.html 푸터 링크
    new_index = add_footer_link_index(index_html)
    if new_index != index_html:
        changed.append("index.html")
        if not args.check:
            (site / "index.html").write_text(new_index, encoding="utf-8")

    # 4) 가이드·정책 페이지 푸터 링크 (/en/ 제외)
    for sub in ["about", "privacy", "disclaimer", "contact", "guides"] + [f"guides/{s}" for s in [
        "wrist-check", "trigger-finger", "pttd", "cnslbp", "rcrsp", "koa", "neck", "tkr", "tennis-elbow"]]:
        p = site / sub / "index.html"
        if not p.exists():
            print(f"  [skip] 없음: {sub}/index.html")
            continue
        orig = p.read_text(encoding="utf-8")
        new = add_footer_link_common(orig)
        if new != orig:
            changed.append(f"{sub}/index.html")
            if not args.check:
                p.write_text(new, encoding="utf-8")

    # 5) sitemap.xml
    sp = site / "sitemap.xml"
    so = sp.read_text(encoding="utf-8")
    sn = patch_sitemap(so, date)
    if sn != so:
        changed.append("sitemap.xml")
        if not args.check:
            sp.write_text(sn, encoding="utf-8")

    print(f"[build_ia] changed({len(changed)}): {', '.join(changed) if changed else 'none'}")
    if args.check and changed:
        print("(--check: 파일 미변경)")


if __name__ == "__main__":
    main()
