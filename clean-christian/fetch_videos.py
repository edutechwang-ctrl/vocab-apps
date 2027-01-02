#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
바른말씀 필터 — 최신 영상 수집 스크립트 (YouTube 공개 RSS, API 키 없음)

- Python 표준 라이브러리만 사용 (urllib, xml.etree.ElementTree, json)
- 등록된 151개 채널의 https://www.youtube.com/feeds/videos.xml?channel_id=<UC...> 를
  순차 조회해 채널당 최대 15개 최신 영상을 videos.json 에 저장합니다.
- RSS(feeds) 가 일시적으로 503 등으로 실패하면 그 채널만 유튜브 채널 '동영상' 페이지 HTML을
  대체로 읽어 최신 영상을 채웁니다(source: html-fallback, 상대시간 기반 근사 날짜 표시).
- 영상 설명란에 AI/Suno/Udio 등 AI 자기표기가 있는지 감지해 ai_suspect 로 표시합니다.
- 4단계 자동 스캔: 각 영상 제목·설명란에서 AI/실제 제작 키워드(suno, udio, ai, 인공지능,
  ai의 도움, ai 보컬, ai 음악, created with ai, ai-generated, 직접 연주, 라이브, 예배 실황 등)를
  찾아 채널별 ai_signals 배열에 기록합니다. (자동 참고 신호일 뿐, ai_level 을 덮어쓰지 않습니다.)
- 일부 채널이 실패해도 기존 videos.json 의 해당 채널 데이터를 유지하고 실패 목록을 기록합니다.
- 기존 videos.json 구조와 100% 하위 호환 (기존 3x/day 예약 작업에서 수정 없이 실행 가능).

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
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

