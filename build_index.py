"""저장소의 사례 HTML 파일을 읽어 index.html(첫 화면)을 다시 만듭니다.

실행:  python build_index.py

━━ 파일명 규칙 (새 사례부터) ━━
  {이름}-case-{암종}-{community|expert}-{YYYY-MM-DD}[-vN].html
  예) shawna-case-colon-cancer-community-2026-12-08.html
      jenni-case-ovarian-cancer-expert-2026-12-01-v3.html
  · 이름: 사례 주인공의 Given name 소문자
  · 암종: 영어 소문자·하이픈 (colon-cancer, NSCLC, ovarian-cancer …)
  · 같은 사례·같은 판(회원용/전문가용)이 여러 버전이면 -vN 숫자가 가장 큰 것을 씁니다
    (-vN이 없으면 v1로 봅니다).

━━ 새 사례를 올릴 때 ━━
  1. 위 규칙대로 이름 붙인 HTML을 저장소 맨 위에 넣기
  2. 아래 CASES에 그 사례(이름 = 파일명의 맨 앞 단어)를 한 줄 추가
       - 성별, 암종 분류, 대표 복용법, 병원 치료, 한 줄 요약, 검색어
  3. python build_index.py
  4. 화면에 "! " 로 시작하는 경고가 없으면 commit & push

  CASES에 없는 새 사례 파일이 있으면 경고를 띄우고, 카드에는 HTML의
  <title>을 쓰고 "분류 필요"로 표시해 일단 목록에는 넣습니다.

━━ 규칙에 맞지 않는 예전 파일 ━━
  LEGACY에 "파일명: (사례 id, 판)" 으로 적어 두면 함께 읽습니다.
  LEGACY에도 없고 규칙에도 맞지 않는 HTML은 사례가 아닌 것으로 보고 건너뜁니다
  (건너뛴 파일은 실행할 때 목록으로 보여 줍니다).
"""
import html
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent

# 암종 분류: [표시 이름, CSS 클래스]
TYPES = {
    "lung": ["폐암", "t-lung"],
    "colon": ["대장암", "t-colon"],
    "gyn": ["부인과암", "t-gyn"],
    "breast": ["유방암", "t-breast"],
    "blood": ["혈액암", "t-blood"],
    "other": ["그 밖의 암", "t-other"],
}

# 대표 복용법 (rx). 화면의 설명·출처도 여기서 바꿉니다.
RX = {
    "jt": {"name": "Joe Tippens 프로토콜",
           "desc": "펜벤다졸 222mg에 커큐민·CBD·비타민 E 등을 더한 복용법. 가장 널리 알려져 많은 사람이 여기서 시작합니다.",
           "src": "https://mycancerstory.rocks/81-2/"},
    "fp": {"name": "고용량 펜벤 Full Protocol",
           "desc": "「Fenbendazole - Cancer Support Group」의 문서. 펜벤다졸을 최대 1000mg 하루 2회까지 늘리고 MCP·TUDCA 등을 더합니다.",
           "src": "Full%20Protocol%20(2024)%20(1)%20(3).pdf"},
    "makis": {"name": "이버멕틴+펜벤다졸 (Makis 등)",
              "desc": "체중에 맞춘 이버멕틴과 펜벤다졸을 함께 쓰는 방식. Dr. William Makis의 프로토콜이 대표적입니다.",
              "src": ""},
    "coc": {"name": "Care Oncology Clinic 약 조합",
            "desc": "메트포르민·아토르바스타틴·메벤다졸·독시사이클린을 표준치료에 더하는 영국 클리닉의 조합.",
            "src": ""},
    "mcl": {"name": "Jane McLelland 대사 차단",
            "desc": "『How to Starve Cancer』를 바탕으로 암의 연료 경로를 여러 약으로 막는 접근.",
            "src": ""},
    "none": {"name": "복용 기록 없음 · 근거 정리",
             "desc": "주인공의 복용 기록 대신 치료 선택지와 근거 수준을 정리한 글.",
             "src": ""},
}

SEX = {"f": "여성", "m": "남성"}

