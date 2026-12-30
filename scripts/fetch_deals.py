#!/usr/bin/env python3
"""특가 항공권 수집 스크립트 (표준 라이브러리만 사용).

출처:
  - 땡처리닷컴 오늘오픈 목록 (HTML)
  - 모두투어 공동구매(할인항공) 공개 API
  - 대한항공 프로모션 목록 (봇 차단 시 실패로 기록하고 이전 데이터 유지)

원칙:
  - 요청 간격을 두고, 403/429 등 차단 응답이 오면 우회하지 않고 중단한다.
  - 한 출처가 실패하면 그 출처의 이전 데이터를 그대로 유지하고(stale 표시),
    전체 data.json을 빈 값으로 덮어쓰지 않는다.
  - 모두투어 가격은 항공료+유류할증료+제세공과금 총액으로 저장한다.
"""
import base64
import datetime
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data.json"
USER_AGENT = "Mozilla/5.0 (compatible; flight-deals-public/0.1; +https://github.com/)"
REQUEST_INTERVAL = 0.7  # seconds between requests to the same site
KST = datetime.timezone(datetime.timedelta(hours=9))

CAPITAL_DEPARTURES = {"ICN", "GMP"}

# 도착 공항 코드 -> 지역 (필터용). 없는 코드는 '기타'.
REGION_BY_CODE = {}
for _region, _codes in {
    "일본": "NRT HND KIX FUK CTS NGO OKA SDJ KMJ HIJ UKB OIT MYJ TAK KOJ ASJ HKD AOJ FSZ IBR",
    "동남아": "DAD CXR SGN HAN PQC BKK DMK HKT CNX CEI MNL CEB KLO TAG PPS DPS CGK SUB KUL PEN SIN BWN VTE LPQ RGN PNH REP BTH MDC",
    "중국·대만·홍콩": "PEK PKX PVG SHA CAN SZX HKG TPE TSA KHH RMQ XMN FOC TAO DLC HRB SHE YNJ CKG TFU XIY HGH NKG TSN CSX CGQ KMG SYX HAK MFM YNJ",
    "괌·사이판·남태평양": "GUM SPN ROR NAN",
    "유럽": "LHR CDG FRA MCO FCO MXP VIE PRG AMS BUD LIS IST BCN MAD ZRH MUC BER HEL CPH ARN OSL DUB",
    "미주": "LAX JFK EWR SFO SEA HNL ORD DFW ATL IAD BOS YVR YYZ YYC",
    "오세아니아": "SYD MEL BNE PER AKL",
    "중동·기타": "DXB DOH AUH DEL BOM CMB KTM UBN TAS ALA",
}.items():
    for _c in _codes.split():
        REGION_BY_CODE[_c] = _region

CONTINENT_REGION = {
    "ASIA": "동남아",
    "JPN": "일본",
    "CHI": "중국·대만·홍콩",
    "EUR": "유럽",
    "AMCA": "미주",
    "SOPA": "괌·사이판·남태평양",
}


class SourceError(Exception):
    pass


def now_iso():
    return datetime.datetime.now(KST).isoformat(timespec="seconds")