# index.html 의 CHANNELS 와 같은 151개 채널 (id, 이름, YouTube 채널 ID)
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
    # --- 4단계: 캡처 8곳 ---
    ("jubaragi", "주바라기", "UCEVne9mSXwMTdsJSOl7n7BA"),
    ("hymnalways", "주님곁에", "UC4P5kNxYV1gSPri5y4-m9CA"),
    ("tuneswithheart", "Tunes With Heart - Hymns & Timeless Music", "UCLWs9svrvsxZTCxdSNR1tDw"),
    ("yeramworship", "예람워십 YERAM WORSHIP", "UCWgyCh92781HaX_ue0r8Vng"),
    ("taekpiano", "택피아노 | TAEK PIANO", "UCxg0moz5sPXoREVDuML2VVg"),
    ("saeachim", "새아침찬양", "UCDHEUFQFdWoZKZ3Zwwa6BBg"),
    ("echoesoflight", "Echoes of Light - Old Hymns", "UCQaiKKys-JZc0ysi6IgPnFg"),
    ("eunhyewachanyang", "은혜와 찬양 Grace Hymn", "UC7D8mwUevwZHzfiIwkCvxTg"),
    # --- 4단계: 신규 국내 20곳 ---
    ("sonkyungmin", "손경민 김정희 Son Kyungmin Official", "UCIyvPLWipoYrkutcssIoJnA"),
    ("fiaworship", "피아워십 F.I.A", "UCmDCtLeqOzF7_uf_UXoNiYA"),
    ("welove", "WELOVE CREATIVE TEAM", "UCP7ZxuXP4w6TODC_np5Q_IA"),
    ("abbapraise", "abbapraise Christian Music 아바프레이즈", "UC9KvOEKRFnCuF7gIggEsb7w"),
    ("i6tyone", "아이자야씩스티원 Isaiah6tyOne", "UCCJMY5J7tSmopE6kuRNs1Zw"),
    ("briankim", "BrianKimWorship 브라이언킴 TV", "UCef6FpB7jL5OZVOJxN9EHjQ"),
    ("maeumgwa", "마음과마음의 은혜로운찬송가", "UC6gnVjSCrHZ9v3NKIT6VoKg"),
    ("beeontheccm", "BEE on the CCM 비온더씨씨엠", "UCy4MSBF36QxEG5qDG_9qf5w"),
    ("gifted", "GIFTED", "UCBtSfm_011VjeiUg0EBlpaQ"),
    ("yesu_n_saenggak", "Worship Channel 예수님생각 [Thinking of Jesus]", "UCq26zB2WIViSRQT8oKC_yUg"),
    ("biblemelody", "바이블멜로디", "UC6dR7V5tNzoShE477KCutIw"),
    ("golbang", "골방 찬양", "UCtv57fvdciMTPr1QVaiqUiw"),
    ("sonael", "소나엘 SONAEL", "UCF3vmglgPmZgsN2ZENusnbw"),
    ("onmaum", "온마음 찬양 | 기타찬양 & CCM", "UCxdXikqE0hDgy_Jut8osPnQ"),
    ("saengmyeongtime", "생명타임", "UCclYPbS6v5KYYEjvIYsIHVQ"),
    ("ai_tina", "AI_티나", "UC3deXY65eC5afjR0IoRkEWw"),
    ("dasinaeil", "다시내일", "UC8syENXMUdHq3pvyIfG8O8g"),
    ("ai_christian_music", "AI 크리스천 뮤직", "UCrSmIZTFRUAQxUHx_bqr3sA"),
    ("holynote", "HOLY NOTE", "UCrqDh8D9rddAsO3Q6xGwmsw"),
    ("calmhymnflow", "말씀찬양 Calm Hymn Flow", "UCgqZaWV0S4VgLO7IxejECGQ"),
    # --- 4단계: 신규 해외 10곳 ---
    ("elevation", "Elevation Worship", "UCSf-NCzjwcnXErUBW_qeFvA"),
    ("hillsongworship", "Hillsong Worship", "UC4q12NoPNySbVqwpw4iO5Vg"),
    ("bethelmusic", "Bethel Music", "UCbertc-gMbkkHuSmg0qwnxw"),
    ("rosemarysiemens", "Rosemary Siemens", "UCg-bp5lbxZEOESbM6tIg4Mg"),
    ("evermorehymns", "Evermore Hymns", "UCHft2O3J4VThaeFZ-TGUoAg"),
    ("christianviking", "Christian Viking Music", "UCB6-MdQvTZyf7gkIWTHcMPw"),
    ("ai_worship", "A.I. Worship", "UCb84H70UjL1iClqqU5HnefQ"),
    ("worship_ai", "Worship A.I.", "UCi5fj9aPk2VcEZXuP6UHO5A"),
    ("specialselection", "Special selection of hymns", "UChscOjjRfPVcmeMhBQQZVYw"),
    ("timelesshymns", "Timeless Hymns", "UC7q1gqhC89CEr69B44ihImg"),
    ("eunhyegilmok", "은혜길목", "UCkG3dMNPigwCGVpz6ejrmkg"),
    ("saebyeokccm", "새벽찬양 ccm", "UCi3qVjDpJZyQfBdwbx1l0nw"),
    ("praisehaven", "Praise Haven", "UCvUxz44l4_Nbgelw9I0XuBA"),
    ("ailice", "AILice Music", "UCj5sIUGKMlWxbzORwLuzCBg"),
    ("vialucis", "Via Lucis CCM", "UCMkN1AGlXIMHxZKWVJgZqww"),
    ("aichansong", "AI 찬송", "UCke2tBiZKouAYJQk1OONyaA"),
    ("aiguyak", "AI 구약찬양", "UCi3FAT-k888BqoOci1sTq7w"),
    ("ellisu", "Ellisu", "UCwgKft1PCm1B_IugrY_rXsg"),
    ("omakase", "워십 오마카세 Worship OMAKASE", "UCsJ9fbyoI86fiDe2DcnNS2g"),
    ("prayerstation", "기도와 찬양 Prayer Station", "UCgRd-bNer1aCv4ENWetEBIw"),
    ("eunhaechansong", "은혜 찬송", "UC5WE2gdJfYbKVLy24p7CC7Q"),
    ("goodhymnbox", "평화롭고 착한 AI 성가 박스", "UC5NpM_CuQFZSmQZqgxOMBog"),
    ("hymnstoday", "매일찬송", "UCrtouIlwflucAMGJTRJUaIg"),
    ("girin", "찬양하는 기린", "UCLNb7Hca71YHFevFht2RD4g"),
    ("anoden", "ANODEN | FROM ABOVE", "UCWJRuPhp3VJ2sftcr0r-X9A"),
    ("gospelmixai", "Gospel Mix Music Ai", "UC737Hk4OmzjPuVgmAlw5r1g"),
    ("naara", "Canta con AI Naara", "UC3iwxXzYEbjJE-BgXJj3y8A"),
    ("aiworshipmetal", "AI Worship Metal", "UCTeYgKa2I85mmkmvn_kBPkA"),
    ("christianaimusic", "Christian AI Music", "UCPyJ-QVNTEWCYeU_PnkAfmQ"),
    ("aiworshipmusic_de", "AI Worship Music", "UCLOdvToS1wYEvZqnkq0Jaxg"),
    # --- 6.8: Lily Hymns (⏳ 미표기·검토 중 · 해외) ---
    ("lilyhymns", "Lily Hymns", "UCCVy4Vn7wzCBPut7C6Xm1mQ"),
    # --- 6단계: 설교 60곳 추가 (2027-01-02 YouTube 채널 정보 페이지 직접 확인) ---
    ("myeongseong", "명성교회", "UCnCvSPesoxJJgVtWxHuVEPQ"),
    ("somang", "소망교회", "UCIItIEnZPjKo0eqvq9qIJAg"),
    ("youngnak", "영락교회", "UCRCxmthIPRHNXxa07_4jaNg"),
    ("sooyoungro", "수영로교회", "UCfJqjGzxG09kzLNDkYJJegA"),
    ("samil", "삼일교회", "UCdUkQwI7Ozo5KnTGMPhzuhw"),
    ("choonghyun", "충현교회", "UCctXsTmxLVtoGCe6yuMehVw"),
    ("saemoonan", "새문안교회", "UCM1lj8Gqmiw_aqTKqYNXcSQ"),
    ("daegujeil", "대구제일교회", "UCg8O_btGQIK-C7xZgmM6u8A"),
    ("dongshin", "동신교회", "UCkoI24hotsNceF6houQj__Q"),
    ("jejuyoungnak", "제주영락교회", "UCN00h-iuCithcXb8AxITs3g"),
    ("hansomang", "한소망교회", "UCCUiwnIMfFpig9Ui0u4y3Rg"),
    ("dongnaejungang", "동래중앙교회", "UCetdj5X51mI_RLGXd0UQW3w"),
    ("pungseong", "풍성한교회", "UCSzxIvfnVwcvnytUK7NemfA"),
    ("oryun", "오륜교회", "UCCATFGVyXoa361VN6lELz3w"),
    ("saeeden", "새에덴교회", "UCapBxZyEfCAjx0udd3DWsgQ"),
    ("seongnamjeil", "성남제일교회", "UCMeDaRRVSsnJzbjFN4gNfqg"),
    ("saeronam", "대전새로남교회", "UCiTVak4zXwou9IDXacjFl7w"),
    ("daegudongshin", "대구동신교회", "UCuWebi6hqVRFsvb6UmWr9Qg"),
    ("daeguseongmyeong", "대구성명교회", "UCjXgp4gK0WN75zaDhfXOgdA"),
    ("bujeon", "부전교회", "UCj4KAzxrIbyPZuBSLdzjoEQ"),
    ("jeonjuseomun", "전주서문교회", "UCr1nMkVgUEUqFEqei1VvF3Q"),
    ("ansandongsan", "안산동산교회", "UCFJrKLtMEjhibI6gJav6F3g"),
    ("segero", "세계로교회", "UCdyL69IH7WHJHOGhtejC8bQ"),
    ("oncheon", "온천교회", "UC6ySGVEgX_j-WGsHfhgK8EQ"),
    ("ulsannam", "울산남부교회", "UCmC-2K5RBkfOfxuLw7bHgDA"),
    ("anyangilsim", "안양일심교회", "UCOSm6GMCn6cHUWrI_NMnJWg"),
    ("eunhyesemmul", "은혜샘물교회", "UCRB69CTifmGJoZcL6RWKaHg"),
    ("saemmul", "샘물교회", "UCZXCfvbM7C0WYqdovGMg5Xg"),
    ("jinhae", "진해드림교회", "UCv5AjWWZOQb0gmnNVf9Qv8g"),
    ("soongshin", "숭신교회", "UC7xGYPwsiujG1kJlUYslAaA"),
    ("eungok", "은곡교회", "UCXqhBHxis-hT7XCl1RWwStw"),
    ("daerim", "대림장로교회", "UCBeizurb4hkZ82USXzXD3ZA"),
    ("saesaem", "새샘교회", "UCtkcO6T6C6E2w_POQ0UqQiA"),
    ("jeongdong", "정동제일교회", "UC9jzYT9SrrNwVOBqsPfKqYw"),
    ("naeri", "내리교회", "UCEHLHJ91LIAgAmxp2b8EVnw"),
    ("gsmch", "선한목자교회", "UCjXMsndMsc538jppd4zqnCg"),
    ("immanuel", "기독교대한감리회 임마누엘교회", "UC8XsX2FEj61FL20MlTDjV8g"),
    ("kmchq", "기독교대한감리회 본부", "UCnCnOn2Lihq9PCF2BqB9Tog"),
    ("fggn", "순복음강남교회", "UCknJsyw7oW7j3xco2hIkSgw"),
    ("fgbd", "여의도순복음분당교회", "UCSqJs1BACYJs7oyiLxOu8SQ"),
    ("fgdc", "순복음대구교회", "UCWc2bf2SabfFF9UelS03gTQ"),
    ("fggwangju", "광주순복음교회", "UC_E4t3o1-W9pjtinYhIfK3A"),
    ("seoulsg", "서울성결교회", "UC51A8N_ma6BpLhGFEllhAPw"),
    ("ahyun", "아현성결교회", "UC8Ocm22qdmr_7n1XWvGpQAQ"),
    ("seouljeilsg", "서울제일성결교회", "UC9Cgz6g3LILuCKZYhr70BOw"),
    ("gwangjujeilsg", "광주제일교회", "UCaehqzSQB0qgIv1tb7d_s1Q"),
    ("ulsanjeilsg", "울산제일성결교회", "UCpqP-UCM2s5wBFso8Athi3g"),
    ("kehc", "기독교대한성결교회 총회본부", "UC4QS9PLkmDuF2kD3PAnJLvw"),
    ("seonggyeoltv", "성결TV 예수교대한성결교회", "UCQbdtg1BYYpTfypCvvOeAEg"),
    ("yeomgwang", "예수교대한성결교회 염광교회", "UCAe_HMozDuiwRjKy31U4cgA"),
    ("wonju", "원주침례교회", "UCMXGpmuKXu8hSyCtudle2aA"),
    ("banseok", "대전반석침례교회", "UCPW8BF7ub-1BtxPU11MrtYw"),
    ("seoulbap", "서울침례교회", "UCgXJmlu2LWSP8oeGWVMEjLw"),
    ("busanbap", "기독교한국침례회 부산교회", "UCEokLLpJyWyQmahem50qoOA"),
    ("salvation", "구세군서울제일교회", "UCJ7QzSNSN3GuupB0Za3Xhgw"),
    ("anglican", "대한성공회 서울주교좌성당", "UCN0jjLjtmHMQan6jHDEf1yw"),
    ("luther", "중앙루터교회", "UCfcJaftnme7lJE8bHvOlvHw"),
    ("yncla", "LA 영락교회", "UC-7TPIee1r0cotOPTM5LCYA"),
    ("torontoyn", "토론토영락교회", "UChHYs_H_lWNlQNexf_m3YFQ"),
    ("bsbc", "남가주 새누리교회", "UCcNAi0Cztgxw3fWgbfTdwrw"),
]

RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
MAX_VIDEOS = 15
VIDEOS_PAGE_URL = "https://www.youtube.com/channel/{cid}/videos"
REL_RE = re.compile(r"(\d+)\s*(초|분|시간|일|주|개월|년)\s*전")
REL_UNIT_SEC = {"초": 1, "분": 60, "시간": 3600, "일": 86400, "주": 7 * 86400, "개월": 30 * 86400, "년": 365 * 86400}


def _find_all(o, key, out):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == key:
                out.append(v)
            _find_all(v, key, out)
    elif isinstance(o, list):
        for v in o:
            _find_all(v, key, out)


def _approx_iso_from_relative(text, now=None):
    """'3일 전' 같은 상대 시간을 UTC ISO 로 근사 변환 (HTML 대체 수집 전용)."""
    m = REL_RE.search(text or "")
    if not m:
        return ""
    n = int(m.group(1))
    unit = m.group(2)
    now = now or datetime.datetime.now(datetime.timezone.utc)
    t = now - datetime.timedelta(seconds=n * REL_UNIT_SEC[unit])
    return t.strftime("%Y-%m-%dT%H:%M:%S+00:00")


def fetch_feed_html(channel_id, timeout=20):
    """RSS 장애 시 대체: 채널 동영상 페이지 HTML(ytInitialData)에서 최신 영상을 읽습니다."""
    url = VIDEOS_PAGE_URL.format(cid=channel_id)
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    })
    with urllib.request.urlopen(req, timeout=timeout) as res:
        html = res.read().decode("utf-8", errors="replace")
    mt = re.search(r'<meta property="og:title" content="([^"]*)"', html)
    feed_title = unicodedata.normalize("NFC", mt.group(1)) if mt else ""
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S)
    if not m:
        raise ValueError("ytInitialData 없음")
    data = json.loads(m.group(1))
    lockups = []
    _find_all(data, "lockupViewModel", lockups)
    now = datetime.datetime.now(datetime.timezone.utc)
    videos = []
    for lk in lockups:
        vid = lk.get("contentId") or ""
        if not vid or len(vid) != 11:
            continue
        md = ((lk.get("metadata") or {}).get("lockupMetadataViewModel") or {})
        title = unicodedata.normalize("NFC", ((md.get("title") or {}).get("content") or "").strip())
        rel = ""
        for row in (((md.get("metadata") or {}).get("contentMetadataViewModel") or {}).get("metadataRows") or []):
            for part in (row.get("metadataParts") or []):
                tx = ((part.get("text") or {}).get("content") or "")
                if REL_RE.search(tx):
                    rel = tx
        thumb = "https://i.ytimg.com/vi/{}/hqdefault.jpg".format(vid)
        videos.append({
            "id": vid,
            "title": title,
            "published": _approx_iso_from_relative(rel, now),
            "thumb": thumb,
            "url": "https://www.youtube.com/watch?v={}".format(vid),
            "ai_suspect": False,
            "ai_hits": [],
            "date_from": "relative-html",
        })
        if len(videos) >= MAX_VIDEOS:
            break
    if not videos:
        # 짧은 영상(Shorts)만 있는 채널: shortsLockupViewModel 대체
        shorts = []
        _find_all(data, "shortsLockupViewModel", shorts)
        for sh in shorts[:MAX_VIDEOS]:
            vid = (((sh.get("onTap") or {}).get("innertubeCommand") or {}).get("reelWatchEndpoint") or {}).get("videoId") or ""
            if not vid:
                continue
            acc = unicodedata.normalize("NFC", sh.get("accessibilityText") or "")
            title = acc.split(",")[0].strip() if acc else ""
            videos.append({
                "id": vid, "title": title, "published": "",
                "thumb": "https://i.ytimg.com/vi/{}/hqdefault.jpg".format(vid),
                "url": "https://www.youtube.com/shorts/{}".format(vid),
                "ai_suspect": False, "ai_hits": [], "date_from": "shorts-html",
            })
    if not videos:
        # 구형 레이아웃(videoRenderer) 대체
        vrs = []
        _find_all(data, "videoRenderer", vrs)
        for vr in vrs[:MAX_VIDEOS]:
            vid = vr.get("videoId") or ""
            if not vid:
                continue
            title = unicodedata.normalize("NFC", "".join(r.get("text", "") for r in ((vr.get("title") or {}).get("runs") or [])))
            rel = ((vr.get("publishedTimeText") or {}).get("simpleText") or "")
            videos.append({
                "id": vid, "title": title,
                "published": _approx_iso_from_relative(rel, now),
                "thumb": "https://i.ytimg.com/vi/{}/hqdefault.jpg".format(vid),
                "url": "https://www.youtube.com/watch?v={}".format(vid),
                "ai_suspect": False, "ai_hits": [], "date_from": "relative-html",
            })
    return feed_title, videos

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
    ("AI-assisted", re.compile(r"AI[\s-]?assisted", re.I)),
]

