"""WineEnthusiast 전문가 리뷰 → 와인별 맛 특성 (바디·산도·타닌·당도·향 계열·평론가 점수·가격).

1) 매칭: X-Wines 와인과 WineEnthusiast 리뷰를 '와이너리 + 국가'로 후보를 좁힌 뒤
   와인 이름 유사도로 같은 와인을 찾는다 (match_level = wine).
   같은 와인을 못 찾으면 같은 생산자의 같은 품종 리뷰를 쓴다 (match_level = producer_variety).
2) 추출: 리뷰 문장에서 규칙 사전으로 맛 표현을 찾아 1~5 점수와 향 계열로 바꾼다.
   리뷰 원문은 데이터셋에 넣지 않고, 추출한 특성만 쓴다.
"""
from __future__ import annotations

import re
import numpy as np
import pandas as pd

from src.common import join_en, slug

COUNTRY_FIX = {"US": "United States", "England": "United Kingdom"}

# 차원별 표현 사전: (점수, 정규식). 한 리뷰에서 가장 먼저가 아니라 '모든' 일치의 평균을 쓴다.
DIMENSIONS = {
    "body": [
        (2, r"light[- ]bodied|lightweight|light in body|delicate|lean|thin"),
        (3, r"medium[- ]bodied|medium in body|mid[- ]weight"),
        (4, r"full[- ]bodied|full in body|big|dense|concentrated|powerful|rich|weighty|opulent"),
    ],
    "acidity": [
        (4, r"crisp|bright acid|zesty|racy|tart|lively acid|vibrant acid|high acid|bracing|zippy|refreshing acid"),
        (3, r"balanced acid|moderate acid"),
        (2, r"soft acid|low acid|flabby|lacks acid|round and soft"),
    ],
    "tannin": [
        (4, r"firm tannin|grippy|tannic|astringent|chewy tannin|dusty tannin|big tannin|tight tannin|sturdy tannin"),
        (3, r"fine tannin|polished tannin|integrated tannin|ripe tannin"),
        (2, r"soft tannin|supple|silky|velvety|smooth tannin|gentle tannin|light tannin"),
    ],
    "sweetness": [
        # 'sweet cherry', 'sweet oak'처럼 과일·오크를 꾸미는 sweet는 단맛이 아니라서 맨 단어는 쓰지 않는다
        (2, r"bone[- ]dry|\bdry\b(?![- ]?(tannin|extract|wood|fruit|herb|leaves))|brut\b"),
        (3, r"off[- ]dry|semi[- ]sweet|medium[- ]sweet|touch of sweetness|hint of sweetness|demi[- ]sec"),
        (5, r"sweet wine|dessert wine|honeyed|luscious|syrupy|late[- ]harvest|botrytis|residual sugar"
            r"|very sweet|richly sweet|unctuous"),
        # 포트·디저트 와인의 단맛은 리뷰에 'sweet' 한 단어로 적히는 경우가 많아 과소평가될 수 있다.
        # 그 경우는 와인 타입 기반 추정값(items_meta의 sweetness_est)을 함께 본다.
    ],
}

AROMAS = {
    "red_fruit": ("red fruit", r"cherry|raspberry|strawberry|cranberry|red currant|red berry|red fruit|pomegranate"),
    "black_fruit": ("black fruit", r"blackberry|cassis|black currant|plum|blueberry|black cherry|black fruit|boysenberry"),
    "citrus": ("citrus", r"citrus|lemon|lime|grapefruit|orange peel|tangerine"),
    "orchard_fruit": ("orchard fruit", r"apple|pear|peach|apricot|quince|nectarine"),
    "tropical_fruit": ("tropical fruit", r"tropical|pineapple|mango|passion fruit|guava|melon|banana"),
    "floral": ("floral", r"floral|violet|rose petal|blossom|jasmine|honeysuckle|lavender"),
    "herbal": ("herbal", r"herb|sage|thyme|eucalyptus|mint|grass|green pepper|tomato leaf|bay leaf"),
    "spice": ("spice", r"spice|pepper|clove|cinnamon|anise|licorice|nutmeg"),
    "oak": ("oak", r"oak|vanilla|toast|cedar|smoke|coconut|charred"),
    "earth": ("earthy", r"earth|mineral|slate|leather|tobacco|forest floor|mushroom|graphite|wet stone"),
    "sweet_notes": ("honey and caramel", r"honey|caramel|chocolate|mocha|coffee|toffee|butterscotch|dried fig|raisin"),
}