# ── 사례 정보 ──────────────────────────────────────────────
# 키 = 사례 id (파일명의 맨 앞 단어, LEGACY에 적은 id)
#   who     화면에 보일 이름 (Given name)
#   sex     f | m      sex_note  덧붙임 (예: "딸")
#   type    TYPES의 키
#   rx      RX의 키 목록 (여러 개 가능)
#   cancer  카드의 암 이름      tx  병원 치료 한 줄
#   title   카드 제목 (비우면 회원용 HTML의 <title>에서 " — " 앞부분)
#   desc    한 줄 요약          drugs  검색어 (약 이름 한글·영어 등)
#   dx      진단 시점 "YYYY-MM" (월을 모르면 "YYYY")
#   last    최근 소식 시점 "YYYY-MM"
#   approx  True면 기간 앞에 "약"을 붙임   dx_label  진단 표시를 바꿀 때 (예: "2021년경")
#   span_label  진단→최근 소식 대신 보여 줄 글 (여러 사례, 질문 하나 등)
#   date    정리한 날. 파일명에 날짜가 없을 때만 적기 (YYYY-MM-DD)
#   expert_label  전문가용 버튼 글자를 바꿀 때
CASES = {
    "hera": dict(dx="2016-12", last="2025-03",
        who="헤라", sex="f", sex_note="딸", type="other", rx=["jt"],
        cancer="소아 뇌간종양 (고등급 신경교종)", tx="수술 · 방사선 25회 · 션트 수술",
        title="뽀삐에게 먼저, 그다음 딸에게",
        desc="카페 회원 헤라님이 반려견 뽀삐와 딸의 구충제 복용을 기록한 글을 날짜순으로 정리.",
        drugs="펜벤다졸 fenbendazole 이버멕틴 ivermectin 메벤다졸 mebendazole 뇌종양 뇌간 교종 역형성 성상세포종 anaplastic astrocytoma glioma 소아 강아지 뽀삐 한국"),
    "paul": dict(dx="2017-01", last="2026-12",
        who="Paul", sex="m", type="lung", rx=["jt"],
        cancer="ALK 양성 비소세포폐암 4기 (뇌 전이 17개)", tx="표적치료 크리조티닙 → 세리티닙 → 로라티닙 · 항암은 거절",
        title="모두가 기적이라 부른 5년, 우리는 노력이라고 읽습니다",
        desc="'두 달' 오판독 뒤 로라티닙과 펜벤을 함께 시작, 약 5년째 NED.",
        drugs="펜벤다졸 fenbendazole Panacur 파나쿠어 로라티닙 lorlatinib 크리조티닙 crizotinib 세리티닙 ceritinib ALK TKI 뇌 전이 오진 오판독 보스웰리아 포도씨 밀크시슬 커큐민 영국 NHS NED"),
    "shawna": dict(dx="2022-05", last="2026-12",
        who="Shawna", sex="f", type="colon", rx=["jt"],
        cancer="대장암 4기 (폐 전이)", tx="항암 6회 · 수술 2회",
        title="다시 자란 8개월이 있는 지도",
        desc="항암 6회, 8개월의 수술 지연, 수술 2회, 그리고 3년 5개월의 NED.",
        drugs="펜벤다졸 fenbendazole 커큐민 curcumin 베르베린 berberine 퀘르세틴 보스웰리아 레스베라트롤 비타민D 밀크시슬 터키테일 아스피린 Pathways FOLFIRINOX FOLFOX FOLFIRI 아바스틴 Avastin Signatera ctDNA NED 폐 전이"),
    "jenni": dict(dx="2025-06", last="2026-11",
        who="Jenni", sex="f", type="gyn", rx=["jt", "fp"],
        cancer="난소암(나팔관암)", tx="수술 · 추가 수술과 항암은 거절",
        title="갈림길이 있는 여정 지도",
        desc="수술 뒤 항암을 거절한 갈림길과 7개월째의 “완전히 깨끗함”.",
        drugs="펜벤다졸 fenbendazole MCP 변형 시트러스 펙틴 TUDCA 멜라토닌 DIM 비타민C 요오드 L-티로신 고압산소 HBOT 갑상선 항암 거부 Zahrah"),
    "ashley": dict(dx="2026-03", last="2026-11",
        who="Ashley", sex="f", type="gyn", rx=["jt"],
        cancer="자궁경부 신경내분비암 4기", tx="방사선 · 항암 (1·2차)",
        title="질문 노트 7장",
        desc="동시 병용 중 두 달 만에 맞은 NED.",
        drugs="펜벤다졸 fenbendazole JT 시스플라틴 cisplatin 에토포사이드 etoposide 탁솔 파클리탁셀 토포테칸 아바스틴 간 전이 폐 전이 NED"),
    "gbm": dict(span_label="1995~2019년 진단 · 여러 사례",
        who="교모세포종 생존자들", sex="m", sex_note="여러 명", type="other", rx=["coc"],
        cancer="교모세포종(GBM)", tx="수술 · 방사선 · 테모졸로마이드",
        title="교모세포종 장기 생존자들의 이야기",
        desc="Justus R. Hope가 모은 장기 생존 사례의 공통분모.",
        drugs="메트포르민 metformin 아토르바스타틴 atorvastatin 스타틴 메벤다졸 mebendazole 독시사이클린 doxycycline 클로로퀸 chloroquine 옵튠 Optune 테모졸로마이드 temozolomide 뇌종양 Justus Hope"),
    "frank": dict(dx="2018-10", last="2026-11",
        who="Frank", sex="m", type="lung", rx=["jt"],
        cancer="비소세포폐암 4기", tx="항암 · 면역항암 · 방사선",
        title="7년 뒤의 잔불",
        desc="유지요법 중 재발로 읽는 관해의 의미.",
        drugs="펜벤다졸 fenbendazole CBD 감마 비타민E 커큐민 curcumin 카보플라틴 알림타 키트루다 Keytruda 펨브롤리주맙 플라빅스 재발 관해 7년"),
    "leah": dict(dx="2023", last="2026-07", approx=True,
        who="Leah", sex="f", type="lung", rx=["jt"],
        cancer="비소세포폐암 4기", tx="항암 · 이전에 면역항암",
        title="갈아탄 기차",
        desc="시점을 나눠 읽는 병용 반응.",
        drugs="펜벤다졸 fenbendazole JT 키토 케톤 알칼리수 페메트렉시드 pemetrexed 젬시타빈 키트루다 NED"),
    "eduardo": dict(dx="2025-12", last="2026-12",
        who="Eduardo", sex="f", sex_note="어머니", type="gyn", rx=["makis"],
        cancer="장액성 자궁내막암 (2026-07 재발·전이)", tx="수술 · 완화 항암 (카보플라틴·파클리탁셀)",
        title="어머니를 위해 걸어온 길",
        desc="콜롬비아의 아들이 기록하고, 묻고, 공개한 어머니의 맞춤 프로토콜.",
        drugs="이버멕틴 ivermectin 펜벤다졸 fenbendazole 메벤다졸 mebendazole 카보플라틴 carboplatin 파클리탁셀 paclitaxel 키트루다 렌바티닙 하이드록시클로로퀸 아토르바스타틴 자궁내막암 콜롬비아 Always Hope"),
    "tonya": dict(span_label="2026.11 질문 · 딸의 진단 시점은 원문에 없음",
        who="Tonya", sex="f", sex_note="딸", type="breast", rx=["makis"],
        cancer="삼중음성 유방암", tx="호스피스 (딸)",
        title="Tonya의 질문과 두 이야기",
        desc="호스피스의 딸을 위한 안전 질문, 그리고 댓글 속 큰 증언들.",
        drugs="이버멕틴 ivermectin 펜벤다졸 fenbendazole 메벤다졸 Makis 호스피스 모르핀 간 전이 뇌 전이 TNBC 니코틴 바인더"),
    "hien": dict(dx="2026-09", last="2026-10",
        who="Hien", sex="m", type="lung", rx=["jt", "makis"],
        cancer="폐선암", tx="원문에는 검사만 (PET·MRI)",
        title="Hien의 폐암 한 달 기록",
        desc="그는 무엇을, 왜 하고 있을까?",
        drugs="이버멕틴 ivermectin 펜벤다졸 fenbendazole 단식 fasting 케톤 비타민D 비타민C 셀레늄 베르베린 DMSO 콜로이드 은 Makis 대만"),
    "shaira": dict(dx="2021", last="2026-10", approx=True, dx_label="2021년경",
        who="Shaira", sex="f", type="breast", rx=["mcl", "coc"],
        cancer="HER2 양성 유방암 4기", tx="수술 · 항암 · 표적치료",
        title="1%씩, 매일",
        desc="기여도를 분리할 수 없는 회복을 읽는 법.",
        drugs="Jane McLelland 맥클렐런드 COC 케어 온콜로지 탁소텔 docetaxel 엔허투 Enhertu 허셉틴 Herceptin 퍼제타 Perjeta 간헐적 단식 침술 기공 한방 NED 폐 전이"),
    "dale": dict(dx="2021-10", last="2026-10",
        who="Dale", sex="m", type="other", rx=["jt"],
        cancer="신장암 (폐 전이)", tx="항암·방사선 거부",
        title="Dale의 5년",
        desc="본인이 기록한 프로토콜과 댓글 정리.",
        drugs="펜벤다졸 fenbendazole 이버멕틴 ivermectin RSO 대마 Joe Tippens 오클라호마 관해 항암 거부"),
    "mike": dict(dx="2022-10", last="2026-10", approx=True, dx_label="2022 가을",
        who="Mike", sex="m", type="colon", rx=["makis"],
        cancer="대장암 4기", tx="수술 · 항암 · 표적치료",
        title="구충제와 대장암, 한 환자의 정직한 고백",
        desc="Dr. Roman의 영상 속 Mike 이야기.",
        drugs="펜벤다졸 fenbendazole 이버멕틴 ivermectin FOLFOX 벡티빅스 Vectibix panitumumab ctDNA Dr. Roman"),
    "julie": dict(dx="2026-02", last="2026-04",
        who="Julie", sex="f", type="blood", rx=["makis"],
        cancer="비호지킨 림프종", tx="관찰 대기 (Watch & Wait)",
        title="33일의 기적",
        desc="용도변경 약물 프로토콜과 줄리의 호전 사례.",
        drugs="이버멕틴 ivermectin 펜벤다졸 fenbendazole Makis 아미쉬 Amish 림프절 서비스 독"),
    "brittany": dict(dx="2023-11", last="2026-04",
        who="Brittany 남편", sex="m", type="other", rx=["none"],
        cancer="생식세포종양의 체세포 전환(육종)", tx="항암 · 수술",
        title="브리타니 님 남편 사례 정리",
        desc="사례 정리와 6축 통합 케이스 스터디.",
        drugs="이버멕틴 펜벤다졸 메벤다졸 케토제닉 근거 수준 구제 항암",
        expert_label="6축 통합판"),
}

