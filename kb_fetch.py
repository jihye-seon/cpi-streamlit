# -*- coding: utf-8 -*-
"""
KB 주간 전세지수·전세수급지수 자동 수집

KB부동산 주간시계열의 공개 JSON API에서 전국 두 계열을 받아 kb_jeonse.csv 를
갱신한다. 인증키·쿠키·Referer 가 필요 없다.

  전세지수      bfmstat/weekMnthlyHuseTrnd/priceIndex
                  월간주간구분코드=02(주간) 매물종별구분=01(아파트) 매매전세코드=02(전세)
  전세수급지수  bfmstat/weekMnthlyHuseTrnd/maktTrnd
                  메뉴코드=03(전세수급) 월간주간구분코드=02(주간)

검증
  kb.db(텔레그램 수신본)와 대조했을 때 겹치는 구간의 최대 절대차가 두 계열 모두
  0.000000000000 이었다(전세지수 99주, 전세수급지수 1,008주). kb.db 자체가
  이 API로 만들어진 것이다.

주의
  KB 가 공개 문서로 안내하는 엔드포인트가 아니다. 예고 없이 바뀔 수 있으므로
  수집 실패는 예외가 아닌 정상 경로로 취급하고, 실패하면 기존 CSV 를 그대로 쓴다.
  앱은 이 모듈이 없거나 실패해도 CSV 만으로 동작한다.

사용
  python kb_fetch.py              # CSV 갱신
  python kb_fetch.py --dry-run    # 받아만 보고 쓰지 않는다
"""

import argparse
import os
import sys

import numpy as np
import pandas as pd

VERSION = "2026-12-02"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(BASE_DIR, "kb_jeonse.csv")

BASE_URL = "https://data-api.kbland.kr/bfmstat/weekMnthlyHuseTrnd/"
PRICE_PARAMS = {"월간주간구분코드": "02", "매물종별구분": "01", "매매전세코드": "02"}
SUPPLY_PARAMS = {"메뉴코드": "03", "월간주간구분코드": "02"}

PRICE_COL = "전세지수"
SUPPLY_COL = "전세수급지수"

# 전국
REGION_CODE = "0000000000"
REGION_NAME = "전국"

TIMEOUT = 15
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
           "Accept": "application/json"}

# 겹치는 구간에서 이보다 큰 차이가 나면 지역 혼동·파싱 오류로 보고 중단한다.
# KB 의 통상 소급수정은 소수점 둘째 자리 수준이다.
MAX_REVISION = 1.0


class KBFetchError(RuntimeError):
    """KB API 수집 실패 (호출한 쪽은 기존 CSV 로 되돌아가야 한다)."""


# ----------------------------------------------------------------------
# 수집
# ----------------------------------------------------------------------
def _get(endpoint, params, timeout=TIMEOUT):
    import requests
    try:
        res = requests.get(BASE_URL + endpoint, params=params,
                           headers=HEADERS, timeout=timeout)
        res.raise_for_status()
        payload = res.json()
    except Exception as exc:
        raise KBFetchError("%s 호출 실패: %s" % (endpoint, exc))

    # 성공은 resultCode 10000 / message "NO_ERROR" 다. 코드 목록을 못 박는 대신
    # 명시적 오류 메시지만 걸러내고, 나머지는 아래 자료 구조 검증에 맡긴다.
    header = payload.get("dataHeader") or {}
    message = str(header.get("message") or header.get("resultMessage") or "NO_ERROR")
    if message.upper() not in ("NO_ERROR", "SUCCESS", "NONE", ""):
        raise KBFetchError("%s 응답 오류: %s (code %s)"
                           % (endpoint, message, header.get("resultCode")))
    data = (payload.get("dataBody") or {}).get("data")
    if not isinstance(data, dict):
        raise KBFetchError("%s 응답 구조가 예상과 다릅니다." % endpoint)
    return data


def _pick_region(data, endpoint):
    for item in data.get("데이터리스트") or []:
        if (str(item.get("지역코드")) == REGION_CODE
                or str(item.get("지역명")) == REGION_NAME):
            return item
    raise KBFetchError("%s 응답에 전국 자료가 없습니다." % endpoint)


