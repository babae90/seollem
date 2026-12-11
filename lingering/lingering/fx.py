"""원/달러 환율 (해외 참고가를 원화로 보여 줄 때만 씀).

순서: secrets.toml [fx] usd_krw 고정값 → 무료 환율 API(키 없음) → settings.FX_FALLBACK_USD_KRW.
  - Frankfurter (유럽중앙은행 등 기준환율, 하루 1~몇 번 갱신)
  - ExchangeRate-API 공개 엔드포인트 (하루 1번 갱신)
인터넷이 막혀 있어도 앱은 멈추지 않고 기본값을 쓴다. 앱에서는 st.cache_data(ttl=FX_TTL_SEC)로 감싸 부른다.
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime, timezone

from lingering.settings import FX_FALLBACK_USD_KRW

SOURCES = [
    ("Frankfurter", "https://api.frankfurter.dev/v1/latest?base=USD&symbols=KRW"),
    ("ExchangeRate-API", "https://open.er-api.com/v6/latest/USD"),
]


def _fixed() -> float | None:
    """운영자가 고정한 환율: 환경변수 USD_KRW 또는 secrets.toml [fx] usd_krw."""
    v = os.environ.get("USD_KRW")
    if not v:
        try:
            import streamlit as st
            v = st.secrets.get("fx", {}).get("usd_krw")
        except Exception:
            v = None
    try:
        return float(v) if v else None
    except (TypeError, ValueError):
        return None


def _parse(name: str, d: dict) -> tuple[float, str] | None:
    rate = (d.get("rates") or {}).get("KRW") or d.get("rate")
    if not rate:
        return None
    date = d.get("date") or (d.get("time_last_update_utc") or "")[:16]
    if name == "ExchangeRate-API" and d.get("time_last_update_unix"):
        date = datetime.fromtimestamp(d["time_last_update_unix"], timezone.utc).strftime("%Y-%m-%d")
    return float(rate), date


def usd_krw(timeout: float = 4.0) -> dict:
    """{'rate': 1385.2, 'date': '2026-12-11', 'source': 'Frankfurter', 'live': True}"""
    fixed = _fixed()
    if fixed:
        return {"rate": fixed, "date": "", "source": "운영자 지정", "live": False}
    for name, url in SOURCES:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "seollem/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                got = _parse(name, json.loads(r.read().decode("utf-8")))
            if got and 500 < got[0] < 5000:      # 말이 안 되는 값은 버림
                return {"rate": got[0], "date": got[1], "source": name, "live": True}
        except Exception:
            continue
    return {"rate": float(FX_FALLBACK_USD_KRW), "date": "", "source": "기본값", "live": False}


def to_krw(usd, rate: float, step: int = 1000):
    """달러 → 원, step 원 단위 반올림. 값이 없으면 None."""
    try:
        if usd is None or usd != usd:
            return None
        return int(round(float(usd) * rate / step) * step)
    except (TypeError, ValueError):
        return None