# 파일명 규칙에 맞지 않는 예전 파일: 파일명 -> (사례 id, "community" | "expert")
LEGACY = {
    "ashley-cervical-cancer-case-community-2026-11-26-v2.html": ("ashley", "community"),
    "ashley-cervical-cancer-case-expert-2026-11-26-v2.html": ("ashley", "expert"),
    "shaira-HER2-breast-case-community-2026-10-24.html": ("shaira", "community"),
    "shaira-HER2-breast-case-expert-2026-10-24.html": ("shaira", "expert"),
    "dale-RCC-case-community-2026-10-17.html": ("dale", "community"),
    "gbm-survivors-hope-community-20261117.html": ("gbm", "community"),
    "gbm-survivors-hope-expert-20261117.html": ("gbm", "expert"),
    "mike-case-community.html": ("mike", "community"),
    "julie-nhl-recovery-case-study.html": ("julie", "community"),
    "Brittany_Husband_Case_Summary.html": ("brittany", "community"),
    "Brittany_Husband_Case_Summary_Ouroboros.html": ("brittany", "expert"),
}

# 사례가 아닌 HTML로 알고 있는 파일 (건너뛰어도 경고하지 않음)
NOT_CASES = {
    "index.html",
    "2026-12-17_eduardo_serous-endometrial-cancer_community-story_ko.html",
    "2026-12-17_eduardo_serous-endometrial-cancer_expert-analysis_ko.html",
    "2026-12-17_eduardo_serous-endometrial-cancer_overview_ko.html",
    "Ashley-cervical-cancer-muse-20261126.html",
    "Brittany_Husband_Case_Summary.html.html",
    "hien-lung-cancer-protocol-2026-hermes.html",
    "mike-case-community-v1.html",
    "mike-fenbendazole-ivermectin-story-2026 (2).html",
    "abbey-healing-community-intro.html",
    "authors-institutions-network-2026-11-11.html",
    "joe-tippens-live-qa-2026-11-18.html",
    "paper-reading-o3-cbd-mlt-community-2026-11-11.html",
    "paper-reading-o3-cbd-mlt-expert-2026-11-11.html",
    "pathway-reading-community-2026-11-14.html",
    "remission-what-we-dont-measure-20261112.html",
}