def _finish(values, name):
    out = pd.Series(values, dtype=float).dropna()
    out.index = pd.DatetimeIndex(out.index)
    out = out[~out.index.duplicated(keep="last")].sort_index()
    # 모델이 W-MON 으로 리샘플링하므로 월요일 기준일만 쓴다.
    # 2003~2006 초기 구간에는 화요일 기준일이 섞여 있다.
    out = out[out.index.dayofweek == 0]
    if out.empty:
        raise KBFetchError("%s: 쓸 수 있는 관측이 없습니다." % name)
    if not np.isfinite(out).all():
        raise KBFetchError("%s: 비정상 값이 있습니다." % name)
    out.name = name
    return out


def fetch_price(timeout=TIMEOUT):
    """전국 주간 아파트 전세가격지수 Series 와 KB 업데이트일자."""
    data = _get("priceIndex", PRICE_PARAMS, timeout)
    dates = [str(d) for d in (data.get("날짜리스트") or [])]
    values = _pick_region(data, "priceIndex").get("dataList") or []

    # dataList 는 날짜 개수보다 1개 많고, 마지막 원소는 지수가 아니라 변동률이다.
    if len(values) == len(dates) + 1:
        values = values[:-1]
    elif len(values) != len(dates):
        raise KBFetchError("priceIndex 길이 불일치: 값 %d개, 날짜 %d개"
                           % (len(values), len(dates)))

    series = _finish(dict(zip(pd.to_datetime(dates, format="%Y%m%d"), values)),
                     PRICE_COL)
    if (series <= 0).any():
        raise KBFetchError("전세지수에 0 이하 값이 있습니다.")
    return series, str(data.get("업데이트일자") or "")


def fetch_supply(timeout=TIMEOUT):
    """전국 주간 전세수급지수 Series 와 KB 업데이트일자."""
    data = _get("maktTrnd", SUPPLY_PARAMS, timeout)
    rows = _pick_region(data, "maktTrnd").get("dataList") or []
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        raise KBFetchError("maktTrnd dataList 구조가 예상과 다릅니다.")

    values = {}
    for row in rows:
        day, value = row.get("기준날짜"), row.get(SUPPLY_COL)
        if day is None or value is None:
            continue
        values[pd.to_datetime(str(day), format="%Y%m%d")] = value
    return _finish(values, SUPPLY_COL), str(data.get("업데이트일자") or "")


def fetch_weekly(timeout=TIMEOUT):
    """두 계열을 받아 (DataFrame, 업데이트일자) 로 돌려준다."""
    price, upd_price = fetch_price(timeout)
    supply, upd_supply = fetch_supply(timeout)
    frame = pd.concat([price, supply], axis=1).sort_index()
    frame.index.name = "date"
    return frame, max(upd_price, upd_supply)


# ----------------------------------------------------------------------
# 병합
# ----------------------------------------------------------------------
def read_csv(path=None):
    path = path or CSV_PATH
    if not os.path.exists(path):
        return None
    frame = pd.read_csv(path, index_col=0, parse_dates=True, encoding="utf-8-sig")
    frame.index.name = "date"
    return frame


def merge(base, fresh):
    """
    기존 CSV 와 수집본을 합친다. 겹치는 구간은 수집본을 쓴다(KB 소급수정 반영).

    단, 겹치는 구간의 차이가 MAX_REVISION 을 넘으면 지역을 잘못 집었거나
    파싱이 틀어진 것으로 보고 중단한다. 조용히 과거를 덮어쓰는 쪽이 더 위험하다.
    """
    if base is None or base.empty:
        return fresh.copy(), {}

    diffs = {}
    for col in (PRICE_COL, SUPPLY_COL):
        if col not in base.columns or col not in fresh.columns:
            continue
        old = pd.to_numeric(base[col], errors="coerce").dropna()
        new = pd.to_numeric(fresh[col], errors="coerce").dropna()
        shared = old.index.intersection(new.index)
        if len(shared) == 0:
            continue
        gap = float((new.loc[shared] - old.loc[shared]).abs().max())
        diffs[col] = (len(shared), gap)
        if gap > MAX_REVISION:
            raise KBFetchError(
                "%s: 겹치는 %d주에서 최대 %.3f 차이가 납니다(허용 %.1f). "
                "응답 구조가 바뀐 것으로 보여 CSV 를 갱신하지 않았습니다."
                % (col, len(shared), gap, MAX_REVISION))

    out = base.copy()
    for col in fresh.columns:
        if col not in out.columns:
            out[col] = np.nan
    out = out.reindex(out.index.union(fresh.index))
    for col in fresh.columns:
        clean = fresh[col].dropna()
        out.loc[clean.index, col] = clean
    return out.sort_index(), diffs


