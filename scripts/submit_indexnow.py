#!/usr/bin/env python3
"""submit_indexnow.py — IndexNow(Bing·Yandex·Naver·Seznam 등)에 변경 URL 제출

키 파일: 저장소 루트의 <32자 hex>.txt (내용은 키 문자열 하나). 공개 키라 비밀 아님.
  - IndexNow는 keyLocation(https://bodychecknote.com/<key>.txt)이 라이브에서 열려 있어야 접수를 받는다.
  - Google은 IndexNow에 참여하지 않는다(Google은 sitemap·GSC 사용).

사용:
  python3 scripts/submit_indexnow.py --dry-run      # 무엇을 보낼지 확인만
  python3 scripts/submit_indexnow.py                # .indexnow-urls.txt (build_geo.py가 기록한 변경 URL) 제출
  python3 scripts/submit_indexnow.py --all          # sitemap.xml의 전체 URL 제출(첫 배포·키 등록 시)
  python3 scripts/submit_indexnow.py --url URL ...  # 지정 URL만 제출
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.indexnow.org/indexnow"
HOST = "bodychecknote.com"
KEY_RE = re.compile(r"^[0-9a-f]{32}\.txt$")


def find_key(site: Path) -> str:
    files = sorted(p for p in site.iterdir() if p.is_file() and KEY_RE.match(p.name))
    if len(files) != 1:
        raise SystemExit(f"루트에 32자리 hex 키 파일이 정확히 1개여야 합니다. 현재: {[p.name for p in files]}")
    key = files[0].stem
    body = files[0].read_text(encoding="utf-8").strip()
    if body != key:
        raise SystemExit(f"키 파일 내용이 파일명과 다릅니다: {files[0].name}")
    return key


def sitemap_urls(site: Path) -> list[str]:
    s = (site / "sitemap.xml").read_text(encoding="utf-8")
    return re.findall(r"<loc>(.*?)</loc>", s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--all", action="store_true", help="sitemap.xml 전체 URL")
    ap.add_argument("--url", action="append", default=[], help="지정 URL(여러 번 가능)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    site = Path(args.site).resolve()
    key = find_key(site)

    if args.url:
        urls = args.url
    elif args.all:
        urls = sitemap_urls(site)
    else:
        p = site / ".indexnow-urls.txt"
        if not p.exists():
            raise SystemExit(".indexnow-urls.txt 가 없습니다. 먼저 build_geo.py 를 쓰기 모드로 실행하거나 --all 을 쓰세요.")
        urls = [l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    urls = [u for u in dict.fromkeys(urls) if u.startswith(f"https://{HOST}/")]
    if not urls:
        print("제출할 URL이 없습니다."); return

    payload = {
        "host": HOST,
        "key": key,
        "keyLocation": f"https://{HOST}/{key}.txt",
        "urlList": urls[:10000],
    }
    print(f"[indexnow] urls={len(payload['urlList'])} keyLocation={payload['keyLocation']}")
    for u in payload["urlList"][:5]:
        print("  ", u)
    if len(payload["urlList"]) > 5:
        print("   ...")
    if args.dry_run:
        print("[indexnow] --dry-run: 전송하지 않음")
        return

    req = urllib.request.Request(
        API,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": "bodychecknote-indexnow/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"[indexnow] HTTP {r.status} {r.reason} — 접수됨(200/202).")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:400]
        # 403=키 불일치, 422=URL/호스트 불일치, 429=요청 과다
        raise SystemExit(f"[indexnow] HTTP {e.code} {e.reason}: {body}")
    except urllib.error.URLError as e:
        raise SystemExit(f"[indexnow] 연결 실패: {e.reason}")


if __name__ == "__main__":
    main()