# 4단계 자동 스캔 키워드 — 영상 제목·설명란에서 찾아 채널별 ai_signals 로 기록 (참고 신호 전용)
# 우선순위 순서대로 검사하며, 키워드마다 채널당 최대 2건·채널당 최대 12건만 기록합니다.
SIGNAL_PATTERNS = [
    ("suno", re.compile(r"suno", re.I)),
    ("udio", re.compile(r"\budio\b", re.I)),
    ("ai의 도움", re.compile(r"(?:a\.?i\.?|ai)\s*의\s*도움", re.I)),
    ("ai 보컬", re.compile(r"(?:a\.?i\.?|ai)\s*보컬", re.I)),
    ("ai 음악", re.compile(r"(?:a\.?i\.?|ai)\s*음악", re.I)),
    ("created with ai", re.compile(r"(?:created|made|generated)\s+with\s+a\.?i", re.I)),
    ("ai-generated", re.compile(r"ai[\s-]?generated", re.I)),
    ("ai-assisted", re.compile(r"ai[\s-]?assisted", re.I)),
    ("인공지능", re.compile(r"인공지능")),
    ("AI", re.compile(r"(?<![A-Za-z])[Aa]\.?[Ii]\.?(?![A-Za-z])")),
    ("직접 연주", re.compile(r"직접\s*연주")),
    ("라이브", re.compile(r"라이브")),
    ("예배 실황", re.compile(r"예배\s*실황")),
]
MAX_SIGNALS_PER_CHANNEL = 12
MAX_SIGNALS_PER_KEYWORD = 2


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