_DIM_RE = {d: [(s, re.compile(p)) for s, p in pats] for d, pats in DIMENSIONS.items()}
_AROMA_RE = {k: re.compile(p) for k, (_, p) in AROMAS.items()}


# 와이너리 이름의 앞뒤에 붙는 일반어 (표기 차이 흡수: "Domaine Fourrier" = "Fourrier")
WINERY_GENERIC = {
    "domaine", "domaines", "chateau", "weingut", "bodega", "bodegas", "quinta", "cantina", "cantine",
    "tenuta", "maison", "cave", "caves", "azienda", "agricola", "vinicola", "vina", "vinas", "vignobles",
    "estate", "estates", "winery", "wines", "wine", "vineyard", "vineyards", "cellars", "cellar",
    "family", "the", "de", "du", "des", "la", "le", "les", "di", "del", "della", "do", "da", "dos", "das",
    "y", "e", "et", "and", "porto", "sa", "srl", "gmbh", "ltd", "inc", "co",
}
# 와인 이름에서 구분력이 없는 일반어 (타입·색·형식)
NAME_GENERIC = {
    "red", "white", "rose", "rosado", "rosato", "tinto", "branco", "blanco", "bianco", "rosso", "rouge",
    "blanc", "noir", "wine", "vino", "vin", "vinho", "the", "de", "du", "des", "la", "le", "les", "di",
    "del", "della", "do", "da", "y", "e", "et", "and", "of", "nv", "doc", "docg", "aoc", "igt",
    # 등급 표기 (같은 생산자의 다른 와인에도 흔히 붙음)
    "cru", "1er", "premier", "grand", "gran", "classico", "superiore", "village", "villages",
}
ROSE_WORDS = {"rose", "rosado", "rosato", "blush"}
_FAMILY_WORDS = ["blend", "port", "sparkling", "champagne", "meritage", "claret", "sherry", "madeira",
                 "red", "white", "rose"]


def _tokens(s: str) -> list[str]:
    return [t for t in slug(s).split("_") if t]


def winery_core(name: str) -> frozenset:
    return frozenset(t for t in _tokens(name) if t not in WINERY_GENERIC and len(t) > 1)


def _title_core(title: str, winery: str) -> str:
    """'Nicosia 2013 Vulkà Bianco  (Etna)' → 'Vulkà Bianco Etna' (산지명도 구분 단어로 남김)"""
    t = re.sub(r"\b(19|20)\d\d\b|\bNV\b", " ", str(title)).replace("(", " ").replace(")", " ")
    w = str(winery)
    if t.lower().strip().startswith(w.lower()):
        t = t.strip()[len(w):]
    return re.sub(r"\s+", " ", t).strip()


def _color_ok(variety_slug: str, wine_type: str) -> bool:
    if "rose" in variety_slug:
        return wine_type == "Rosé"
    if "white" in variety_slug:
        return wine_type in ("White", "Sparkling", "Dessert")
    if "red" in variety_slug:
        return wine_type in ("Red", "Dessert/Port", "Dessert")
    return True