# 「함께 읽으면 좋은 글」 섹션: (파일, 제목, 설명)
READING = [
    ("pathway-reading-community-2026-11-14.html", "남의 투병기에서 ‘나의 내일’을 읽는 법",
     "사례를 시간 순서와 결정의 순간으로 나눠 읽기"),
    ("paper-reading-o3-cbd-mlt-community-2026-11-11.html", "증례 논문 읽는 법",
     "맛집 후기를 걸러 보듯 논문을 걸러 보는 5가지 질문"),
    ("remission-what-we-dont-measure-20261112.html", "관해 기간에 우리가 재지 않는 것",
     "7년 관해 뒤 재발한 기록과 새 논문을 함께"),
    ("authors-institutions-network-2026-11-11.html", "저자와 치료 기관의 관계",
     "증례 논문의 저자들은 어떤 기관에 속해 있나"),
    ("joe-tippens-live-qa-2026-11-18.html", "Joe Tippens 라이브 Q&amp;A 정리",
     "2026년 11월 18일 · 많은 사례의 출발점이 된 복용법"),
    ("abbey-healing-community-intro.html", "Abbey의 도서관 — My Healing Community",
     "호주 환우가 만든 통합 종양학 자료 도서관 소개"),
]

NAME_RE = re.compile(
    r"^(?P<id>[a-z]+)-case-(?:(?P<cancer>.+)-)?(?P<reg>community|expert)"
    r"-(?P<date>\d{4}-\d{2}-\d{2})(?:-v(?P<v>\d+))?\.html$", re.I)
LEGACY_DATE_RE = re.compile(r"(\d{4})-?(\d{2})-?(\d{2})")


def ym(v):
    """"2022-05" -> (2022, 5), "2023" -> (2023, None)"""
    p = v.split("-")
    return int(p[0]), (int(p[1]) if len(p) > 1 else None)


def span(meta):
    """카드에 보일 '진단 → 최근 소식 · 기간' 한 줄과, 정렬용 개월 수."""
    if meta.get("span_label"):
        return meta["span_label"], -1
    if not meta.get("dx") or not meta.get("last"):
        return "", -1
    (y1, m1), (y2, m2) = ym(meta["dx"]), ym(meta["last"])
    approx = meta.get("approx") or m1 is None or m2 is None
    months = (y2 - y1) * 12 + ((m2 or 6) - (m1 or 6))
    yrs, mos = divmod(max(months, 0), 12)
    dur = ((f"{yrs}년" if yrs else "") + (f" {mos}개월" if mos else "")).strip() or "1개월 미만"
    if approx and months >= 12:
        dur = f"약 {round(months / 12)}년"
    elif approx:
        dur = "약 " + dur
    fmt = lambda y, m: f"{y}.{m}" if m else f"{y}"
    dx = meta.get("dx_label") or fmt(y1, m1)
    return f"{dx} 진단 → {fmt(y2, m2)} 최근 소식 · {dur}", months


def read_title(path: Path) -> str:
    t = path.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"<title>(.*?)</title>", t, re.S)
    return html.unescape(m.group(1)).strip() if m else path.stem


def collect():
    """사례 id -> {"community": (version, date, file), "expert": ...}"""
    found = defaultdict(dict)
    skipped = []
    for p in sorted(ROOT.glob("*.html")):
        name = p.name
        m = NAME_RE.match(name)
        if m:
            cid, reg = m["id"].lower(), m["reg"].lower()
            ver, date = int(m["v"] or 1), m["date"]
        elif name in LEGACY:
            cid, reg = LEGACY[name]
            d = LEGACY_DATE_RE.search(name)
            ver, date = 1, (f"{d[1]}-{d[2]}-{d[3]}" if d else "")
        else:
            if name not in NOT_CASES:
                skipped.append(name)
            continue
        old = found[cid].get(reg)
        if old is None or (ver, date) > (old[0], old[1]):
            found[cid][reg] = (ver, date, name)
    return found, skipped


