#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
바른말씀 필터 — 최신 영상 수집 스크립트 (YouTube 공개 RSS, API 키 없음)

- Python 표준 라이브러리만 사용 (urllib, xml.etree.ElementTree, json)
- 등록된 32개 채널의 https://www.youtube.com/feeds/videos.xml?channel_id=<UC...> 를
  순차 조회해 채널당 최대 15개 최신 영상을 videos.json 에 저장합니다.
- 영상 설명란에 AI/Suno/Udio 등 AI 자기표기가 있는지 감지해 ai_suspect 로 표시합니다.
- 일부 채널이 실패해도 기존 videos.json 의 해당 채널 데이터를 유지하고 실패 목록을 기록합니다.

사용법:
    python3 clean-christian/fetch_videos.py
    python3 fetch_videos.py --out /path/to/videos.json --delay 0.4
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

# index.html 의 CHANNELS 와 같은 32개 채널 (id, 이름, YouTube 채널 ID)
CHANNELS = [
    ("onnuri", "온누리교회", "UC-JbwIkZI1f3Bings3VO3Sg"),
    ("sarang", "사랑의교회", "UCceXHeKTEwpcA7MmDvScXNQ"),
    ("bundang", "분당우리교회", "UCBh3Qv-rKu6ZDxEcrio70Hw"),
    ("yoido", "여의도순복음교회", "UCa-36V2wccHkTQ0SUziSn0A"),
    ("kwanglim", "광림교회", "UCV1aWMg0Q5sXmpLiK4Rih6A"),
    ("shingil", "신길교회", "UC4UDZpvJ1ZwRoT-YpaBx2jA"),
    ("jiguchon", "지구촌교회", "UCk9nXMCHaKKjEV3waM5327g"),
    ("febc", "극동방송(FEBC)", "UCTwQ9iAIojmsw_mFlYj54SA"),
    ("markers", "마커스워십", "UCrnxDS-QclED-ej-MFxr8tA"),
    ("jus", "제이어스 J-US", "UCvD9bnpjlzv2gVA_cQ1ESNg"),
    ("anointing", "어노인팅", "UCqZ6R9Js2HG-6ZNP71soeUg"),
    ("cbsrenew", "새롭게하소서", "UCqCqf21juyyL_8peGs2CWGg"),
    ("cgn", "CGN", "UCB8GtWm-5xKmIeh9ssIDyBA"),
    ("cts", "CTS기독교TV", "UCjpIl-p9sFNPXfcuoU2KS-g"),
    ("cgnbible", "CGN 성경통독", "UCvLBLb1EobX94kP4ohDWjKg"),
    ("bibleproject", "BibleProject", "UCVfwlh9XpX2Y_tQfjeln9QA"),
    ("bibleproject_ko", "바이블프로젝트 한국어", "UC93gi1C2rJ3D0skGh5A856A"),
    ("tgc", "The Gospel Coalition", "UCQMwm-DeHyFK5VPp6KySR5Q"),
    ("desiringgod", "Desiring God", "UCnrFlpro0xfYjz6s5Xa8WWw"),
    ("ligonier", "Ligonier Ministries", "UCut8939DdQsJI3Gw1ziAc4w"),
    ("gracetoyou", "Grace to You", "UCneKpMu9SFGlt2usTdAI75A"),
    ("gospelinlife", "Gospel in Life", "UCQmUmqrMGfnesNpdL7T282Q"),
    ("getty", "Keith & Kristyn Getty", "UC2kwFwxgMvSdlbu8Scg6m-w"),
    ("sgm", "Sovereign Grace Music", "UCVxDKSuzQnPZ4Z-0wPYTiwg"),
    ("cityalight", "CityAlight", "UCWedmLj4m7CugZuyJRdqY7w"),
    ("700club", "The 700 Club", "UCj-Mjn68ap6Hgj6sxp2rpRA"),
    ("graceworship", "찬양의 시간 | Grace Worship", "UCOf44SbIqNNtaY3VTvogDlw"),
    ("dadworship", "아빠의 찬양일기", "UCLliPYDSkKMPk3NZX3tPRpw"),
    ("praisesoundwaves", "Praise Soundwaves", "UCP1RHe9rDMMw-RshRzg0lOQ"),
    ("woki", "WoKi Worship", "UCR1wUm2WEWupnX-knjxo2cg"),
    ("gina", "Gina", "UCXrHUng3QOT9g0JnIYUT7AQ"),
    ("jini", "지니워십 JINI WORSHIP", "UC_HFBiec7NCc9EZTpipOByg"),
]

RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
MAX_VIDEOS = 15
KST = datetime.timezone(datetime.timedelta(hours=9))
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0 Safari/537.36"
)

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

# 설명란에서 AI 제작 자기표기를 찾는 패턴 (Suno·Udio·가상보컬·AI 생성 등)
AI_PATTERNS = [
    ("Suno", re.compile(r"suno(?:\.?ai)?", re.I)),
    ("Udio", re.compile(r"\budio\b", re.I)),
    ("가상보컬", re.compile(r"가상\s?보컬")),
    ("인공지능", re.compile(r"인공지능")),
    ("AI 생성/제작", re.compile(r"\bA\.?I\.?\s*(?:생성|제작|작곡|편곡|기술|도구|cover|vocal|generated|voice)", re.I)),
    ("AI-generated", re.compile(r"AI[\s-]?generated", re.I)),
    ("made with AI", re.compile(r"(?:made|created|generated)\s+with\s+A\.?I", re.I)),
    ("AI 보컬/음성", re.compile(r"\bA\.?I\.?\s*(?:보컬|보이스|목소리|노래|음성|music|song)", re.I)),
    ("가사·보컬 AI", re.compile(r"(?:보컬|노래|음성|작곡|편곡)\s*(?:은|는|을|를)?\s*A\.?I", re.I)),
]