def _variety_ok(variety_slug: str, grape_slugs: set, wine_type: str) -> bool:
    """리뷰의 품종이 와인의 포도 품종과 맞는지. 블렌드·포트처럼 품종이 아닌 표기는 색만 맞으면 허용."""
    if not variety_slug:
        return True
    if not _color_ok(variety_slug, wine_type):
        return False
    if variety_slug in grape_slugs or any(variety_slug in g or g in variety_slug for g in grape_slugs if g):
        return True
    return any(w in variety_slug.split("_") or w in variety_slug for w in _FAMILY_WORDS)


SPARKLING_WORDS = {"sparkling", "brut", "champagne", "cava", "cremant", "espumante", "spumante", "prosecco",
                   "sekt", "franciacorta", "frizzante", "mousseux", "nature", "pet", "nat"}


def _sparkling_ok(core_tokens, variety_slug: str, wine_type: str) -> bool:
    """스파클링은 스파클링 리뷰끼리만 (스틸 와인 리뷰가 섞이면 타닌 같은 특성이 잘못 붙음)."""
    is_sp = bool(SPARKLING_WORDS & set(core_tokens)) or any(w in variety_slug for w in ("sparkling", "champagne"))
    return is_sp == (wine_type == "Sparkling")


def _rose_ok(core_tokens, variety_slug: str, wine_type: str) -> bool:
    """로제와 레드·화이트를 섞지 않는다 (같은 이름의 로제 버전이 흔함)."""
    is_rose = bool(ROSE_WORDS & set(core_tokens)) or "rose" in variety_slug
    return is_rose == (wine_type == "Rosé")


def _distinct(tokens, grape_tokens: set, winery_tokens: set) -> set:
    return {t for t in tokens if t not in NAME_GENERIC and t not in grape_tokens
            and t not in winery_tokens and len(t) > 1}


def load_winemag(path) -> pd.DataFrame:
    cols = ["country", "description", "points", "price", "title", "variety", "winery", "province", "region_1",
            "taster_name"]
    m = pd.read_csv(path, usecols=lambda c: c in cols).dropna(subset=["description", "winery", "country"])
    m["country"] = m["country"].replace(COUNTRY_FIX)
    m["country_slug"] = m["country"].map(slug)
    m["province_slug"] = m["province"].fillna("").map(slug) if "province" in m else ""
    m["region_slug"] = m["region_1"].fillna("").map(slug) if "region_1" in m else ""
    m["wcore"] = m["winery"].map(winery_core)
    m["core"] = [_title_core(t, w) for t, w in zip(m["title"], m["winery"])]
    m["core_tokens"] = m["core"].map(lambda c: frozenset(_tokens(c)))
    # 괄호 밖(퀴베 이름) 단어. 괄호 안은 산지라서 같은 생산자의 여러 와인이 공유한다
    m["main_tokens"] = [frozenset(_tokens(_title_core(re.sub(r"\(.*?\)", " ", str(t)), w)))
                        for t, w in zip(m["title"], m["winery"])]
    m["variety_slug"] = m["variety"].fillna("").map(slug)
    m["text"] = m["description"].str.lower()
    # 리뷰 제목의 빈티지 연도 ('Campolargo 2009 Calda …' → '2009', NV는 'N.V.')
    m["vintage"] = m["title"].str.extract(r"\b((?:19|20)\d\d)\b")[0]
    m.loc[m["vintage"].isna() & m["title"].str.contains(r"\bNV\b", regex=True), "vintage"] = "N.V."
    return m


def _winery_index(m: pd.DataFrame) -> dict:
    """국가별 {와이너리 핵심 단어 집합: 행 번호들}"""
    idx: dict = {}
    for (c, wc), g in m.groupby(["country_slug", "wcore"]).groups.items():
        if wc:
            idx.setdefault(c, {})[wc] = g
    return idx