def http_get(url, headers=None, timeout=25):
    req_headers = {
        "User-Agent": USER_AGENT,
        "Accept-Language": "ko-KR,ko;q=0.9",
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    last_error = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            # 403/429 등은 차단으로 보고 우회하지 않는다.
            raise SourceError(f"HTTP {e.code} {e.reason} ({url.split('?')[0]})") from e
        except (urllib.error.URLError, ConnectionError) as e:
            last_error = e
            if attempt == 0:
                time.sleep(3)
    raise SourceError(f"연결 실패: {last_error} ({url.split('?')[0]})")


def clean_text(fragment):
    text = re.sub(r"<[^>]+>", " ", fragment or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_price(text):
    m = re.search(r"([\d,]+)\s*원", text or "")
    return int(m.group(1).replace(",", "")) if m else None


def yyyymmdd_to_iso(s):
    s = re.sub(r"\D", "", s or "")
    if len(s) == 8:
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return None


# ---------------------------------------------------------------- 땡처리닷컴
TTANG_LIST_URL = "https://www.ttang.com/ttangair/search/discount/index.do"


def fetch_ttang():
    deals = []
    page = 1
    while page <= 10:
        url = f"{TTANG_LIST_URL}?page={page}&scale=20"
        _, body = http_get(url)
        text = body.decode("utf-8", errors="replace")
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S)
        found = 0
        for row in rows:
            link = re.search(
                r'data-minimumCnt="(?P<min>\d+)"[^>]*data-depCity="(?P<dep>[A-Z]{3})"'
                r'[^>]*data-airlineCode="(?P<arr>[A-Z]{3})"[^>]*data-masterId="(?P<mid>[^"]+)"'
                r'[^>]*data-fromSupplyDt="(?P<from>\d{8})"[^>]*data-toSupplyDt="(?P<to>\d{8})"',
                row,
            )
            if not link:
                continue
            cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
            if len(cells) < 7:
                continue
            dep_name = clean_text(cells[0])
            arr_name = clean_text(cells[1])
            airline = clean_text(cells[2])
            price = parse_price(clean_text(cells[6]))
            if price is None:
                continue
            dep, arr = link.group("dep"), link.group("arr")
            date_from = yyyymmdd_to_iso(link.group("from"))
            date_to = yyyymmdd_to_iso(link.group("to"))
            deals.append({
                "id": f"ttang:{link.group('mid')}",
                "source": "ttang",
                "sourceLabel": "땡처리닷컴",
                "departureCode": dep,
                "departureName": dep_name,
                "arrivalCode": arr,
                "arrivalName": arr_name,
                "airline": airline,
                "departDate": date_from,
                "returnDate": None,
                "dateLabel": f"{date_from} ~ {date_to} 출발 가능" if date_from and date_to else "",
                "tripDays": None,
                "price": price,
                "priceNote": "왕복 · 세금 포함 최저가~",
                "minPax": int(link.group("min")),
                "seatsLeft": None,
                "discountRate": None,
                "region": REGION_BY_CODE.get(arr, "기타"),
                # fare_detail.do 팝업을 직접 열면 예약 버튼이 동작하지 않으므로
                # 부모 목록 페이지를 노선으로 필터링한 주소로 연결한다.
                "url": f"{TTANG_LIST_URL}?dep0={dep}&schMultiArrCityCode={arr}",
            })
            found += 1
        if found == 0:
            break
        page += 1
        time.sleep(REQUEST_INTERVAL)
    if not deals:
        raise SourceError("땡처리닷컴 목록에서 상품을 찾지 못했습니다 (페이지 구조 변경 가능)")
    return deals


# ------------------------------------------------------------------- 모두투어
MODETOUR_API = "https://b2c-api.modetour.com"
MODETOUR_WEB = "https://www.modetour.com"


def modetour_headers():
    """모두투어 웹이 방문자에게 발급하는 공개 헤더를 같은 방식으로 받아온다."""
    qs = urllib.parse.urlencode({"domain": MODETOUR_WEB + "/", "deviceType": "DVTPC"})
    _, body = http_get(
        f"{MODETOUR_WEB}/api/website/mode-header?{qs}",
        headers={"Accept": "application/json"},
    )
    payload = json.loads(body)
    result = payload.get("result") or {}
    if not payload.get("isOK") or not result.get("apiKey"):
        raise SourceError("모두투어 공개 헤더 발급 실패")
    header_value = base64.b64encode(json.dumps({
        "WebSiteNo": result["webSiteNo"],
        "CompanyNo": result["companyNo"],
        "DeviceType": result.get("deviceType") or "DVTPC",
        "ApiKey": result["apiKey"],
    }).encode()).decode()
    return {
        "Accept": "application/json",
        "ModeWebApiReqHeader": header_value,
        "Origin": MODETOUR_WEB,
        "Referer": f"{MODETOUR_WEB}/flights/discount-flight",
    }


def modetour_search_url(dep, arr, continent_code, depart, ret):
    """예약 페이지 직행은 '정상적인 경로로 접근' 팝업에 막히므로,
    노선·날짜가 미리 선택된 공동구매항공 검색 화면으로 연결한다."""
    query = {
        "departureCity": dep,
        "continentCode": continent_code or "",
        "arrivalCity": arr,
        "departureDate": depart or "",
        "arrivalDate": ret or depart or "",
        "page": 1,
        "itemCount": 200,
        "sort": "Lowest",
    }
    return (
        f"{MODETOUR_WEB}/flights/discount-flight?query="
        + urllib.parse.quote(json.dumps(query, separators=(",", ":")))
    )


def fetch_modetour():
    headers = modetour_headers()
    time.sleep(REQUEST_INTERVAL)

    _, body = http_get(f"{MODETOUR_API}/DiscountFlight/GetArrivals", headers=headers)
    continents = json.loads(body).get("result") or []
    if not continents:
        raise SourceError("모두투어 도착 지역 목록이 비어 있습니다")

    today = datetime.date.today()
    window_end = today + datetime.timedelta(days=120)
    deals = {}
    for continent in continents:
        code = continent.get("code")
        if not code:
            continue
        country_by_arrival = {}
        for arrival in continent.get("arrivals") or []:
            country_by_arrival[arrival.get("code")] = arrival.get("countryName")
        page = 1
        while page <= 15:
            params = {
                "departureCity": "",
                "continentCode": code,
                "arrivalCity": "",
                "departureDate": today.isoformat(),
                "arrivalDate": window_end.isoformat(),
                "page": page,
                "itemCount": 200,
            }
            url = f"{MODETOUR_API}/DiscountFlight/GetList?" + urllib.parse.urlencode(params)
            _, body = http_get(url, headers=headers)
            items = json.loads(body).get("result") or []
            for item in items:
                stock_no = item.get("stockPackageNo")
                adult = item.get("adult") or {}
                # 총액 = 항공료(value) + 유류할증료(tax) + 제세공과금(tax2)
                price = (adult.get("value") or 0) + (adult.get("tax") or 0) + (adult.get("tax2") or 0)
                dep = (item.get("departure") or {}).get("code")
                arr = (item.get("arrival") or {}).get("code")
                if not stock_no or not dep or not arr or not price:
                    continue
                depart = (item.get("sDate") or {}).get("value")
                ret = (item.get("eDate") or {}).get("value")
                days = item.get("day")
                deals[stock_no] = {
                    "id": f"modetour:{stock_no}",
                    "source": "modetour",
                    "sourceLabel": "모두투어 공동구매",
                    "departureCode": dep,
                    "departureName": (item.get("departure") or {}).get("value") or dep,
                    "arrivalCode": arr,
                    "arrivalName": (item.get("arrival") or {}).get("value") or arr,
                    "countryName": country_by_arrival.get(arr),
                    "airline": (item.get("air") or {}).get("value") or "",
                    "departDate": depart,
                    "returnDate": ret,
                    "dateLabel": f"{depart} 출발 · {ret} 귀국" if depart and ret else (depart or ""),
                    "tripDays": days,
                    "price": price,
                    "priceNote": "왕복 · 유류·제세 포함 총액",
                    "minPax": 1,
                    "seatsLeft": (item.get("rSeat") or {}).get("web"),
                    "discountRate": adult.get("discountRate"),
                    "region": CONTINENT_REGION.get(code) or REGION_BY_CODE.get(arr, "기타"),
                    "url": modetour_search_url(dep, arr, code, depart, ret),
                }
            if len(items) < 200:
                break
            page += 1
            time.sleep(REQUEST_INTERVAL)
        time.sleep(REQUEST_INTERVAL)
    if not deals:
        raise SourceError("모두투어 공동구매 목록이 비어 있습니다")
    return list(deals.values())


# ------------------------------------------------------- 항공사 프로모션 큐레이션
# 대한항공 외 항공사 프로모션은 공식 페이지가 JS 렌더링/봇 차단(403)이라
# 자동 수집이 안정적이지 않아, 공식 페이지에서 확인한 것만 수동 큐레이션한다.
# validUntil(구매 마감일)이 지나면 병합 단계에서 제외되고 화면에서도 숨겨진다.
# 새 프로모션을 넣을 때는 공식 페이지 기준으로 제목·혜택·기간·링크를 확인해 추가할 것.
CURATED_PROMOS = [
    {
        "id": "airpremia:final-flight-sale-2026",
        "title": "2026 전 노선 마지막 할인",
        "benefit": "이코노미 최대 25% (코드 XMASEY25) · 와이드 프리미엄 최대 20% (코드 XMASWP20)",
        "period": "구매 2026.12.07 ~ 2026.12.20",
        "travelPeriod": "출발 ~ 2027.10.30 (노선별 상이)",
        "url": "https://www.airpremia.com/event/promotionDetail?detailId=410",
        "sourceLabel": "에어프레미아",
        "validUntil": "2026-12-20",
    },
    {
        "id": "trinity:earlybird-202612",
        "title": "국제선 얼리버드 특가",
        "benefit": "할인코드 DEC26 최대 14% + 국제선 쿠폰 2만원/4만원",
        "period": "구매 2026.12.10 ~ 2026.12.20",
        "travelPeriod": "출발 2027.03.01 ~ 2027.10.30 (노선별 상이)",
        "url": "https://www.trinityairways.com/app/promotion/event/retrieve/lpJCX4P079MqpkYQZ_4Nuw==/end/n",
        "sourceLabel": "트리니티항공",
        "validUntil": "2026-12-20",
    },
    {
        "id": "jejuair:2027-jan-mar-sale",
        "title": "27년 1~3월 출발 특가",
        "benefit": "항공운임 최대 81% 할인 + 할인 코드",
        "period": "구매 2026.12.16 ~ 2026.12.22",
        "travelPeriod": "출발 2027.01 ~ 2027.03",
        "url": "https://www.jejuair.net/ko/event/eventDetail.do?eventNo=0000004492",
        "sourceLabel": "제주항공",
        "validUntil": "2026-12-22",
    },
    {
        "id": "eastar:earlybird-2027-feb-mar",
        "title": "2월~3월 출발 얼리버드 특가",
        "benefit": "인천·부산·청주·제주 출발 동남아·일본·중화권 특가 운임",
        "period": "구매 2026.12.16 ~ 2026.12.22",
        "travelPeriod": "출발 2027.02.01 ~ 2027.03.31",
        "url": "https://main.eastarjet.com/event?eventNo=2714&lang=kr",
        "sourceLabel": "이스타항공",
        "validUntil": "2026-12-22",
    },
    {
        "id": "jinair:jinlocal12",
        "title": "김포 출도착 내륙 4개 노선 할인",
        "benefit": "할인코드 JINLOCAL12 · 항공운임 5% 할인 (여수·사천·울산·부산)",
        "period": "구매 2026.12.14 ~ 2026.12.23",
        "travelPeriod": "출발 ~ 2027.03.27 (일부 날짜 제외)",
        "url": "https://www.jinair.com/promotion/eventView?evntSeq=15834",
        "sourceLabel": "진에어",
        "validUntil": "2026-12-23",
    },
    {
        "id": "airbusan:kbcard-202612",
        "title": "KB국민카드 결제혜택 프로모션",
        "benefit": "국제선 최대 3만원 · 국내선 2천원 할인 쿠폰 (KB국민카드 결제 시)",
        "period": "구매 2026.12.03 ~ 2026.12.31",
        "travelPeriod": "출발 2026.12.03 ~ 2027.02.28",
        "url": "https://www.airbusan.com/content/common/flynjoy/event/event/20261201_ko",
        "sourceLabel": "에어부산",
        "validUntil": "2026-12-31",
    },
    {
        "id": "airseoul:jeju-yearend-2026",
        "title": "연말연시 제주여행 특가",
        "benefit": "김포~제주 편도총액 29,400원~",
        "period": "구매 2026.12.10 ~ 2026.12.31",
        "travelPeriod": "출발 2026.12.10 ~ 2027.03.16",
        "url": "https://flyairseoul.com/CW/ko/eventView.do?seq=2290&type=I",
        "sourceLabel": "에어서울",
        "validUntil": "2026-12-31",
    },
    {
        "id": "airpremia:kakaopay-202612",
        "title": "카카오페이 결제 시 항공권 할인",
        "benefit": "할인코드 KAKAOPAY · 미주/아시아 노선 최대 22% 할인",
        "period": "구매 2026.12.18 ~ 2026.12.31",
        "travelPeriod": "",
        "url": "https://www.airpremia.com/event/promotionDetail?detailId=396",
        "sourceLabel": "에어프레미아",
        "validUntil": "2026-12-31",
    },
    {
        "id": "trinity:yearend-thanks-2026",
        "title": "2026년 연말 감사제",
        "benefit": "국제선 노선별 최대 12% 할인 + 국제선 할인 쿠폰",
        "period": "구매 2026.12.20 ~ 2026.12.31",
        "travelPeriod": "출발 ~ 2027.02.28 (일부 기간 제외)",
        "url": "https://www.trinityairways.com/app/promotion/event/retrieve/AjUi42ZJlXlOC6vYDw5UTg==/being/n",
        "sourceLabel": "트리니티항공",
        "validUntil": "2026-12-31",
    },
    {
        "id": "jinair:najejuda",
        "title": "제주관광공사와 함께하는 운임 할인 프로모션",
        "benefit": "할인코드 NAJEJUDA · 제주 노선 편도 1만원, 왕복 2만원 할인",
        "period": "구매 ~ 2027.01.31",
        "travelPeriod": "출발 ~ 2027.01.31 (일부 날짜 제외)",
        "url": "https://www.jinair.com/promotion/eventView?evntSeq=15830",
        "sourceLabel": "진에어",
        "validUntil": "2027-01-31",
    },
]


def merge_promos(koreanair_promos, prev_promos):
    """큐레이션 + 대한항공(자동 수집/이전 데이터)을 병합한다.

    같은 id면 혜택·기간이 채워진 기존 항목을 우선하고, 구매 마감일이
    지난 프로모션은 제외한다.
    """
    today = datetime.datetime.now(KST).date().isoformat()
    merged = {}
    for promo in CURATED_PROMOS:
        merged[promo["id"]] = dict(promo)
    for promo in prev_promos:
        if promo.get("sourceLabel") == "대한항공" or str(promo.get("id", "")).startswith("koreanair:"):
            merged.setdefault(promo["id"], promo)
    for promo in koreanair_promos:
        merged.setdefault(promo["id"], promo)
    result = [p for p in merged.values() if not p.get("validUntil") or p["validUntil"] >= today]
    result.sort(key=lambda p: (p.get("validUntil") or "9999", p.get("sourceLabel") or ""))
    return result


# ------------------------------------------------------------------- 대한항공
KOREANAIR_PROMO_LIST = "https://www.koreanair.com/contents/promotion/list"


def fetch_koreanair():
    """프로모션 목록 페이지를 읽는다. 봇 차단(403)이면 실패로 기록한다."""
    _, body = http_get(KOREANAIR_PROMO_LIST)
    text = body.decode("utf-8", errors="replace")
    promos = []
    seen = set()
    for href, title in re.findall(
        r'href="(/contents/promotion/list/\d{4}/[A-Za-z0-9_-]+)[^"]*"[^>]*>(.*?)</a>',
        text, re.S,
    ):
        title = clean_text(title)
        if href in seen or len(title) < 4:
            continue
        seen.add(href)
        promos.append({
            "id": f"koreanair:{href.rsplit('/', 1)[-1]}",
            "title": title,
            "benefit": "",
            "period": "",
            "travelPeriod": "",
            "url": "https://www.koreanair.com" + href,
            "sourceLabel": "대한항공",
        })
    if not promos:
        raise SourceError("대한항공 프로모션 목록을 해석하지 못했습니다 (페이지 구조 변경 가능)")
    return promos


# ----------------------------------------------------------------------- 병합
def load_previous():
    if DATA_PATH.exists():
        try:
            return json.loads(DATA_PATH.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {}
    return {}


def annotate(deals, previous_deals):
    """이전 데이터와 비교해 신규/가격 하락/마감 임박 표시를 붙인다."""
    prev_by_id = {d["id"]: d for d in previous_deals}
    today = datetime.date.today()
    for deal in deals:
        flags = []
        prev = prev_by_id.get(deal["id"])
        if previous_deals and prev is None:
            flags.append("new")
        if prev and deal["price"] < prev.get("price", deal["price"]):
            flags.append("priceDrop")
            deal["prevPrice"] = prev["price"]
        deal["firstSeen"] = (prev or {}).get("firstSeen") or now_iso()
        depart = deal.get("departDate")
        closing = False
        if deal.get("seatsLeft") is not None and deal["seatsLeft"] <= 3:
            closing = True
        if depart:
            try:
                days_left = (datetime.date.fromisoformat(depart) - today).days
                if deal["source"] == "modetour" and 0 <= days_left <= 7:
                    closing = True
            except ValueError:
                pass
        if closing:
            flags.append("closingSoon")
        deal["flags"] = flags
    return deals


def main():
    previous = load_previous()
    prev_deals = previous.get("deals") or []
    prev_promos = previous.get("promos") or []
    prev_sources = previous.get("sources") or {}

    sources = {}
    all_deals = []

    for key, label, fetcher in [
        ("ttang", "땡처리닷컴", fetch_ttang),
        ("modetour", "모두투어 공동구매", fetch_modetour),
    ]:
        try:
            deals = fetcher()
            sources[key] = {"label": label, "ok": True, "count": len(deals),
                            "checkedAt": now_iso(), "error": None, "stale": False}
            all_deals.extend(deals)
            print(f"[ok] {label}: {len(deals)}건")
        except Exception as e:  # 출처 단위 실패는 기록하고 이전 데이터를 유지
            kept = [d for d in prev_deals if d.get("source") == key]
            sources[key] = {"label": label, "ok": False, "count": len(kept),
                            "checkedAt": now_iso(), "error": str(e), "stale": bool(kept)}
            all_deals.extend(kept)
            print(f"[실패] {label}: {e} (이전 데이터 {len(kept)}건 유지)", file=sys.stderr)
        time.sleep(REQUEST_INTERVAL)

    try:
        koreanair_promos = fetch_koreanair()
        sources["koreanair"] = {"label": "대한항공 프로모션", "ok": True,
                                "count": len(koreanair_promos),
                                "checkedAt": now_iso(), "error": None, "stale": False}
        print(f"[ok] 대한항공 프로모션: {len(koreanair_promos)}건")
    except Exception as e:
        koreanair_promos = []
        kept = [p for p in prev_promos if p.get("sourceLabel") == "대한항공"]
        sources["koreanair"] = {"label": "대한항공 프로모션", "ok": False, "count": len(kept),
                                "checkedAt": now_iso(), "error": str(e), "stale": bool(kept)}
        print(f"[실패] 대한항공 프로모션: {e} (이전 데이터 {len(kept)}건 유지)", file=sys.stderr)

    promos = merge_promos(koreanair_promos, prev_promos)
    sources["curatedPromos"] = {"label": "항공사 프로모션 큐레이션", "ok": True,
                                "count": len(CURATED_PROMOS), "checkedAt": now_iso(),
                                "error": None, "stale": False}
    print(f"[ok] 항공사 프로모션 병합: 전체 {len(promos)}건")

    if not all_deals and not promos:
        print("모든 출처 수집에 실패해 data.json을 덮어쓰지 않습니다.", file=sys.stderr)
        return 1

    all_deals = annotate(all_deals, prev_deals)
    all_deals.sort(key=lambda d: (d["price"], d.get("departDate") or "9999"))

    payload = {
        "generatedAt": now_iso(),
        "sources": sources,
        "deals": all_deals,
        "promos": promos,
    }
    DATA_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    capital = sum(1 for d in all_deals if d["departureCode"] in CAPITAL_DEPARTURES)
    print(f"data.json 저장: 전체 {len(all_deals)}건 (인천·김포 {capital} / 지방 {len(all_deals) - capital}), "
          f"프로모션 {len(promos)}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