def fetch_merged(path=None, timeout=TIMEOUT):
    """
    수집본을 기존 CSV 와 합쳐 돌려준다. **파일은 쓰지 않는다.**

    앱(배포본)이 쓰는 경로다. 배포 환경에서 추적 중인 kb_jeonse.csv 를 덮어쓰면
    작업트리가 더러워져 다음 git pull 이 "local changes would be overwritten"
    으로 실패하고 재배포가 막힐 수 있다. 그래서 서버에서는 받은 자료를
    메모리로만 들고 forecast(kb_frame=...) 로 넘긴다.

    반환 dict 의 주요 키
      frame         합친 DataFrame (forecast 의 kb_frame 으로 넘긴다)
      added         기존 CSV 대비 새로 붙은 주 수
      latest        합친 뒤 최신 기준주
      previous      기존 CSV 의 최신 기준주 (없으면 None)
      update_date   KB 가 알려준 업데이트일자
      overlap       계열별 (겹친 주 수, 최대 절대차)
    """
    path = path or CSV_PATH
    base = read_csv(path)
    fresh, update_date = fetch_weekly(timeout)
    merged, diffs = merge(base, fresh)
    previous = None if base is None or base.empty else base.index.max()
    added = len(merged) if base is None else len(merged.index.difference(base.index))
    return dict(frame=merged, added=added, latest=merged.index.max(),
                previous=previous, update_date=update_date, written=False,
                overlap=diffs, rows=len(merged), path=path, base=base)


def update_csv(path=None, timeout=TIMEOUT, dry_run=False):
    """
    CSV 를 수집본으로 갱신한다. 커밋할 기준 파일을 만드는 경로(=CLI)다.
    앱에서는 fetch_merged 를 쓴다.
    """
    info = fetch_merged(path, timeout)
    path, merged, base = info["path"], info["frame"], info.pop("base")

    if not dry_run and (base is None or info["added"] > 0
                        or not merged.equals(base)):
        tmp = path + ".tmp"
        merged.to_csv(tmp, index=True, encoding="utf-8-sig", date_format="%Y-%m-%d")
        os.replace(tmp, path)
        info["written"] = True

    info.pop("frame", None)
    return info


# ----------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", default=CSV_PATH, help="갱신할 CSV 경로")
    parser.add_argument("--dry-run", action="store_true", help="받아만 보고 쓰지 않는다")
    parser.add_argument("--timeout", type=float, default=TIMEOUT)
    args = parser.parse_args()

    try:
        info = update_csv(args.output, timeout=args.timeout, dry_run=args.dry_run)
    except KBFetchError as exc:
        print("[실패] %s" % exc)
        print("기존 kb_jeonse.csv 는 그대로입니다. 앱은 계속 동작합니다.")
        return 1

    print("KB 업데이트일자 : %s" % (info["update_date"] or "-"))
    print("이전 최신주     : %s"
          % (info["previous"].date() if info["previous"] is not None else "-"))
    print("갱신 최신주     : %s  (%d행)" % (info["latest"].date(), info["rows"]))
    print("새로 붙은 주    : %d" % info["added"])
    for col, (count, gap) in sorted(info["overlap"].items()):
        print("겹침 검증       : %s %d주, 최대 절대차 %.12f" % (col, count, gap))
    print("파일            : %s%s"
          % (info["path"], "" if info["written"] else "  (쓰지 않음)"))

    weeks_old = (pd.Timestamp.today().normalize() - info["latest"]).days / 7
    print("경과            : 오늘 기준 %.0f주" % weeks_old)
    if weeks_old > 39:
        print("[경고] 39주 초과 - 앱에서 KB 옵션이 자동으로 꺼집니다.")
    elif weeks_old > 26:
        print("[주의] 26주 초과 - 갱신이 필요합니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