def now_kst():
    return datetime.datetime.now(KST).strftime("%Y-%m-%d %H:%M")


def detect_ai(text):
    """설명란에서 AI 자기표기로 보이는 표현을 찾아 (bool, [표현]) 반환."""
    if not text:
        return False, []
    hits = []
    for label, pat in AI_PATTERNS:
        if pat.search(text) and label not in hits:
            hits.append(label)
    return (len(hits) > 0), hits


def fetch_feed(channel_id, timeout=20):
    url = RSS_URL.format(cid=channel_id)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/atom+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read()


def parse_feed(raw, limit=MAX_VIDEOS):
    root = ET.fromstring(raw)
    feed_title = (root.findtext("atom:title", default="", namespaces=NS) or "").strip()
    videos = []
    for entry in root.findall("atom:entry", NS)[:limit]:
        vid = (entry.findtext("yt:videoId", default="", namespaces=NS) or "").strip()
        if not vid:
            eid = (entry.findtext("atom:id", default="", namespaces=NS) or "").strip()
            vid = eid.split(":")[-1]
        if not vid:
            continue
        title = (entry.findtext("atom:title", default="", namespaces=NS) or "").strip()
        published = (entry.findtext("atom:published", default="", namespaces=NS) or "").strip()
        group = entry.find("media:group", NS)
        thumb = ""
        desc = ""
        if group is not None:
            th = group.find("media:thumbnail", NS)
            if th is not None:
                thumb = th.attrib.get("url", "")
            d = group.find("media:description", NS)
            if d is not None and d.text:
                desc = d.text
        if not thumb:
            thumb = "https://i.ytimg.com/vi/{}/hqdefault.jpg".format(vid)
        ai_suspect, ai_hits = detect_ai(desc)
        videos.append({
            "id": vid,
            "title": title,
            "published": published,
            "thumb": thumb,
            "url": "https://www.youtube.com/watch?v={}".format(vid),
            "ai_suspect": ai_suspect,
            "ai_hits": ai_hits,
        })
    return feed_title, videos


def load_existing(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("channels"), dict):
            return data
    except Exception:
        pass
    return {"channels": {}}


def save_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="바른말씀 필터 최신 영상 수집 (YouTube 공개 RSS)")
    ap.add_argument("--out", default=os.path.join(here, "videos.json"))
    ap.add_argument("--delay", type=float, default=0.35, help="채널 사이 대기(초)")
    ap.add_argument("--timeout", type=float, default=20.0)
    ap.add_argument("--only", default="", help="쉼표로 구분한 채널 id 만 조회(디버그용)")
    args = ap.parse_args()

    old = load_existing(args.out)
    old_channels = old.get("channels", {})
    only = [x.strip() for x in args.only.split(",") if x.strip()]

    channels = {}
    failed = []
    ok_count = 0
    total_videos = 0

    for idx, (cid_key, name, uid) in enumerate(CHANNELS):
        if only and cid_key not in only:
            if cid_key in old_channels:
                channels[cid_key] = old_channels[cid_key]
            continue
        entry = {
            "name": name,
            "channel_id": uid,
            "feed_url": RSS_URL.format(cid=uid),
            "ok": False,
            "fetched_at_kst": now_kst(),
            "videos": [],
        }
        try:
            raw = fetch_feed(uid, timeout=args.timeout)
            feed_title, videos = parse_feed(raw)
            if not videos:
                raise ValueError("RSS 응답에 영상이 없습니다")
            entry["ok"] = True
            entry["feed_title"] = feed_title
            entry["videos"] = videos
            ok_count += 1
            total_videos += len(videos)
        except Exception as e:  # noqa: BLE001 - 어떤 실패든 기록하고 계속
            msg = "{}: {}".format(type(e).__name__, str(e)[:160])
            entry["error"] = msg
            prev = old_channels.get(cid_key)
            if prev and prev.get("videos"):
                # 실패한 채널은 기존 데이터를 유지하고 표시만 남깁니다.
                entry["videos"] = prev["videos"]
                entry["stale"] = True
                entry["last_ok_kst"] = prev.get("fetched_at_kst", "")
                entry["name"] = prev.get("name", name)
            failed.append({"id": cid_key, "name": name, "channel_id": uid, "error": msg})
        channels[cid_key] = entry
        if idx < len(CHANNELS) - 1 and not only:
            time.sleep(args.delay)

    if only:
        # 부분 갱신: 기존 요약 값 유지
        data = dict(old)
        data["channels"] = channels
        data["updated_at_kst"] = now_kst()
    else:
        data = {
            "updated_at_kst": now_kst(),
            "timezone": "Asia/Seoul",
            "source": "YouTube 공개 RSS (videos.xml) · API 키 없음",
            "schedule_kst": "07:00 · 13:00 · 19:00",
            "channel_count": len(CHANNELS),
            "ok_count": ok_count,
            "video_count": total_videos,
            "failed": failed,
            "channels": channels,
        }
    save_atomic(args.out, data)
    print(
        "[fetch_videos] {} 저장 · 성공 {}/{}채널 · 영상 {}개 · 실패 {}개".format(
            args.out, ok_count, len(CHANNELS) if not only else len(only), total_videos, len(failed)
        )
    )
    for f in failed:
        print("  실패:", f["id"], f["error"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