def detect_signals(videos):
    """영상 제목·설명란에서 4단계 자동 스캔 키워드를 찾아 ai_signals 배열 생성."""
    found = []
    seen = set()
    per_kw = {}
    for label, pat in SIGNAL_PATTERNS:
        for v in videos:
            if per_kw.get(label, 0) >= MAX_SIGNALS_PER_KEYWORD:
                break
            text = (v.get("title") or "") + "\n" + (v.get("_desc") or v.get("desc") or "")
            if pat.search(text):
                key = (label, v.get("id", ""))
                if key in seen:
                    continue
                seen.add(key)
                per_kw[label] = per_kw.get(label, 0) + 1
                found.append({
                    "keyword": label,
                    "video_id": v.get("id", ""),
                    "title": (v.get("title") or "")[:120],
                })
                if len(found) >= MAX_SIGNALS_PER_CHANNEL:
                    return found
    return found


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


def fetch_feed_retry(channel_id, timeout=20, retries=1, retry_delay=1.0):
    """RSS 일시 503(속도 제한) 대응: 실패 시 retry_delay 초 쉬고 다시 시도합니다."""
    last = None
    for attempt in range(max(1, retries)):
        try:
            return fetch_feed(channel_id, timeout=timeout)
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                raise
        except Exception as e:  # noqa: BLE001
            last = e
        if attempt < retries - 1:
            time.sleep(retry_delay)
    raise last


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
            "_desc": desc,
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
    ap.add_argument("--rss-retries", type=int, default=2, help="RSS 503(속도 제한) 시 재시도 횟수")
    ap.add_argument("--rss-retry-delay", type=float, default=1.0, help="RSS 재시도 사이 대기(초)")
    args = ap.parse_args()

    old = load_existing(args.out)
    old_channels = old.get("channels", {})
    only = [x.strip() for x in args.only.split(",") if x.strip()]

    channels = {}
    failed = []
    ok_count = 0
    total_videos = 0
    total_signals = 0
    fallback_count = 0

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
            "ai_signals": [],
            "videos": [],
        }
        try:
            raw = fetch_feed_retry(uid, timeout=args.timeout, retries=args.rss_retries, retry_delay=args.rss_retry_delay)
            feed_title, videos = parse_feed(raw)
            if not videos:
                raise ValueError("RSS 응답에 영상이 없습니다")
            signals = detect_signals(videos)
            for v in videos:
                v.pop("_desc", None)
            entry["ok"] = True
            entry["feed_title"] = feed_title
            entry["ai_signals"] = signals
            entry["videos"] = videos
            ok_count += 1
            total_videos += len(videos)
            total_signals += len(signals)
        except Exception as e:  # noqa: BLE001 - RSS 실패 시: 기존 정상 데이터가 있으면 유지, 없으면 HTML 대체 수집
            msg = "{}: {}".format(type(e).__name__, str(e)[:160])
            prev = old_channels.get(cid_key)
            has_good_prev = bool(prev and prev.get("videos") and prev.get("source") != "html-fallback")
            rescued = False
            if not has_good_prev:
                try:
                    feed_title, videos = fetch_feed_html(uid, timeout=args.timeout)
                    if videos:
                        signals = detect_signals(videos)
                        entry["ok"] = True
                        entry["feed_title"] = feed_title
                        entry["ai_signals"] = signals
                        entry["videos"] = videos
                        entry["source"] = "html-fallback"
                        entry["rss_error"] = msg
                        ok_count += 1
                        total_videos += len(videos)
                        total_signals += len(signals)
                        fallback_count += 1
                        rescued = True
                except Exception as e2:  # noqa: BLE001
                    msg = "RSS {} / HTML {}: {}".format(msg, type(e2).__name__, str(e2)[:120])
            if rescued:
                channels[cid_key] = entry
                if idx < len(CHANNELS) - 1 and not only:
                    time.sleep(args.delay)
                continue
            entry["error"] = msg
            if prev and prev.get("videos"):
                # 실패한 채널은 기존 데이터를 유지하고 표시만 남깁니다.
                entry["videos"] = prev["videos"]
                entry["ai_signals"] = prev.get("ai_signals", [])
                entry["stale"] = True
                entry["last_ok_kst"] = prev.get("fetched_at_kst", "")
                entry["name"] = prev.get("name", name)
                if prev.get("source"):
                    entry["source"] = prev.get("source")
            failed.append({"id": cid_key, "name": name, "channel_id": uid, "error": msg})
        channels[cid_key] = entry
        if idx < len(CHANNELS) - 1 and not only:
            time.sleep(args.delay)

    if only:
        # 부분 갱신: 요약 값도 channels 기준으로 다시 계산
        data = dict(old)
        data["channels"] = channels
        data["updated_at_kst"] = now_kst()
        data["channel_count"] = len(CHANNELS)
        data["ok_count"] = sum(1 for v in channels.values() if v.get("ok"))
        data["video_count"] = sum(len(v.get("videos") or []) for v in channels.values())
        data["signal_count"] = sum(len(v.get("ai_signals") or []) for v in channels.values())
        data["html_fallback_count"] = sum(1 for v in channels.values() if v.get("ok") and v.get("source") == "html-fallback")
        data["failed"] = [{"id": k, "name": v.get("name", ""), "channel_id": v.get("channel_id", ""), "error": v.get("error", "")}
                          for k, v in channels.items() if not v.get("ok")]
    else:
        data = {
            "updated_at_kst": now_kst(),
            "timezone": "Asia/Seoul",
            "source": "YouTube 공개 RSS (videos.xml) · API 키 없음",
            "schedule_kst": "07:00 · 13:00 · 19:00",
            "channel_count": len(CHANNELS),
            "ok_count": ok_count,
            "video_count": total_videos,
            "signal_count": total_signals,
            "html_fallback_count": fallback_count,
            "failed": failed,
            "channels": channels,
        }
    save_atomic(args.out, data)
    print(
        "[fetch_videos] {} 저장 · 성공 {}/{}채널 · 영상 {}개 · 자동 감지 신호 {}건 · 실패 {}개 · HTML대체 {}개".format(
            args.out, ok_count, len(CHANNELS) if not only else len(only), total_videos, total_signals, len(failed), fallback_count
        )
    )
    for f in failed:
        print("  실패:", f["id"], f["error"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
