"""4단계: 상호작용과 리뷰 → raw/interactions.jsonl + meta 파일

개인 맞춤 추천용이라 시장·기간(분기·월·연도) 분석은 하지 않는다.
train/valid/test 분할은 모델팀이 하므로 여기서는 나누지 않는다.
- 상호작용 = 긍정 평점(기본 4.0 이상)만. 평점 전체는 meta/rating_mix.csv에 따로 둔다.
- 리뷰에는 그 평점 이전 정보만 넣는다. 모델팀이 어떤 방식으로 나눠도 리뷰가 이후 평점을 담지 않는다.

산출물
  raw/interactions.jsonl        user_id, item_id, review, timestamp
  meta/interaction_meta.csv     상호작용별 수치 (평점, 빈티지, 경험 수준 등)
  meta/rating_mix.csv           평점 전체 (부정 평점 포함)
  meta/users_meta.csv           사용자 요약과 경험 수준
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common import experience_level, get_logger, get_paths, is_missing, join_en, load_config  # noqa: E402
from src.taste import AROMAS, TYPICAL_LEVELS, describe_level  # noqa: E402

log = get_logger("04_interactions")


def add_prior_stats(r: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """각 평점 '이전'까지의 사용자·와인 통계. 현재 평점과 미래 정보는 들어가지 않는다."""
    r = r.sort_values(["Date", "RatingID"]).reset_index(drop=True)
    gu = r.groupby("UserID")
    r["u_prior_n"] = gu.cumcount()
    r["u_prior_mean"] = (gu["Rating"].cumsum() - r["Rating"]) / r["u_prior_n"].replace(0, np.nan)
    for col, name in [("Type", "u_prior_types"), ("Country", "u_prior_countries")]:
        first = (~r.duplicated(["UserID", col])).astype(int)
        r[name] = first.groupby(r["UserID"]).cumsum() - first
    r["experience"] = [experience_level(n, t, c, cfg) for n, t, c in
                       zip(r["u_prior_n"], r["u_prior_types"], r["u_prior_countries"])]
    gi = r.groupby("WineID")
    r["i_prior_n"] = gi.cumcount()
    r["i_prior_mean"] = (gi["Rating"].cumsum() - r["Rating"]) / r["i_prior_n"].replace(0, np.nan)
    return r


def critic_sentences(f: dict, scope: str, typical: bool = False) -> list[str]:
    adjs = [x for x in [
        describe_level(f.get("body_text"), "light-bodied", "medium-bodied", "full-bodied"),
        describe_level(f.get("sweetness_text"), "dry", "off-dry", "sweet"),
    ] if x]
    nouns = [x for x in [
        describe_level(f.get("tannin_text"), "soft tannins", "fine tannins", "firm tannins"),
        describe_level(f.get("acidity_text"), "soft acidity", "balanced acidity", "bright acidity"),
    ] if x]
    notes = f.get("aroma_notes")
    aromas = [AROMAS[a][0] for a in notes] if isinstance(notes, list) else []
    parts, out = [], []
    if adjs or nouns:
        desc = join_en(adjs) if adjs else "a wine"
        if nouns:
            desc += f" with {join_en(nouns)}"
        parts.append(f"describe it as {desc}")
    if aromas:
        parts.append(f"note {join_en(aromas)} aromas")
    if parts and typical:
        # 이 와인이 아니라 비슷한 와인들의 평균임을 문장에 밝힌다
        out.append(f"This wine has no critic review of its own; critics in {scope} "
                   f"{', and '.join(p.replace('describe it as', 'describe them as') for p in parts)}.")
        return out
    if parts:
        out.append(f"Critics in {scope} {', and '.join(parts)}.")
    if not pd.isna(f.get("critic_points")):
        out.append(f"Average critic score: {f['critic_points']:.0f} of 100.")
    return out


def build_review(row, w: dict, first: bool, cfg: dict, cv: dict | None = None) -> str:
    rc = cfg["review"]
    s = []
    # 1) 사용자 프로필 (첫 리뷰에는 자세히, 이후는 짧게)
    #    경험 수준 라벨(beginner 등)은 UX 전용이라 넣지 않는다. 임의 기준이 모델 입력에 섞이지 않도록
    #    이전 평점 수·평균·타입·국가 수 같은 객관적인 숫자만 쓴다. 라벨은 meta 파일에만 있다.
    n = int(row.u_prior_n)
    if first:
        if n == 0:
            s.append("Taster profile: this is the user's first rating in the data.")
        else:
            s.append(f"Taster profile: before this rating the user had rated {n} wine{'' if n == 1 else 's'} "
                     f"(average {row.u_prior_mean:.1f} of 5) across {int(row.u_prior_types)} wine "
                     f"type{'' if row.u_prior_types == 1 else 's'} and {int(row.u_prior_countries)} "
                     f"countr{'y' if row.u_prior_countries == 1 else 'ies'}.")
    else:
        s.append(f"Earlier ratings by this user: {n}.")

    # 2) 평점
    vint = f" for the {row.Vintage} vintage" if str(row.Vintage).isdigit() else " (non-vintage)" \
        if str(row.Vintage).upper().startswith("N") else ""
    comp = ""
    if not pd.isna(row.u_prior_mean):
        d = row.Rating - row.u_prior_mean
        comp = (f", above their earlier average of {row.u_prior_mean:.1f}" if d >= 0.25 else
                f", below their earlier average of {row.u_prior_mean:.1f}" if d <= -0.25 else
                f", in line with their earlier average of {row.u_prior_mean:.1f}")
    s.append(f"They rated it {row.Rating:g} out of 5{vint}{comp}.")

    # 3) 와인 정보
    kind = "single-variety" if w["style_kind"] == "Varietal" else "blended"
    grapes = w["grapes"][: rc["max_grapes"]]
    gpart = f" made from {join_en(grapes)}" if grapes else ""
    where = ", ".join(x for x in [w["RegionName"], w["Country"]] if not is_missing(x))
    s.append(f"The wine is {w['WineName']} by {w['WineryName']}, a {w['Type'].lower()} {kind} wine"
             f"{gpart}{' from ' + where if where else ''}.")

    # 4) 스타일 (UX의 바디·산도·도수 필터와 같은 값)
    style = [x for x in [
        None if is_missing(w["Body"]) else w["Body"].lower(),
        None if is_missing(w["Acidity"]) else f"{w['Acidity'].lower()} acidity",
        None if is_missing(w["ABV"]) else f"{w['ABV']:g}% alcohol",
    ] if x]
    if style:
        s.append(f"Style: {', '.join(style)}; in plain words, a {w['easy_label_en']} wine.")

    # 5) 음식 페어링
    foods = [f.lower() for f in w["foods"][: rc["max_foods"]]]
    if foods:
        s.append(f"It pairs with {join_en(foods)}.")

    # 6) 와인의 이전 평판 (이 평점 이전 정보만)
    if row.i_prior_n > 0:
        s.append(f"Before this rating, the wine had {int(row.i_prior_n)} rating{'' if row.i_prior_n == 1 else 's'} in the data "
                 f"with an average of {row.i_prior_mean:.1f}.")
    else:
        s.append("No one in the data had rated this wine before.")

    # 7) (선택) 생산자 맛 키워드
    # 7) WineEnthusiast 전문가 리뷰에서 뽑은 맛 특성 (원문이 아니라 요약)
    #    평점의 빈티지와 같은 해 리뷰가 있으면 그해 특성을, 없으면 와인 전체(여러 해) 특성을 쓴다
    level = w.get("we_match_level", "none")
    if cv is not None:
        n_rev = int(cv["we_n_reviews"])
        scope = f"{n_rev} WineEnthusiast review{'s' if n_rev > 1 else ''} of the {row.Vintage} vintage"
        s.extend(critic_sentences(cv, scope))
    elif level in ("wine", "producer_variety"):
        n_rev = int(w["we_n_reviews"])
        scope = (f"{n_rev} WineEnthusiast review{'s' if n_rev > 1 else ''} of this wine across vintages"
                 if level == "wine"
                 else f"{n_rev} WineEnthusiast reviews of this producer's {join_en([g for g in w['grapes'][:2]])}")
        s.extend(critic_sentences(w, scope))
    elif level in TYPICAL_LEVELS:
        n_rev = int(w["we_n_reviews"])
        s.extend(critic_sentences(w, f"{n_rev} WineEnthusiast reviews of {w['we_basis']}", typical=True))
    return " ".join(s)


def users_summary(r: pd.DataFrame, inter: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    g = r.groupby("UserID")
    u = pd.DataFrame({
        "n_ratings": g.size(),
        "n_positive": g["positive"].sum().astype(int),
        "avg_rating": g["Rating"].mean().round(2),
        "n_types": g["Type"].nunique(),
        "n_countries": g["Country"].nunique(),
    })
    pos = r[r["positive"]]
    u["favorite_type"] = pos.groupby("UserID")["Type"].agg(lambda x: x.mode().iat[0])
    u["favorite_country"] = pos.groupby("UserID")["Country"].agg(lambda x: x.mode().iat[0])
    # 전체 평점 기준 경험 수준 (UX 필터용). 평점 당시 수준은 interaction_meta.csv에 있다.
    u["experience_level"] = [experience_level(n, t, c, cfg) for n, t, c in
                             zip(u["n_ratings"], u["n_types"], u["n_countries"])]
    u["in_interactions"] = u.index.isin(inter["UserID"])
    u.index = "USR_" + u.index.astype(str)
    return u.rename_axis("user_id").reset_index()


def main() -> None:
    cfg = load_config()
    P = get_paths(cfg)
    wines = pd.read_pickle(P["interim"] / "wines.pkl")
    ratings = pd.read_pickle(P["interim"] / "ratings.pkl")

    r = ratings.merge(wines[["WineID", "Type", "Country"]], on="WineID", how="inner")
    r = add_prior_stats(r, cfg)
    r["positive"] = r["Rating"] >= cfg["interaction"]["positive_threshold"]
    r["user_id"] = "USR_" + r["UserID"].astype(str)
    r["item_id"] = "WINE_" + r["WineID"].astype(str)
    r["timestamp"] = r["Date"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    # 상호작용 = 긍정 평점, 긍정 평점이 충분한 사용자만
    inter = r[r["positive"]].copy()
    cnt = inter.groupby("UserID").size()
    keep = cnt[cnt >= cfg["interaction"]["min_user_interactions"]].index
    inter = inter[inter["UserID"].isin(keep)].reset_index(drop=True)
    if inter.empty:
        sys.exit("조건을 만족하는 상호작용이 없습니다. min_user_interactions나 dataset_version을 확인하세요.")
    inter["is_first"] = ~inter.duplicated("UserID")

    wd = wines.set_index("WineID").to_dict("index")
    cvp = P["interim"] / "critic_vintage.pkl"
    use_v = cfg["winemag"].get("use_vintage_reviews", True)
    cvd = pd.read_pickle(cvp) if (cvp.exists() and use_v) else pd.DataFrame(columns=["WineID", "vintage"])
    cvd = {(int(r["WineID"]), str(r["vintage"])): r for r in cvd.to_dict("records")}
    inter["critic_vintage"] = [(int(a), str(b)) in cvd for a, b in zip(inter["WineID"], inter["Vintage"])]
    log.info("리뷰 생성 중: %d건 (그해 전문가 특성 사용 %d건)", len(inter), int(inter["critic_vintage"].sum()))
    inter["review"] = [build_review(row, wd[row.WineID], row.is_first, cfg, cvd.get((int(row.WineID), str(row.Vintage))))
                       for row in inter.itertuples(index=False)]

    # raw/interactions.jsonl
    with open(P["raw"] / "interactions.jsonl", "w", encoding="utf-8") as f:
        for rec in inter[["user_id", "item_id", "review", "timestamp"]].to_dict("records"):
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # meta
    inter.assign(
        wine_type=inter["Type"], country=inter["Country"], rating=inter["Rating"],
        vintage=inter["Vintage"], experience_level=inter["experience"],
        prior_user_ratings=inter["u_prior_n"], prior_item_ratings=inter["i_prior_n"],
        prior_item_mean=inter["i_prior_mean"].round(3), review_len=inter["review"].str.len(),
    )[["user_id", "item_id", "timestamp", "rating", "vintage", "wine_type", "country",
       "experience_level", "prior_user_ratings", "prior_item_ratings", "prior_item_mean",
       "critic_vintage", "review_len"]
      ].to_csv(P["meta"] / "interaction_meta.csv", index=False)

    r.assign(rating=r["Rating"], vintage=r["Vintage"], experience_level=r["experience"],
             in_interactions=r["UserID"].isin(keep))[
        ["user_id", "item_id", "timestamp", "rating", "vintage", "positive",
         "experience_level", "in_interactions"]
    ].to_csv(P["meta"] / "rating_mix.csv", index=False)

    users = users_summary(r, inter, cfg)
    users.to_csv(P["meta"] / "users_meta.csv", index=False)

    log.info("상호작용 %d건, 사용자 %d명, 아이템 %d개",
             len(inter), inter["user_id"].nunique(), inter["item_id"].nunique())


if __name__ == "__main__":
    main()