def _find_winery(idx: dict, country: str, wname: str) -> list:
    """같은 국가에서 와이너리 핵심 단어가 같거나, 한쪽이 다른 쪽을 포함하면 같은 와이너리로 본다."""
    core = winery_core(wname)
    by_c = idx.get(slug(country), {})
    if not core:
        return []
    if core in by_c:
        return list(by_c[core])
    hits = []
    for wc, rows in by_c.items():
        small = wc if len(wc) <= len(core) else core
        if (wc <= core or core <= wc) and sum(len(t) for t in small) >= 5:
            hits.extend(rows)
    return hits


def extract_features(texts: list[str]) -> dict:
    out = {}
    for dim, pats in _DIM_RE.items():
        scores = []
        for t in texts:
            hits = [s for s, rx in pats if rx.search(t)]
            if hits:
                scores.append(float(np.mean(hits)))
        out[f"{dim}_text"] = round(float(np.mean(scores)), 2) if scores else np.nan
        out[f"{dim}_n"] = len(scores)   # 이 특성의 근거가 된 리뷰 수 (신뢰도)
    for k, rx in _AROMA_RE.items():
        out[f"aroma_{k}"] = round(sum(bool(rx.search(t)) for t in texts) / len(texts), 3)
    return out


def _aroma_list(prof: pd.DataFrame, wm: dict) -> pd.DataFrame:
    aroma_cols = [c for c in prof.columns if c.startswith("aroma_")]
    if aroma_cols:
        prof["aroma_notes"] = [
            [c[len("aroma_"):] for c in sorted(aroma_cols, key=lambda c: -r[c])
             if not pd.isna(r[c]) and r[c] >= wm["aroma_min_share"]][: wm["max_aromas"]]
            for r in prof[aroma_cols].to_dict("records")]
        prof = prof.drop(columns=aroma_cols)
    else:
        prof["aroma_notes"] = [[] for _ in range(len(prof))]
    for c in ["body_text", "acidity_text", "tannin_text", "sweetness_text", "critic_points"]:
        if c not in prof:
            prof[c] = np.nan
    for c in ["body_n", "acidity_n", "tannin_n", "sweetness_n"]:
        prof[c] = prof[c].fillna(0).astype(int) if c in prof else 0
    return prof


class TypicalIndex:
    """산지(region_1) · 주(province) · 국가별 WineEnthusiast 리뷰 위치. 대표 특성 계산용."""

    def __init__(self, m: pd.DataFrame):
        self.m = m
        self.by = {
            "region": m[m["region_slug"] != ""].groupby(["country_slug", "region_slug"]).groups,
            "province": m[m["province_slug"] != ""].groupby(["country_slug", "province_slug"]).groups,
            "country": m.groupby("country_slug").groups,
        }
        self.cache: dict = {}

    def rows(self, level: str, country: str, region: str):
        if level == "country":
            return self.by["country"].get(slug(country))
        return self.by[level].get((slug(country), slug(region)))


