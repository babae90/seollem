"""3단계: 원천 CSV 정리 → data/interim/wines.pkl, ratings.pkl

- 와인: 리스트 컬럼 파싱, 바디·산도 점수화, 도수 이상치 정리, 쉬운 맛 라벨
- 필터: 국가·산지·와인 타입·최소 평점 수 (config의 filter). full 버전 크기 조절용
- 평점: 나눠 읽기(full 대응), 없는 와인 제거, 같은 사용자-와인 중복 정리, (선택) 사용자 샘플링
- WineEnthusiast 매칭과 맛 특성 추출 (src/taste.py)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common import (ACID_SCORE, BODY_SCORE, ROOT, SWEETNESS_EST, abv_band,  # noqa: E402
                        easy_label, find_xwines_files, get_logger, get_paths, load_config, parse_list)
from src.taste import load_winemag, match_and_profile  # noqa: E402

log = get_logger("03_preprocess")

WINE_COLS = ["WineID", "WineName", "Type", "Elaborate", "Grapes", "Harmonize", "ABV", "Body",
             "Acidity", "Code", "Country", "RegionID", "RegionName", "WineryID", "WineryName"]
RATING_COLS = ["RatingID", "UserID", "WineID", "Vintage", "Rating", "Date"]


def load_wines(path: Path) -> pd.DataFrame:
    w = pd.read_csv(path)
    missing = set(WINE_COLS) - set(w.columns)
    if missing:
        sys.exit(f"와인 파일에 컬럼이 없습니다: {missing}")
    w = w[WINE_COLS].drop_duplicates("WineID").copy()
    w["WineID"] = w["WineID"].astype(int)
    w["grapes"] = w["Grapes"].map(parse_list)
    w["foods"] = w["Harmonize"].map(parse_list)
    w["ABV"] = pd.to_numeric(w["ABV"], errors="coerce")
    w.loc[(w["ABV"] < 3) | (w["ABV"] > 25), "ABV"] = np.nan   # 48% 같은 입력 오류 제거
    w["abv_band"] = w["ABV"].map(abv_band)
    w["body_score"] = w["Body"].map(BODY_SCORE)
    w["acidity_score"] = w["Acidity"].map(ACID_SCORE)
    w["sweetness_est"] = w["Type"].map(SWEETNESS_EST)
    parts = w["Elaborate"].fillna("Unknown").str.split("/", n=1)
    w["style_kind"] = parts.str[0].str.strip()                       # Varietal | Assemblage
    w["style_detail"] = parts.str[1].fillna("").str.strip()           # 100%, Bordeaux Red Blend …
    labels = [easy_label(t, None if pd.isna(b) else int(b), None if pd.isna(a) else int(a))
              for t, b, a in zip(w["Type"], w["body_score"], w["acidity_score"])]
    w["easy_label_en"] = [x[0] for x in labels]
    w["easy_label_ko"] = [x[1] for x in labels]
    for c in ["RegionID", "WineryID"]:
        w[c] = pd.to_numeric(w[c], errors="coerce").astype("Int64")
    return w.reset_index(drop=True)


def filter_wines(w: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    f = cfg["filter"]
    n0 = len(w)
    if f["countries"]:
        w = w[w["Country"].isin(f["countries"])]
    if f["exclude_countries"]:
        w = w[~w["Country"].isin(f["exclude_countries"])]
    if f["regions"]:
        w = w[w["RegionName"].isin(f["regions"])]
    if f["wine_types"]:
        w = w[w["Type"].isin(f["wine_types"])]
    if len(w) < n0:
        log.info("필터 적용: 와인 %d → %d개 (국가 %s, 산지 %s, 타입 %s)", n0, len(w),
                 f["countries"] or "전체", f["regions"] or "전체", f["wine_types"] or "전체")
    if w.empty:
        sys.exit("필터 조건에 맞는 와인이 없습니다. config의 filter 값(영문 국가명 등)을 확인하세요.")
    return w.reset_index(drop=True)


def load_ratings(path: Path, wine_ids: set, cfg: dict) -> pd.DataFrame:
    usecols = lambda c: c in RATING_COLS  # noqa: E731
    # full 버전(2,100만 건)도 메모리에 들어가도록 나눠 읽으며 필터된 와인만 남긴다
    parts, n0 = [], 0
    for chunk in pd.read_csv(path, usecols=usecols, dtype={"Vintage": str}, chunksize=2_000_000):
        missing = set(RATING_COLS) - set(chunk.columns)
        if missing:
            sys.exit(f"평점 파일에 컬럼이 없습니다: {missing}")
        n0 += len(chunk)
        parts.append(chunk[pd.to_numeric(chunk["WineID"], errors="coerce").isin(wine_ids)])
    r = pd.concat(parts, ignore_index=True)
    r["Date"] = pd.to_datetime(r["Date"], errors="coerce", utc=True)
    r["Rating"] = pd.to_numeric(r["Rating"], errors="coerce")
    r = r.dropna(subset=["Date", "Rating", "UserID", "WineID"])
    r["UserID"] = r["UserID"].astype(int)
    r["WineID"] = r["WineID"].astype(int)
    r = r[r["WineID"].isin(wine_ids)]
    min_wr = cfg["filter"]["min_wine_ratings"]
    if min_wr:
        cnt = r["WineID"].value_counts()
        r = r[r["WineID"].isin(cnt[cnt >= min_wr].index)]

    max_users = cfg["interaction"]["max_users"]
    if max_users:
        users = r["UserID"].drop_duplicates().sample(
            n=min(max_users, r["UserID"].nunique()), random_state=cfg["interaction"]["random_seed"])
        r = r[r["UserID"].isin(set(users))]

    keep = cfg["interaction"]["dedupe"]
    r = r.sort_values(["Date", "RatingID"])
    r = r.drop_duplicates(["UserID", "WineID"], keep=keep)
    r["Vintage"] = r["Vintage"].fillna("N.V.").astype(str)
    log.info("평점 %d → %d건 (필터·날짜 오류·중복 제거)", n0, len(r))
    return r.reset_index(drop=True)


def save_critic_reviews(reviews: list, cfg: dict) -> None:
    """같은 와인으로 매칭된 WineEnthusiast 리뷰 원문 → meta/critic_reviews.csv (앱의 '평론가 리뷰' 탭)."""
    P = get_paths(cfg)
    df = pd.DataFrame(reviews, columns=["WineID", "we_title", "vintage", "points", "price_usd", "taster", "description"])
    df.insert(0, "item_id", "WINE_" + df["WineID"].astype(int).astype(str))
    df = df.drop(columns="WineID").drop_duplicates(["item_id", "we_title", "description"])
    P["meta"].mkdir(parents=True, exist_ok=True)
    df.to_csv(P["meta"] / "critic_reviews.csv", index=False)
    log.info("평론가 리뷰 원문 %d건 (와인 %d개) → meta/critic_reviews.csv", len(df), df["item_id"].nunique())


def add_critic_profiles(wines: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    wm = cfg["winemag"]
    path = ROOT / wm["dir"] / wm["file"]
    if not path.exists():
        sys.exit(f"{path} 이 없습니다. python scripts/02_fetch_winemag.py 를 먼저 실행하거나 "
                 f"config의 winemag.enabled를 false로 바꾸세요.")
    m = load_winemag(path)
    reviews: list = []
    prof, vprof = match_and_profile(wines, m, cfg, reviews_out=reviews)
    save_critic_reviews(reviews, cfg)
    wines = wines.merge(prof, on="WineID", how="left")
    lv = wines["we_match_level"].value_counts().to_dict()
    log.info("WineEnthusiast 매칭: %s (전체 %d개)", lv, len(wines))
    log.info("빈티지별 전문가 특성: 와인×빈티지 %d개 (와인 %d개)", len(vprof), vprof["WineID"].nunique() if len(vprof) else 0)
    return wines, vprof


def main() -> None:
    cfg = load_config()
    P = get_paths(cfg)
    src = ROOT / cfg["source"]["xwines_dir"] / cfg["dataset_version"]
    wf, rf = find_xwines_files(src)
    if len(wf) != 1 or len(rf) != 1:
        sys.exit(f"{src} 에 와인 CSV {len(wf)}개, 평점 CSV {len(rf)}개가 있습니다. 각각 1개만 있어야 합니다. "
                 f"먼저 python scripts/01_fetch_xwines.py --version {cfg['dataset_version']} 를 실행하세요.")
    wines = filter_wines(load_wines(wf[0]), cfg)
    ratings = load_ratings(rf[0], set(wines["WineID"]), cfg)
    wines = wines[wines["WineID"].isin(set(ratings["WineID"]))].reset_index(drop=True)
    vprof = pd.DataFrame(columns=["WineID", "vintage"])
    if cfg["winemag"]["enabled"]:
        wines, vprof = add_critic_profiles(wines, cfg)
    else:
        wines["we_match_level"] = "none"
    vprof.to_pickle(P["interim"] / "critic_vintage.pkl")

    wines.to_pickle(P["interim"] / "wines.pkl")
    ratings.to_pickle(P["interim"] / "ratings.pkl")
    log.info("와인 %d개, 평점 %d건, 사용자 %d명, 기간 %s ~ %s",
             len(wines), len(ratings), ratings["UserID"].nunique(),
             ratings["Date"].min().date(), ratings["Date"].max().date())


if __name__ == "__main__":
    main()
