"""라벨 사진에서 읽은 글자(agent.read_label 결과)를 앱 와인 목록과 맞춘다.

점수 = 와인 이름 0.5 + 생산자 0.35 + 품종·산지·국가 0.15. 글자 비교는 악센트·대소문자를 무시하고,
낱말이 겹치는 정도와 글자열 닮은 정도 중 큰 값을 쓴다.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

import pandas as pd

GENERIC = {"wine", "vin", "vino", "vinho", "wein", "red", "white", "rose", "rouge", "blanc", "tinto", "rosso",
           "bianco", "the", "de", "du", "la", "le", "les", "di", "del", "della", "da", "do", "and", "et", "y", "e",
           "estate", "winery", "vineyards", "vineyard", "cellars", "bodega", "bodegas", "chateau", "domaine",
           "cantina", "tenuta", "weingut", "reserve", "reserva", "riserva", "selection", "cuvee"}


def norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def _tokens(s: str) -> set[str]:
    return {t for t in norm(s).split() if len(t) > 1 and t not in GENERIC and not t.isdigit()}


def _sim(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    ta, tb = _tokens(a), _tokens(b)
    jac = len(ta & tb) / len(ta | tb) if ta and tb else 0.0
    cover = len(ta & tb) / len(ta) if ta else 0.0          # 라벨 낱말이 와인 이름에 얼마나 들어 있나
    return max(jac, 0.8 * cover, SequenceMatcher(None, a, b).ratio() * 0.9)


def match_label(fields: dict, items: pd.DataFrame, top: int = 3) -> pd.DataFrame:
    """후보 와인 top 개 (score 0~1 컬럼 포함). 점수가 낮으면 빈 표."""
    name = " ".join(x for x in [fields.get("wine_name"), fields.get("grape")] if x)
    prod = fields.get("producer") or ""
    seen = fields.get("text_seen") or ""
    extra = " ".join(x for x in [fields.get("grape"), fields.get("region"), fields.get("country")] if x)
    if not (name or prod or seen):
        return items.iloc[0:0]
    # 생산자나 이름 낱말이 하나라도 겹치는 와인만 자세히 본다 (속도)
    keys = _tokens(name) | _tokens(prod) | _tokens(seen)
    pool = items[items["search_text"].map(lambda t: any(k in t for k in keys))] if keys else items
    if pool.empty:
        pool = items
    rows = []
    for iid, w in pool.iterrows():
        s_name = max(_sim(name, w["wine_name"]), _sim(seen, w["wine_name"]) * 0.9)
        s_prod = max(_sim(prod, w["winery"]), _sim(seen, w["winery"]) * 0.8)
        s_extra = _sim(extra, " ".join([" ".join(w["grapes_list"] or []), str(w["region"]), str(w["country"])]))
        rows.append((iid, 0.5 * s_name + 0.35 * s_prod + 0.15 * s_extra))
    sc = pd.Series(dict(rows)).sort_values(ascending=False)
    sc = sc[sc >= 0.35].head(top)
    return items.loc[sc.index].assign(score=sc.values)