def map_svg(items):
    """암종별 칸 안에 이름 알약을 두 개씩 놓은 세로 지도."""
    colors = {"lung": ("#dbeafe", "#1e40af", "#93c5fd"), "colon": ("#fef3c7", "#b45309", "#fcd34d"),
              "gyn": ("#ffe4e6", "#be123c", "#fda4af"), "breast": ("#fce7f3", "#9d174d", "#f9a8d4"),
              "blood": ("#ccfbf1", "#134e4a", "#5eead4"), "other": ("#ede9fe", "#5b21b6", "#c4b5fd")}
    out, y = [], 8
    for t in TYPES:
        cs = [c for c in items if c["type"] == t]
        if not cs:
            continue
        rows = (len(cs) + 1) // 2
        h = 44 + rows * 40
        bg, ink, stroke = colors[t]
        out.append(f'<rect x="8" y="{y}" width="344" height="{h}" rx="12" fill="{bg}"/>')
        out.append(f'<text x="22" y="{y + 24}" font-weight="900" font-size="14" fill="{ink}">{TYPES[t][0]}</text>')
        for i, c in enumerate(cs):
            px, py = 22 + (i % 2) * 160, y + 36 + (i // 2) * 40
            label = html.escape(c["who"] + (f' · {c["short"]}' if c.get("short") else ""))
            out.append(f'<a href="{c["c"]}"><rect x="{px}" y="{py}" width="150" height="32" rx="16" fill="#fff" stroke="{stroke}"/>'
                       f'<text x="{px + 75}" y="{py + 21}" text-anchor="middle" font-size="13" font-weight="700" fill="#1f2933">{label}</text></a>')
        y += h + 8
    out.append(f'<text x="22" y="{y + 14}" font-size="11" fill="#5b6b64">이름은 개인정보 보호를 위해 Given name만 씁니다</text>')
    y += 26
    return (f'<svg viewBox="0 0 360 {y}" role="img" aria-label="암종별 사례 지도" '
            f'font-family="Noto Sans KR, sans-serif">\n' + "\n".join(out) + "\n</svg>")


def main() -> None:
    found, skipped = collect()
    items, warnings = [], []
    for cid, regs in found.items():
        if "community" not in regs and "expert" not in regs:
            continue
        meta = CASES.get(cid)
        main_file = (regs.get("community") or regs.get("expert"))[2]
        date = (regs.get("community") or regs.get("expert"))[1]
        if meta is None:
            warnings.append(f"CASES에 없음 → '분류 필요' 카드로 넣음: {cid} ({main_file})")
            meta = dict(who=cid.capitalize(), sex="", type="other", rx=[], cancer="분류 필요",
                        tx="", title=read_title(ROOT / main_file).split(" — ")[0], desc="", drugs="")
        if "community" not in regs:
            warnings.append(f"회원용 파일이 없음 (전문가용만 연결): {cid}")
        items.append({
            "date": meta.get("date") or date,
            "who": meta["who"], "sex": meta.get("sex", ""), "sexNote": meta.get("sex_note", ""),
            "type": meta["type"], "rx": meta["rx"], "cancer": meta["cancer"], "tx": meta["tx"],
            "title": meta.get("title") or read_title(ROOT / main_file).split(" — ")[0],
            "desc": meta["desc"], "drugs": meta["drugs"],
            "c": main_file, "e": regs["expert"][2] if "expert" in regs and "community" in regs else "",
            "eLabel": meta.get("expert_label", ""),
            "span": span(meta)[0], "months": span(meta)[1],
            "short": {"gyn": meta["cancer"].split()[0].replace("(나팔관암)", "")}.get(meta["type"], ""),
        })
    for cid in CASES:
        if cid not in found:
            warnings.append(f"CASES에 있지만 파일을 못 찾음: {cid}")
    # 최신순 (날짜 없는 것은 맨 뒤)
    items.sort(key=lambda x: x["date"] or "0000", reverse=True)

    js = json.dumps([{k: v for k, v in it.items() if k != "short"} for it in items],
                    ensure_ascii=False, indent=1)
    reading = "\n".join(
        f'      <a class="m" href="{f}"><b>{t}</b><span>{d}</span></a>'
        for f, t, d in READING if (ROOT / f).exists())
    page = (TEMPLATE
            .replace("__CASES_JS__", js)
            .replace("__MAP_SVG__", map_svg(items))
            .replace("__READING_HTML__", reading)
            .replace("__COUNT__", str(len(items)))
            .replace("__TYPES_JS__", json.dumps(TYPES, ensure_ascii=False))
            .replace("__RX_JS__", json.dumps(RX, ensure_ascii=False))
            .replace("__SEX_JS__", json.dumps(SEX, ensure_ascii=False)))
    (ROOT / "index.html").write_text(page, encoding="utf-8")
    print(f"index.html: 사례 {len(items)}개")
    for it in items:
        print(f"  {it['date'] or '----------'}  {it['who']:<12} {it['c']}" + (f"  +  {it['e']}" if it["e"] else ""))
    for w in warnings:
        print("  ! " + w)
    for s in skipped:
        print("  ! 사례도 LEGACY도 NOT_CASES도 아니라 건너뜀: " + s)
    for f, _, _ in READING:
        if not (ROOT / f).exists():
            print("  ! READING의 파일이 없음: " + f)


TEMPLATE = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light">
<meta name="description" content="히포크라테스의 친구들 — 해외 환우들의 호전·투병 사례를 원문 그대로, 시간 순서대로 정리한 분석집">
<link rel="icon" href="data:,">
<title>해외 사례 분석집 | 히포크라테스의 친구들</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700;900&family=Noto+Serif+KR:wght@700;900&display=swap" rel="stylesheet">
<style>
:root{
  --ink:#1f2933; --muted:#5b6b64; --line:#d9e2de; --surface2:#f3f4f6;
  --teal:#0f766e; --teal-bg:#ccfbf1; --teal-ink:#134e4a;
  --amber:#b45309; --amber-bg:#fef3c7;
  --rose:#be123c; --rose-bg:#ffe4e6;
  --blue:#1e40af; --blue-bg:#dbeafe;
  --violet:#5b21b6; --violet-bg:#ede9fe;
  --radius:14px;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:#fff;overflow-x:hidden;color:var(--ink);font-family:"Noto Sans KR",-apple-system,"Malgun Gothic",sans-serif;line-height:1.65;word-break:keep-all}
a{color:var(--teal);text-decoration:none} a:hover{text-decoration:underline}
a:focus-visible,button:focus-visible{outline:3px solid var(--teal);outline-offset:3px;border-radius:6px}
.wrap{max-width:1060px;margin:0 auto;padding:28px 18px 56px}
h1{font-family:"Noto Serif KR",serif;font-size:2rem;line-height:1.25;margin:0 0 6px}
.sub{color:var(--muted);margin:0 0 14px}
.note{background:#fffbeb;border-left:4px solid #f0b429;padding:10px 14px;font-size:.92rem;border-radius:0 8px 8px 0;color:#451a03}
nav.toc{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0 8px}
nav.toc a{background:#fff;border:1px solid var(--line);border-radius:999px;padding:12px 16px;min-height:44px;display:inline-flex;align-items:center;font-size:.9rem;color:var(--ink);font-weight:700}
section{margin-top:38px}
h2{font-family:"Noto Serif KR",serif;font-size:1.45rem;margin:0 0 6px;border-bottom:2px solid var(--ink);padding-bottom:8px}
h2 .no{color:var(--teal)}
.lead{color:var(--muted);margin:8px 0 16px;font-size:.96rem}
/* map */
.map-box{border:1px solid #e5e7eb;border-radius:16px;padding:10px;background:#fff}
.map-box svg{width:100%;max-width:620px;height:auto;display:block;margin:0 auto}
.map-box a text{cursor:pointer}
.map-box a:hover rect{stroke:var(--teal);stroke-width:2.5}
/* chips */
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}
.chip{border:1px solid var(--line);background:#fff;color:var(--ink);border-radius:999px;padding:10px 14px;min-height:44px;font:inherit;font-size:.88rem;font-weight:700;cursor:pointer}
.chip.on{background:var(--teal);color:#fff;border-color:var(--teal)}
/* cards */
.cards{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:680px){.cards{grid-template-columns:1fr} h1{font-size:1.6rem}}
.card{background:#fff;border:1px solid var(--line);border-radius:var(--radius);padding:16px;display:flex;flex-direction:column}
.card .top{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-bottom:4px}
.card time{color:var(--muted);font-variant-numeric:tabular-nums;font-size:.85rem}
.card h3{margin:2px 0 4px;font-size:1.05rem;line-height:1.45;font-family:"Noto Serif KR",serif}
.card .who{font-weight:900;font-size:1.25rem;font-family:"Noto Serif KR",serif}
.card p{margin:0 0 10px;color:var(--muted);font-size:.92rem}
.card .btns{margin-top:auto;display:flex;gap:8px;flex-wrap:wrap}
.btn{display:inline-flex;align-items:center;min-height:44px;padding:10px 14px;border-radius:10px;font-weight:700;font-size:.9rem;border:1px solid var(--line);color:var(--ink);background:#fff}
.btn.c{background:#FBF6EC;border-color:#E7CF9F;color:#7a4f0f}
.btn.e{background:#151A23;border-color:#151A23;color:#E6E9EF}
.btn:hover{text-decoration:none;filter:brightness(.97)}
.badge{display:inline-block;border-radius:999px;padding:2px 10px;font-size:.76rem;font-weight:800}
.t-lung{background:var(--blue-bg);color:var(--blue)}
.t-colon{background:var(--amber-bg);color:var(--amber)}
.t-gyn{background:var(--rose-bg);color:var(--rose)}
.t-breast{background:#fce7f3;color:#9d174d}
.t-other{background:var(--violet-bg);color:var(--violet)}
.t-blood{background:var(--teal-bg);color:var(--teal-ink)}
.hidden{display:none!important}
.search{position:relative;margin:0 0 12px}
.search input{width:100%;min-height:50px;border:2px solid var(--line);border-radius:12px;padding:12px 14px 12px 44px;font:inherit;font-size:1rem}
.search input:focus{outline:none;border-color:var(--teal)}
.search svg{position:absolute;left:14px;top:15px;width:20px;height:20px}
.flabel{font-size:.82rem;font-weight:700;color:var(--muted);margin:10px 0 6px}
.rx{display:flex;flex-wrap:wrap;gap:5px;margin:0 0 8px}
.rtag{border-radius:6px;padding:1px 8px;font-size:.76rem;font-weight:700;border:1px solid}
.r-jt{color:#7a4f0f;border-color:#E7CF9F;background:#FBF6EC}
.r-fp{color:#9a3412;border-color:#fdba74;background:#fff7ed}
.r-makis{color:#1e40af;border-color:#93c5fd;background:#eff6ff}
.r-coc{color:#065f46;border-color:#6ee7b7;background:#ecfdf5}
.r-mcl{color:#6b21a8;border-color:#d8b4fe;background:#faf5ff}
.r-none{color:#475569;border-color:#cbd5e1;background:#f8fafc}
.tx{font-size:.84rem;color:var(--ink);margin:0 0 8px}
.tx b{color:var(--muted);font-weight:700}
.count{font-size:.9rem;color:var(--muted);margin:4px 0 10px}
.rgroup{border:1px solid var(--line);border-radius:var(--radius);padding:16px;margin-bottom:12px}
.rgroup h3{margin:0 0 4px;font-size:1.05rem}
.rgroup p{margin:0 0 8px;color:var(--muted);font-size:.9rem}
.rgroup ul{margin:0;padding-left:18px;font-size:.93rem}
.sex{border-radius:999px;padding:2px 9px;font-size:.76rem;font-weight:700;border:1px solid var(--line);color:var(--ink);background:#fff}
.s-f::before{content:"♀ ";color:#be123c}.s-m::before{content:"♂ ";color:#1e40af}
.span{display:inline-block;background:#f0fdfa;border:1px solid #99f6e4;color:#134e4a;border-radius:8px;padding:4px 10px;font-size:.86rem;font-weight:700;margin:2px 0 8px}
.span::before{content:"📅 "}
.made{margin-top:10px;font-size:.76rem;color:#8a978f;text-align:right}
mark{background:#fef08a;padding:0 1px}
/* grouped */
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
@media(max-width:820px){.grid3{grid-template-columns:1fr}}
.group{border:1px solid var(--line);border-radius:var(--radius);padding:16px}
.group h3{margin:0 0 6px;font-size:1.05rem}
.group ul{margin:0;padding-left:18px;font-size:.93rem}
.group li{margin:4px 0}
.group .muted{color:var(--muted);font-size:.85rem}
/* method */
.method{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:680px){.method{grid-template-columns:1fr}}
.m{border:1px solid var(--line);border-left:5px solid var(--teal);border-radius:12px;padding:14px 16px}
.m b{display:block;margin-bottom:2px}
.m span{color:var(--muted);font-size:.9rem}
/* principles */
.principles{counter-reset:p;list-style:none;padding:0;margin:0}
.principles li{counter-increment:p;position:relative;padding:12px 14px 12px 52px;border-bottom:1px dashed var(--line)}
.principles li::before{content:counter(p);position:absolute;left:12px;top:12px;width:28px;height:28px;border-radius:50%;background:var(--teal);color:#fff;font-weight:900;display:flex;align-items:center;justify-content:center;font-size:.9rem}
footer{margin-top:44px;color:var(--muted);font-size:.85rem;border-top:1px solid var(--line);padding-top:16px}
@media print{nav.toc,.chips{display:none}}
</style>
</head>
<body>
<!-- 이 파일은 build_index.py가 만듭니다. 직접 고치지 마세요. 사례 정보는 build_index.py의 CASES, 읽을거리는 READING을 고친 뒤 python build_index.py 를 실행합니다. -->
<div class="wrap">

  <h1>해외 사례 분석집</h1>
  <p class="sub">히포크라테스의 친구들 — 해외 환우들의 기록을 <b>원문 그대로, 시간 순서대로</b> 따라갑니다 · 사례 __COUNT__개</p>
  <p class="note">한 사람의 기록은 한 사람의 기록입니다. 같은 선택이 같은 결과를 가져온다는 뜻이 아니며, 의학적 조언이 아닙니다. 치료 결정은 반드시 담당 의료진과 상의하세요.</p>

  <nav class="toc" aria-label="섹션 바로가기">
    <a href="#find">1. 찾기</a><a href="#map">2. 사례 지도</a><a href="#regimen">3. 복용법별</a><a href="#cancer">4. 암종별</a><a href="#method">5. 읽는 법</a><a href="#principles">6. 정리 원칙</a>
  </nav>

  <!-- 1. 찾기 -->
  <section id="find">
    <h2><span class="no">1.</span> 사례 찾기</h2>
    <p class="lead">약 이름, 암 이름, 사람 이름 무엇으로든 찾을 수 있습니다. 예: <b>이버멕틴</b>, <b>폐 전이</b>, <b>NED</b>, <b>Tippens</b>, <b>항암 거부</b>. 카드마다 진단 시점과 최근 소식, 그 사이의 기간을 함께 적었습니다. 아래 버튼으로 복용법·암종·성별을 함께 걸러 볼 수도 있습니다.</p>
    <div class="search"><svg viewBox="0 0 24 24" fill="none" stroke="#5b6b64" stroke-width="2.4" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg><input id="q" type="search" placeholder="약·암·이름으로 찾기 (예: 이버멕틴, 대장암, Frank)" aria-label="사례 검색"></div>
    <div class="flabel">대표 복용법</div>
    <div class="chips" id="rchips" aria-label="복용법으로 걸러 보기"></div>
    <div class="flabel">암종</div>
    <div class="chips" id="chips" aria-label="암종으로 걸러 보기"></div>
    <div class="flabel">성별</div>
    <div class="chips" id="schips" aria-label="성별로 걸러 보기"></div>
    <div class="flabel">순서</div>
    <div class="chips" id="sortchips"><button type="button" class="chip on" data-s="made">최신 정리순</button><button type="button" class="chip" data-s="long">경과 기간 긴 순</button></div>
    <div class="count" id="count" aria-live="polite"></div>
    <div class="cards" id="list"></div>
    <p class="small" style="color:var(--muted);font-size:.85rem;margin-top:10px">카드는 최신순입니다. <span class="btn c" style="min-height:0;padding:2px 8px">회원용</span>은 쉬운 말과 그림으로, <span class="btn e" style="min-height:0;padding:2px 8px">전문가용</span>은 날짜·용량·근거 수준까지 자세히 다룹니다.</p>
  </section>

  <!-- 2. 사례 지도 -->
  <section id="map">
    <h2><span class="no">2.</span> 사례 지도</h2>
    <p class="lead">어떤 암, 어떤 사람의 이야기가 있는지 한눈에 봅니다. 이름을 누르면 회원용 글로 갑니다.</p>
    <div class="map-box">
      __MAP_SVG__
    </div>
  </section>

  <!-- 3. 복용법별 -->
  <section id="regimen">
    <h2><span class="no">3.</span> 대표 복용법별</h2>
    <p class="lead">사례 주인공들이 어떤 복용법에서 출발했는지로 나눴습니다. 대부분 <b>병원 치료 위에</b> 이 복용법을 더했고, 한 사람이 여러 복용법을 거치기도 합니다(예: Joe Tippens로 시작해 다른 프로토콜로 옮겨 감). 각 복용법은 사례 속 기록을 분류하기 위한 이름이며 권하는 것이 아닙니다.</p>
    <div id="rgroups"></div>
  </section>

  <!-- 4. 암종별 -->
  <section id="cancer">
    <h2><span class="no">4.</span> 암종별</h2>
    <p class="lead">내 암, 가족의 암부터 찾아보는 길입니다.</p>
    <div class="grid3" id="groups"></div>
  </section>

  <!-- 4. 읽는 법 -->
  <section id="method">
    <h2><span class="no">5.</span> 함께 읽으면 좋은 글 — 사례를 읽는 법</h2>
    <p class="lead">남의 투병기를 ‘따라 할 정답’이 아니라 ‘나의 질문을 만드는 재료’로 읽기 위한 글들입니다.</p>
    <div class="method">
__READING_HTML__
    </div>
  </section>

  <!-- 5. 원칙 -->
  <section id="principles">
    <h2><span class="no">6.</span> 이 분석집의 정리 원칙</h2>
    <ol class="principles">
      <li><b>원문 그대로.</b> 사례 주인공의 글은 비판하거나 빼거나 덧붙여 해석하지 않습니다. 본인이 적은 용량도 감추지 않고 ‘본인의 기록’으로 보여 줍니다.</li>
      <li><b>표준치료 + 보완 시도.</b> 대부분의 사례는 수술·항암 같은 병원 치료 위에 보완 시도를 더한 이야기입니다. 그 구조가 보이도록 나눠 적습니다.</li>
      <li><b>시간 순서로.</b> 진단, 치료, 갈림길, 결과를 날짜 순서대로 놓아, 각 결정이 어느 시점에 있었는지 보이게 합니다.</li>
      <li><b>원문과 해석을 나눔.</b> 정리자의 추정은 「정리자 추정 · 꿈많은사람2」, AI의 배경 설명은 「AI 클로드 주석」으로 따로 표시합니다.</li>
      <li><b>개인정보 보호.</b> 모든 사람은 Given name만 적고, 겹치는 이름은 ①②로 나눕니다.</li>
      <li><b>판단은 읽는 분의 몫.</b> 결정은 담당 의사와 함께 내리고, 이 글들은 진료실에 들고 갈 더 좋은 질문을 만드는 데 쓰세요.</li>
    </ol>
  </section>

  <footer>히포크라테스의 친구들 · 해외 사례 분석집 · 정리 꿈많은사람2<br>이 파일은 build_index.py가 만듭니다. 직접 고치지 말고 build_index.py를 고친 뒤 다시 실행하세요.</footer>
</div>

<script>
// CASES는 build_index.py가 채웁니다.
var SEX=__SEX_JS__;
var TYPES=__TYPES_JS__;
var RX=__RX_JS__;
var CASES=__CASES_JS__;
function esc(t){return String(t).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function card(x){
  var t=TYPES[x.type];
  var rx=x.rx.map(function(r){return '<span class="rtag r-'+r+'">'+RX[r].name+'</span>'}).join('');
  var b='<a class="btn c" href="'+x.c+'">회원용 →</a>'+(x.e?'<a class="btn e" href="'+x.e+'">'+(x.eLabel||'전문가용')+' →</a>':'');
  return '<article class="card" data-type="'+x.type+'" data-rx="'+x.rx.join(' ')+'" data-sex="'+x.sex+'"><div class="top"><span class="badge '+t[1]+'">'+esc(x.cancer)+'</span>'+(x.sex?'<span class="sex s-'+x.sex+'">'+SEX[x.sex]+(x.sexNote?' · '+x.sexNote:'')+'</span>':'')+'</div><div class="who">'+esc(x.who)+'</div><h3>'+esc(x.title)+'</h3>'+(x.span?'<div class="span">'+esc(x.span)+'</div>':'')+'<p>'+esc(x.desc)+'</p><div class="rx">'+rx+'</div><div class="tx"><b>병원 치료</b> '+esc(x.tx)+'</div><div class="btns">'+b+'</div>'+(x.date?'<div class="made">정리 '+x.date+'</div>':'')+'</article>';
}
var list=document.getElementById('list'); list.innerHTML=CASES.map(card).join('');
var cards=[].slice.call(list.querySelectorAll('.card'));
var hay=CASES.map(function(x){return [x.who,x.cancer,x.title,x.desc,x.tx,x.drugs,TYPES[x.type][0],SEX[x.sex]||'',x.sexNote||''].concat(x.rx.map(function(r){return RX[r].name})).join(' ').toLowerCase()});
var state={type:'all',rx:'all',sex:'all',q:''};
function chipRow(el,keys,labels,counts,key){
  el.innerHTML=keys.map(function(k){return '<button type="button" class="chip'+(k==='all'?' on':'')+'" data-k="'+k+'">'+labels(k)+' '+counts(k)+'</button>'}).join('');
  el.addEventListener('click',function(ev){var btn=ev.target.closest('.chip');if(!btn)return;state[key]=btn.dataset.k;el.querySelectorAll('.chip').forEach(function(c){c.classList.toggle('on',c===btn)});apply();});
}
var tkeys=['all'].concat(Object.keys(TYPES).filter(function(k){return CASES.some(function(c){return c.type===k})}));
var rkeys=['all'].concat(Object.keys(RX).filter(function(k){return CASES.some(function(c){return c.rx.indexOf(k)>-1})}));
chipRow(document.getElementById('chips'),tkeys,function(k){return k==='all'?'전체':TYPES[k][0]},function(k){return k==='all'?CASES.length:CASES.filter(function(c){return c.type===k}).length},'type');
chipRow(document.getElementById('rchips'),rkeys,function(k){return k==='all'?'전체':RX[k].name},function(k){return k==='all'?CASES.length:CASES.filter(function(c){return c.rx.indexOf(k)>-1}).length},'rx');
chipRow(document.getElementById('schips'),['all','f','m'],function(k){return k==='all'?'전체':SEX[k]},function(k){return k==='all'?CASES.length:CASES.filter(function(c){return c.sex===k}).length},'sex');
document.getElementById('sortchips').addEventListener('click',function(ev){var btn=ev.target.closest('.chip');if(!btn)return;
  this.querySelectorAll('.chip').forEach(function(c){c.classList.toggle('on',c===btn)});
  var idx=cards.map(function(_,i){return i});
  if(btn.dataset.s==='long')idx.sort(function(a,b){return CASES[b].months-CASES[a].months});
  idx.forEach(function(i){list.appendChild(cards[i])});});
function apply(){
  var terms=state.q.toLowerCase().split(/\s+/).filter(Boolean),n=0;
  cards.forEach(function(el,i){var x=CASES[i];
    var ok=(state.type==='all'||x.type===state.type)&&(state.rx==='all'||x.rx.indexOf(state.rx)>-1)&&(state.sex==='all'||x.sex===state.sex)&&terms.every(function(t){return hay[i].indexOf(t)>-1});
    el.classList.toggle('hidden',!ok); if(ok)n++;});
  document.getElementById('count').textContent=(state.q||state.type!=='all'||state.rx!=='all'||state.sex!=='all')?(n+'개 사례'+(n?'':' — 다른 말로 찾아보세요')):'';
}
document.getElementById('q').addEventListener('input',function(e){state.q=e.target.value.trim();apply();});
// 복용법별
document.getElementById('rgroups').innerHTML=rkeys.slice(1).map(function(k){var cs=CASES.filter(function(c){return c.rx.indexOf(k)>-1});var r=RX[k];
  return '<div class="rgroup"><h3><span class="rtag r-'+k+'">'+r.name+'</span> '+cs.length+'편</h3><p>'+r.desc+(r.src?' · <a href="'+r.src+'">출처</a>':'')+'</p><ul>'+cs.map(function(c){return '<li><a href="'+c.c+'">'+esc(c.who)+'</a> <span style="color:var(--muted);font-size:.85rem">· '+(SEX[c.sex]?SEX[c.sex]+' · ':'')+esc(c.cancer)+' · '+esc(c.tx)+(c.months>0?' · '+esc(c.span.split(' · ').pop()):'')+'</span></li>'}).join('')+'</ul></div>'}).join('');
// 암종별
document.getElementById('groups').innerHTML=tkeys.slice(1).map(function(k){var cs=CASES.filter(function(c){return c.type===k});
  return '<div class="group"><h3><span class="badge '+TYPES[k][1]+'">'+TYPES[k][0]+'</span> '+cs.length+'편</h3><ul>'+cs.map(function(c){return '<li><a href="'+c.c+'">'+esc(c.who)+'</a> <span class="muted">· '+(SEX[c.sex]?SEX[c.sex]+' · ':'')+esc(c.cancer)+'</span></li>'}).join('')+'</ul></div>'}).join('');
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
