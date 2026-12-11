"""5단계: 아이템·보조 엔티티·KG → raw/items.csv, auxs.csv, kg.csv, relations.csv + meta/items_meta.csv

모델팀 요청 반영:
- 모든 보조 엔티티는 아이템과 직접 연결된다.
- 보조 엔티티끼리의 관계 3종이 2-hop 경로를 만든다 (산지→국가, 포도→와인 타입, 음식→와인 타입).
- 구분력이 없는 보조 엔티티(아이템 90% 이상과 연결)는 KG에서 뺀다.
- KG는 와인 속성만으로 만들고 평점은 쓰지 않는다. 모델팀이 어떻게 나눠도 정답이 KG에 섞이지 않는다.
- items_meta의 인기·평균 평점은 평점 전체로 계산한 UX·후처리용 값이다 (모델 입력 아님).
  모델팀이 평가에 쓸 때는 자기 train 분할로 다시 계산해야 한다.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common import (ABV_BAND_NAME, ROOT, TYPE_KO, get_logger, get_paths, is_missing,  # noqa: E402
                        load_config, slug)
from src.taste import AROMA_KO, AROMAS, describe_level  # noqa: E402

log = get_logger("05_kg")

RELATIONS = [
    # relation, head_type, tail_type, sentence, reverse_sentence
    ("wn:isWineType", "item", "wine_type", "{head} is a {tail} wine.", "{tail} wines include {head}."),
    ("wn:madeFromGrape", "item", "grape", "{head} is made from {tail}.", "{tail} is used to make {head}."),
    ("wn:hasStyle", "item", "style", "{head} is made as a {tail} wine.", "{tail} wines include {head}."),
    ("wn:producedInCountry", "item", "country", "{head} is produced in {tail}.", "{tail} produces {head}."),
    ("wn:producedInRegion", "item", "region", "{head} comes from the {tail} region.",
     "The {tail} region produces {head}."),
    ("wn:madeByWinery", "item", "winery", "{head} is made by {tail}.", "{tail} makes {head}."),
    ("wn:hasBody", "item", "body", "{head} is {tail}.", "{tail} wines include {head}."),
    ("wn:hasAcidity", "item", "acidity", "{head} has {tail}.", "Wines with {tail} include {head}."),
    ("wn:inAbvBand", "item", "abv_band", "{head} has {tail}.", "Wines with {tail} include {head}."),
    ("wn:pairsWithFood", "item", "food", "{head} pairs well with {tail}.", "{tail} pairs well with {head}."),
    ("wn:hasAromaNote", "item", "aroma", "{head} shows {tail} aromas.", "Wines with {tail} aromas include {head}."),
    ("wn:hasTannin", "item", "tannin", "{head} has {tail}.", "Wines with {tail} include {head}."),
    ("wn:hasSweetness", "item", "sweetness", "{head} tastes {tail}.", "{tail} wines include {head}."),
    ("wn:inPriceBand", "item", "price_band", "{head} is a {tail} wine.", "{tail} wines include {head}."),
    ("wn:regionInCountry", "region", "country", "{head} is a wine region in {tail}.",
     "{tail} contains the {head} wine region."),
    ("wn:grapeMostlyMakes", "grape", "wine_type", "{head} is mostly used for {tail} wines.",
     "{tail} wines are often made from {head}."),
    ("wn:foodSuitsType", "food", "wine_type", "{head} usually pairs with {tail} wines.",
     "{tail} wines usually pair with {head}."),
]
REL_BY_TAIL = {r[2]: r[0] for r in RELATIONS if r[1] == "item"}


def item_name(w) -> str:
    where = ", ".join(x for x in [w.RegionName, w.Country] if not is_missing(x))
    return f"{w.WineName} by {w.WineryName}, a {w.Type.lower()} wine{' from ' + where if where else ''}"


def item_aux_links(w) -> list[tuple[str, str, str]]:
    """(aux_type, aux_id, aux_name) 목록."""
    out = [("wine_type", f"type:{slug(w.Type)}", w.Type)]
    for g in w.grapes:
        out.append(("grape", f"grape:{slug(g)}", g))
    style_name = w.style_kind if not w.style_detail else f"{w.style_kind} ({w.style_detail})"
    out.append(("style", f"style:{slug(style_name)}", style_name.replace("Assemblage", "blend")
                .replace("Varietal", "varietal")))
    if not is_missing(w.Country):
        out.append(("country", f"country:{slug(w.Code if not is_missing(w.Code) else w.Country)}", w.Country))
    if not pd.isna(w.RegionID):
        out.append(("region", f"region:{int(w.RegionID)}", f"{w.RegionName} ({w.Country})"))
    if not pd.isna(w.WineryID):
        out.append(("winery", f"winery:{int(w.WineryID)}", f"{w.WineryName} ({w.Country})"))
    if not is_missing(w.Body):
        out.append(("body", f"body:{slug(w.Body)}", w.Body.lower()))
    if not is_missing(w.Acidity):
        out.append(("acidity", f"acidity:{slug(w.Acidity)}", f"{w.Acidity.lower()} acidity"))
    if not is_missing(w.abv_band):
        out.append(("abv_band", f"abv:{w.abv_band}", ABV_BAND_NAME[w.abv_band]))
    # WineEnthusiast에서 뽑은 특성 (매칭된 와인만)
    notes = getattr(w, "aroma_notes", None)
    for a in notes if isinstance(notes, list) else []:
        out.append(("aroma", f"aroma:{a}", AROMAS[a][0]))
    tan = describe_level(getattr(w, "tannin_text", np.nan), "soft", "fine", "firm")
    if tan:
        out.append(("tannin", f"tannin:{tan}", f"{tan} tannins"))
    sw = describe_level(getattr(w, "sweetness_text", np.nan), "dry", "off-dry", "sweet")
    if sw:
        out.append(("sweetness", f"sweetness:{slug(sw)}", sw))
    band = getattr(w, "price_band", None)
    if isinstance(band, str):
        out.append(("price_band", f"price:{slug(w.Type)}_{band}", f"{band}-priced {w.Type.lower()}"))
    return out


def add_price_band(w: pd.DataFrame) -> pd.DataFrame:
    """WineEnthusiast 미국 가격(USD)으로 같은 와인 타입 안 3분위 (자동차 KG의 inPriceBand와 같은 방식)."""
    w["price_band"] = None
    for t, g in w[w["we_price_usd"].notna()].groupby("Type"):
        if len(g) >= 3:
            q = g["we_price_usd"].rank(pct=True)
            w.loc[g.index, "price_band"] = np.where(q <= 1 / 3, "low", np.where(q <= 2 / 3, "mid", "high"))
    return w


def load_prices(cfg: dict) -> pd.DataFrame:
    """국내 가격: 직접 조사(manual) > 네이버 쇼핑 API(naver). 둘 다 없으면 빈 표."""
    pc = cfg["price"]
    d = ROOT / pc["dir"]
    frames = []
    for fname, src in [(pc["manual_file"], "manual"), (pc["naver_file"], "naver")]:
        p = d / fname
        if p.exists():
            f = pd.read_csv(p)
            if {"item_id", "price_krw"} <= set(f.columns):
                f = f.dropna(subset=["price_krw"]).assign(price_source=src)
                keep = [c for c in ["item_id", "price_krw", "price_source", "n_offers"] if c in f.columns]
                frames.append(f[keep])
    if not frames:
        return pd.DataFrame(columns=["item_id", "price_krw", "price_source", "n_offers"])
    return pd.concat(frames).drop_duplicates("item_id", keep="first")


def build_vintage_meta(rm: pd.DataFrame, item_ids: set, cfg: dict) -> pd.DataFrame:
    """와인 × 빈티지별 평점 요약. 모델은 와인을 추천하고, 화면에서 이 표로 빈티지를 고른다.

    평점 1~2건짜리 빈티지가 1위가 되지 않도록, 빈티지 평균을 와인 전체 평균 쪽으로 당긴
    adj_avg_rating(베이지안 평균)으로 순위를 매긴다.
    """
    vc = cfg["vintage"]
    k = vc["shrink_k"]
    rm = rm[rm["item_id"].isin(item_ids)].copy()
    rm["vintage"] = rm["vintage"].astype(str)
    rm.loc[~rm["vintage"].str.isdigit(), "vintage"] = "N.V."
    wine = rm.groupby("item_id")["rating"].agg(wine_avg_rating="mean", wine_n_ratings="size")
    v = rm.groupby(["item_id", "vintage"]).agg(n_ratings=("rating", "size"), avg_rating=("rating", "mean"),
                                               n_positive=("positive", "sum")).reset_index()
    v = v.join(wine, on="item_id")
    v["positive_ratio"] = (v["n_positive"] / v["n_ratings"]).round(3)
    v["adj_avg_rating"] = ((v["n_ratings"] * v["avg_rating"] + k * v["wine_avg_rating"])
                           / (v["n_ratings"] + k)).round(3)
    v["diff_vs_wine"] = (v["adj_avg_rating"] - v["wine_avg_rating"]).round(3)
    v["reliable"] = v["n_ratings"] >= vc["min_ratings"]
    v["rank_in_wine"] = v.groupby("item_id")["adj_avg_rating"].rank(ascending=False, method="min").astype(int)
    best = v[v["reliable"]].sort_values(["item_id", "adj_avg_rating", "n_ratings"], ascending=[True, False, False])
    v["is_best_vintage"] = v.index.isin(best.drop_duplicates("item_id").index)
    v["avg_rating"] = v["avg_rating"].round(3)
    v["wine_avg_rating"] = v["wine_avg_rating"].round(3)
    cols = ["item_id", "vintage", "n_ratings", "avg_rating", "n_positive", "positive_ratio",
            "adj_avg_rating", "wine_avg_rating", "wine_n_ratings", "diff_vs_wine", "reliable",
            "rank_in_wine", "is_best_vintage"]
    # 그해 WineEnthusiast 리뷰에서 뽑은 맛 특성 (wine 단계로 매칭된 와인만)
    cvp = ROOT / cfg["paths"]["interim"] / "critic_vintage.pkl"
    cv = pd.read_pickle(cvp) if cvp.exists() else pd.DataFrame()
    crit_cols = ["critic_n_reviews", "critic_points", "critic_body", "critic_acidity", "critic_tannin",
                 "critic_sweetness", "critic_aromas", "critic_aromas_ko"]
    if len(cv):
        cv = cv.assign(item_id="WINE_" + cv["WineID"].astype(int).astype(str), vintage=cv["vintage"].astype(str))
        cv = cv[cv["item_id"].isin(item_ids)]
        cv["critic_aromas"] = cv["aroma_notes"].map(lambda x: "; ".join(x) if isinstance(x, list) else "")
        cv["critic_aromas_ko"] = cv["aroma_notes"].map(
            lambda x: "; ".join(AROMA_KO[a] for a in x) if isinstance(x, list) else "")
        cv = cv.rename(columns={"we_n_reviews": "critic_n_reviews", "body_text": "critic_body",
                                "acidity_text": "critic_acidity", "tannin_text": "critic_tannin",
                                "sweetness_text": "critic_sweetness"})
        # 평점은 없고 전문가 리뷰만 있는 빈티지도 남긴다 (화면에서 '평론가 의견만 있음'으로 표시 가능)
        v = v.merge(cv[["item_id", "vintage"] + crit_cols], on=["item_id", "vintage"], how="outer")
        v["n_ratings"] = v["n_ratings"].fillna(0).astype(int)
        v["n_positive"] = v["n_positive"].fillna(0).astype(int)
        v["reliable"] = v["reliable"].fillna(False).astype(bool)
        v["is_best_vintage"] = v["is_best_vintage"].fillna(False).astype(bool)
        v["rank_in_wine"] = v["rank_in_wine"].astype("Int64")
        wine2 = v.groupby("item_id")[["wine_avg_rating", "wine_n_ratings"]].transform("first")
        v[["wine_avg_rating", "wine_n_ratings"]] = wine2
    else:
        for c in crit_cols:
            v[c] = np.nan
    return v[cols + crit_cols].sort_values(["item_id", "rank_in_wine", "vintage"])


def main() -> None:
    cfg = load_config()
    P = get_paths(cfg)
    kc = cfg["kg"]
    wines = pd.read_pickle(P["interim"] / "wines.pkl")
    im = pd.read_csv(P["meta"] / "interaction_meta.csv")
    rm = pd.read_csv(P["meta"] / "rating_mix.csv")

    # 아이템 = 상호작용에 나온 와인
    item_ids = sorted(im["item_id"].unique(), key=lambda x: int(x.split("_")[1]))
    w = wines.set_index("WineID").loc[[int(i.split("_")[1]) for i in item_ids]].reset_index()
    w["item_id"] = "WINE_" + w["WineID"].astype(str)
    if "we_price_usd" not in w:
        w["we_price_usd"] = np.nan
    w = add_price_band(w)
    n_items = len(w)

    # 아이템 → 보조 엔티티
    links, names, atype = [], {}, {}
    for row in w.itertuples(index=False):
        for t, aid, nm in item_aux_links(row):
            links.append((row.item_id, t, aid))
            names.setdefault(aid, nm)
            atype[aid] = t
        for f in row.foods[: kc["max_foods"]]:
            aid = f"food:{slug(f)}"
            links.append((row.item_id, "food", aid))
            names.setdefault(aid, f)
            atype[aid] = "food"
    links = pd.DataFrame(links, columns=["item_id", "aux_type", "aux_id"]).drop_duplicates()

    deg = links.groupby("aux_id")["item_id"].nunique()
    sparse_types = {"grape", "region", "winery"}
    too_sparse = {a for a, d in deg.items() if atype[a] in sparse_types and d < kc["min_items_per_aux"]}
    too_common = {a for a, d in deg.items() if d / n_items >= kc["drop_aux_item_ratio"] and n_items >= 20}
    links = links[~links["aux_id"].isin(too_sparse | too_common)]
    kept = set(links["aux_id"])
    deg = links.groupby("aux_id")["item_id"].nunique()
    heavy = sorted(a for a, d in deg.items() if d / n_items >= kc["warn_aux_item_ratio"])

    kg = [("item", r.item_id, REL_BY_TAIL[r.aux_type], r.aux_type, r.aux_id) for r in links.itertuples()]

    # 보조 엔티티끼리의 관계 (2-hop)
    country_of_region = {}
    for row in w.itertuples(index=False):
        if not pd.isna(row.RegionID) and not is_missing(row.Country):
            country_of_region[f"region:{int(row.RegionID)}"] = \
                f"country:{slug(row.Code if not is_missing(row.Code) else row.Country)}"
    for reg, ctry in country_of_region.items():
        if reg in kept and ctry in kept:
            kg.append(("region", reg, "wn:regionInCountry", "country", ctry))

    type_of_item = dict(zip(w["item_id"], "type:" + w["Type"].map(slug)))
    for src_type, rel in [("grape", "wn:grapeMostlyMakes"), ("food", "wn:foodSuitsType")]:
        sub = links[links["aux_type"] == src_type].assign(t=lambda d: d["item_id"].map(type_of_item))
        for aid, grp in sub.groupby("aux_id"):
            share = grp["t"].value_counts(normalize=True)
            if share.iat[0] >= kc["majority_ratio"] and share.index[0] in kept:
                kg.append((src_type, aid, rel, "wine_type", share.index[0]))

    kg = pd.DataFrame(kg, columns=["head_type", "head", "relation", "tail_type", "tail"]).drop_duplicates()
    used_rel = set(kg["relation"])
    rel_df = pd.DataFrame([r for r in RELATIONS if r[0] in used_rel],
                          columns=["relation", "head_type", "tail_type", "sentence", "reverse_sentence"])

    auxs = pd.DataFrame({"aux_id": sorted(kept)})
    auxs["name"] = auxs["aux_id"].map(names)
    auxs["aux_type"] = auxs["aux_id"].map(atype)
    auxs = auxs.sort_values(["aux_type", "aux_id"])

    items = pd.DataFrame({"item_id": w["item_id"], "name": [item_name(r) for r in w.itertuples(index=False)]})

    # raw 4개
    items.to_csv(P["raw"] / "items.csv", index=False)
    auxs.to_csv(P["raw"] / "auxs.csv", index=False)
    kg.to_csv(P["raw"] / "kg.csv", index=False)
    rel_df.to_csv(P["raw"] / "relations.csv", index=False)

    # meta/items_meta.csv (UX 필터·후처리용, 모델 입력 아님)
    stats = rm.groupby("item_id").agg(n_ratings=("rating", "size"),
                                       avg_rating=("rating", "mean"),
                                       n_positive=("positive", "sum"))
    ux = cfg["ux"]
    meta = w.merge(stats, left_on="item_id", right_index=True, how="left")
    meta[["n_ratings", "n_positive"]] = meta[["n_ratings", "n_positive"]].fillna(0).astype(int)
    meta["avg_rating"] = meta["avg_rating"].round(3)
    meta["popularity_rank"] = meta["n_ratings"].rank(ascending=False, method="min").astype(int)
    meta["beginner_friendly"] = ((meta["n_ratings"] >= ux["beginner_min_ratings"])
                                 & (meta["avg_rating"] >= ux["beginner_min_avg"])
                                 & (meta["body_score"].fillna(3) <= ux["beginner_max_body"]))
    meta["type_ko"] = meta["Type"].map(TYPE_KO)
    meta["grapes"] = meta["grapes"].map("; ".join)
    meta["foods"] = meta["foods"].map("; ".join)
    prices = load_prices(cfg)
    meta = meta.drop(columns=[c for c in ["price_krw"] if c in meta]).merge(prices, on="item_id", how="left")
    meta["price_source"] = meta["price_source"].fillna("none")
    for c in ["we_match_level", "we_n_reviews", "we_basis", "critic_points", "body_text", "acidity_text",
              "tannin_text", "sweetness_text", "aroma_notes", "body_n", "acidity_n", "tannin_n", "sweetness_n"]:
        if c not in meta:
            meta[c] = np.nan
    meta["aroma_notes_ko"] = meta["aroma_notes"].map(
        lambda x: "; ".join(AROMA_KO[a] for a in x) if isinstance(x, list) else "")
    meta["aroma_notes"] = meta["aroma_notes"].map(lambda x: "; ".join(x) if isinstance(x, list) else "")
    meta.rename(columns={"WineID": "wine_id", "WineName": "wine_name", "Type": "wine_type",
                         "Body": "body", "Acidity": "acidity", "ABV": "abv", "Country": "country",
                         "RegionName": "region", "WineryName": "winery"})[[
        "item_id", "wine_id", "wine_name", "winery", "country", "region", "wine_type", "type_ko",
        "style_kind", "style_detail", "grapes", "foods", "abv", "abv_band", "body", "body_score",
        "acidity", "acidity_score", "sweetness_est", "easy_label_ko", "easy_label_en",
        "n_ratings", "n_positive", "avg_rating", "popularity_rank",
        "beginner_friendly", "we_match_level", "we_basis", "we_n_reviews", "critic_points",
        "body_text", "body_n", "acidity_text", "acidity_n", "tannin_text", "tannin_n",
        "sweetness_text", "sweetness_n", "aroma_notes", "aroma_notes_ko",
        "we_price_usd", "price_band", "price_krw", "price_source"]].to_csv(P["meta"] / "items_meta.csv", index=False)

    build_vintage_meta(rm, set(items["item_id"]), cfg).to_csv(P["meta"] / "vintage_meta.csv", index=False)

    pd.DataFrame({"aux_id": heavy, "item_ratio": [round(deg[a] / n_items, 3) for a in heavy]}) \
        .to_csv(P["interim"] / "kg_heavy_aux.csv", index=False)
    pd.DataFrame({"aux_id": sorted(too_common)}).to_csv(P["interim"] / "kg_dropped_common.csv", index=False)

    log.info("아이템 %d개, 보조 엔티티 %d개, KG 트리플 %d개, 관계 %d종",
             n_items, len(auxs), len(kg), len(rel_df))
    log.info("희소해서 뺀 보조 엔티티 %d개, 너무 흔해서 뺀 것 %d개, 50%% 이상 쏠림 %d개",
             len(too_sparse), len(too_common), len(heavy))


if __name__ == "__main__":
    main()