def typical_profile(w, tix: TypicalIndex, cfg: dict) -> dict | None:
    """매칭 안 된 와인에 '같은 산지 × 같은 품종(블렌드는 같은 색의 블렌드)'의 대표 특성을 붙인다.

    이 와인의 리뷰가 아니라 비슷한 와인들의 평균이므로, 평론가 점수와 가격은 넣지 않는다.
    산지(region_1) → 주(province) → 국가 순으로, 리뷰가 min_typical_reviews 이상인 첫 단계를 쓴다.
    """
    wm = cfg["winemag"]
    grapes = [g for g in w.grapes if g]
    grape_slugs = {slug(g) for g in grapes} | {slug(p) for g in grapes for p in str(g).split("/")}
    single = len(grapes) == 1
    key = (w.Country, w.RegionName, tuple(sorted(grape_slugs)), w.Type)
    if key in tix.cache:
        return tix.cache[key]
    out = None
    for level in wm["typical_levels"]:
        if level == "country" and not single:
            continue   # 나라 전체의 블렌드 평균은 너무 넓어서 쓰지 않는다
        idx = tix.rows(level, w.Country, w.RegionName)
        if idx is None or not len(idx):
            continue
        sub = tix.m.loc[idx]
        if single:
            ok = sub["variety_slug"].isin(grape_slugs)
        else:
            ok = sub["variety_slug"].map(lambda v: _variety_ok(v, grape_slugs, w.Type))
        ok &= pd.Series([_rose_ok(ct, v, w.Type) and _sparkling_ok(ct, v, w.Type)
                         for v, ct in zip(sub["variety_slug"], sub["core_tokens"])], index=sub.index)
        sub = sub[ok]
        if len(sub) < wm["min_typical_reviews"]:
            continue
        sub = sub.sample(n=min(len(sub), wm["max_typical_reviews"]), random_state=0)
        place = w.Country if level == "country" else f"{w.RegionName}, {w.Country}"
        style = grapes[0] if single else f"{w.Type.lower()} blends"
        out = {"we_match_level": f"{level}_variety", "we_n_reviews": len(sub),
               "we_basis": f"{style} from {place}"}
        out.update(extract_features(sub["text"].tolist()))
        # 근거가 부족한 특성은 비운다 (예: 리뷰 300건 중 1건만 타닌을 언급)
        need = max(wm["min_feature_n"], wm["min_feature_share"] * len(sub))
        for dim in DIMENSIONS:
            if out[f"{dim}_n"] < need:
                out[f"{dim}_text"] = np.nan
        break
    tix.cache[key] = out
    return out


def match_and_profile(wines: pd.DataFrame, m: pd.DataFrame, cfg: dict,
                      reviews_out: list | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """X-Wines 와인마다 WineEnthusiast 특성 한 줄. 매칭 안 되면 match_level = none.

    wine 단계: 와인 이름의 구분 단어(품종·색·와이너리 이름 제외)가 리뷰 제목에 name_threshold 이상 들어 있고,
               품종·색이 맞아야 한다. 이름이 품종뿐인 와인(예: 'Pinot Noir')은 리뷰 제목에도
               구분 단어가 없고 품종이 같아야 한다 ('Reserve Pinot Noir'는 다른 와인으로 봄).
    producer_variety 단계: 같은 와이너리의 같은 품종·같은 색 리뷰가 min_reviews 이상일 때.

    reviews_out 에 리스트를 넘기면, wine 단계(같은 와인)로 매칭된 리뷰 원문을 한 줄씩 담는다 (앱의 '평론가 리뷰').
    반환: (와인 단위 특성, 와인×빈티지 단위 특성)
    빈티지 단위는 wine 단계로 매칭된 와인만 만든다. producer_variety는 다른 와인의 리뷰라서
    연도가 같아도 그 와인의 그해 맛이 아니기 때문이다.
    """
    wm = cfg["winemag"]
    idx = _winery_index(m)
    tix = TypicalIndex(m)
    cache: dict = {}
    rows, vrows = [], []
    for w in wines.itertuples(index=False):
        rec = {"WineID": w.WineID, "we_match_level": "none", "we_n_reviews": 0}
        key = (w.WineryName, w.Country)
        if key not in cache:
            cache[key] = m.loc[_find_winery(idx, w.Country, w.WineryName)]
        cand = cache[key]
        if len(cand):
            grape_slugs = {slug(g) for g in w.grapes} | {slug(p) for g in w.grapes for p in str(g).split("/")}
            grape_tokens = {t for g in grape_slugs for t in g.split("_")}
            wtokens = set(winery_core(w.WineryName)) | set(_tokens(w.WineryName))
            dx = _distinct(_tokens(w.WineName), grape_tokens, wtokens)
            var_ok = pd.Series([_variety_ok(v, grape_slugs, w.Type) and _rose_ok(ct, v, w.Type)
                                and _sparkling_ok(ct, v, w.Type)
                                for v, ct in zip(cand["variety_slug"], cand["core_tokens"])], index=cand.index)
            if dx:
                cover = cand["core_tokens"].map(lambda ct: len(dx & ct) / len(dx))
                # 퀴베 이름(괄호 밖)에서 한 단어 이상 맞아야 한다. 산지 이름만 맞으면 모두 맞고
                # 리뷰 쪽에 다른 퀴베 이름이 없을 때(산지명 와인)만 인정
                in_main = cand["main_tokens"].map(lambda mt: bool(dx & mt))
                plain = cand["main_tokens"].map(lambda mt: not _distinct(mt, grape_tokens, wtokens))
                ok_name = (cover >= wm["name_threshold"]) & (in_main | ((cover == 1) & plain))
                hit = cand[ok_name & var_ok]
            else:
                same_var = cand["variety_slug"].isin(grape_slugs)
                no_extra = cand["core_tokens"].map(lambda ct: not _distinct(ct, grape_tokens, wtokens))
                hit = cand[same_var & no_extra]
            level = "wine"
            if hit.empty:
                hit = cand[cand["variety_slug"].isin(grape_slugs) & var_ok] if len(grape_slugs) <= 2 else cand.iloc[0:0]
                level = "producer_variety"
            if len(hit) >= (1 if level == "wine" else wm["min_reviews"]):
                hit = hit.head(wm["max_reviews_per_wine"])
                rec.update(extract_features(hit["text"].tolist()))
                rec.update({
                    "we_match_level": level,
                    "we_n_reviews": len(hit),
                    "critic_points": round(float(hit["points"].mean()), 1),
                    "we_price_usd": float(hit["price"].median()) if hit["price"].notna().any() else np.nan,
                    "we_title_example": hit["title"].iat[0],
                    "we_basis": (hit["title"].iat[0] if level == "wine"
                                 else f"{w.WineryName} {join_en(list(w.grapes[:2]))}"),
                })
                if level == "wine" and reviews_out is not None:
                    for h in hit.itertuples(index=False):
                        reviews_out.append({"WineID": w.WineID, "we_title": h.title, "vintage": h.vintage,
                                            "points": h.points, "price_usd": h.price,
                                            "taster": getattr(h, "taster_name", None), "description": h.description})
                if level == "wine":
                    for vint, g in hit.dropna(subset=["vintage"]).groupby("vintage"):
                        v = {"WineID": w.WineID, "vintage": vint, "we_n_reviews": len(g),
                             "critic_points": round(float(g["points"].mean()), 1)}
                        v.update(extract_features(g["text"].tolist()))
                        vrows.append(v)
        if rec["we_match_level"] == "none" and wm.get("typical_levels"):
            t = typical_profile(w, tix, cfg)
            if t:
                rec.update(t)
        rows.append(rec)
    prof = _aroma_list(pd.DataFrame(rows), wm)
    for c in ["we_price_usd", "we_title_example", "we_basis"]:
        if c not in prof:
            prof[c] = np.nan
    vcols = ["WineID", "vintage", "we_n_reviews", "critic_points"]
    vprof = _aroma_list(pd.DataFrame(vrows, columns=vcols) if not vrows else pd.DataFrame(vrows), wm)
    return prof, vprof


def describe_level(x, low: str, mid: str, high: str) -> str | None:
    if pd.isna(x):
        return None
    return high if x >= 3.5 else low if x <= 2.5 else mid


EXACT_LEVELS = ("wine", "producer_variety")
TYPICAL_LEVELS = ("region_variety", "province_variety", "country_variety")

AROMA_KO = {
    "red_fruit": "붉은 과일", "black_fruit": "검은 과일", "citrus": "시트러스",
    "orchard_fruit": "사과·배·복숭아", "tropical_fruit": "열대 과일", "floral": "꽃",
    "herbal": "허브", "spice": "스파이스", "oak": "오크·바닐라", "earth": "흙·미네랄",
    "sweet_notes": "꿀·캐러멜",
}
