"""데이터 불러오기. wine_spike 빌드 결과(meta 폴더)와 라벨 이미지를 읽는다."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from lingering.settings import LABELS_DIR, META_DIR

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}

AROMA_KO = {
    "red_fruit": "붉은 과일", "black_fruit": "검은 과일", "citrus": "시트러스",
    "orchard_fruit": "사과·배·복숭아", "tropical_fruit": "열대 과일", "floral": "꽃",
    "herbal": "허브", "spice": "스파이스", "oak": "오크·바닐라", "earth": "흙·미네랄",
    "sweet_notes": "꿀·캐러멜",
}
TYPE_KO = {"Red": "레드", "White": "화이트", "Rosé": "로제", "Sparkling": "스파클링",
           "Dessert": "디저트", "Dessert/Port": "포트"}
# 국가 이름 한국어 표기 (데이터·필터는 영문 그대로, 화면에만 한국어). 목록에 없으면 영문으로 표시
COUNTRY_KO = {
    "Argentina": "아르헨티나", "Armenia": "아르메니아", "Australia": "호주", "Austria": "오스트리아",
    "Belgium": "벨기에", "Bolivia": "볼리비아", "Bosnia and Herzegovina": "보스니아 헤르체고비나",
    "Brazil": "브라질", "Bulgaria": "불가리아", "Canada": "캐나다", "Chile": "칠레", "China": "중국",
    "Croatia": "크로아티아", "Cyprus": "키프로스", "Czech Republic": "체코", "Czechia": "체코",
    "Denmark": "덴마크", "Egypt": "이집트", "England": "영국", "France": "프랑스", "Georgia": "조지아",
    "Germany": "독일", "Greece": "그리스", "Hungary": "헝가리", "India": "인도", "Israel": "이스라엘",
    "Italy": "이탈리아", "Japan": "일본", "Kosovo": "코소보", "Lebanon": "레바논", "Luxembourg": "룩셈부르크",
    "Macedonia": "북마케도니아", "North Macedonia": "북마케도니아", "Mexico": "멕시코", "Moldova": "몰도바",
    "Montenegro": "몬테네그로", "Morocco": "모로코", "Netherlands": "네덜란드", "New Zealand": "뉴질랜드",
    "Peru": "페루", "Poland": "폴란드", "Portugal": "포르투갈", "Romania": "루마니아", "Russia": "러시아",
    "Serbia": "세르비아", "Slovakia": "슬로바키아", "Slovenia": "슬로베니아", "South Africa": "남아프리카공화국",
    "South Korea": "대한민국", "Korea": "대한민국", "Spain": "스페인", "Sweden": "스웨덴",
    "Switzerland": "스위스", "Tunisia": "튀니지", "Turkey": "튀르키예", "Ukraine": "우크라이나",
    "United Kingdom": "영국", "United States": "미국", "US": "미국", "Uruguay": "우루과이",
}

# 카드의 병 그림 색 (라벨 이미지가 없을 때)
BOTTLE_COLOR = {"Red": "#6E1A33", "White": "#C9B25E", "Rosé": "#E29AAA", "Sparkling": "#D8CC92",
                "Dessert": "#B07A2A", "Dessert/Port": "#3B0D1C"}


def _split(x) -> list[str]:
    if not isinstance(x, str) or not x.strip():
        return []
    return [s.strip() for s in x.split(";") if s.strip()]


def _need(path: Path) -> Path:
    if not path.exists():
        st.error(f"{path} 파일이 없습니다. wine_spike 폴더에서 `python build_dataset.py`를 먼저 실행하세요. "
                 f"다른 위치라면 환경 변수 LINGERING_DATA_DIR로 data 폴더를 지정하세요.")
        st.stop()
    return path


def _meta(name: str) -> Path:
    """meta 파일 경로. 배포용으로 압축한 .csv.gz 가 있으면 그것을 쓴다 (pandas 가 바로 읽음)."""
    p = META_DIR / name
    gz = p.with_name(p.name + ".gz")
    return gz if not p.exists() and gz.exists() else p


@st.cache_data(show_spinner="와인 정보를 불러오는 중…")
def load_items() -> pd.DataFrame:
    w = pd.read_csv(_need(_meta("items_meta.csv")))
    w["grapes_list"] = w["grapes"].map(_split)
    w["foods_list"] = w["foods"].map(_split)
    w["aroma_set"] = w["aroma_notes"].map(lambda x: set(_split(x)))
    # 추천에 쓰는 1~5 맛 점수: 구조화 값(X-Wines) 우선, 없으면 전문가 리뷰 추출값, 그래도 없으면 보통값
    w["f_body"] = w["body_score"].fillna(w["body_text"]).fillna(3.0)
    w["f_acidity"] = w["acidity_score"].fillna(w["acidity_text"]).fillna(3.0)
    w["f_tannin"] = w["tannin_text"].fillna(pd.Series(np.where(w["wine_type"] == "Red", 3.0, 1.5), index=w.index))
    w["f_sweetness"] = w["sweetness_text"].fillna(w["sweetness_est"]).fillna(2.0)
    w["type_ko"] = w["wine_type"].map(TYPE_KO).fillna(w["wine_type"])
    w["country_ko"] = w["country"].map(COUNTRY_KO).fillna(w["country"])
    w["avg_rating"] = w["avg_rating"].fillna(0.0)
    w["search_text"] = (w["wine_name"].fillna("") + " " + w["winery"].fillna("") + " " +
                        w["grapes"].fillna("") + " " + w["region"].fillna("") + " " +
                        w["country"].fillna("") + " " + w["country_ko"].fillna("")).str.lower()
    w["bottle"] = w["wine_type"].map(BOTTLE_COLOR).fillna("#6E1A33")
    # 해외 참고가(달러): 같은 와인으로 매칭된 WineEnthusiast 리뷰의 가격만 쓴다 (생산자·품종 수준 매칭은 다른 와인 가격이라 뺌)
    if {"we_price_usd", "we_match_level"} <= set(w.columns):
        w["ref_usd"] = w["we_price_usd"].where(w["we_match_level"] == "wine")
    else:
        w["ref_usd"] = np.nan
    return w.set_index("item_id", drop=False)


@st.cache_data(show_spinner=False)
def load_vintages() -> pd.DataFrame:
    p = _meta("vintage_meta.csv")
    if not p.exists():
        return pd.DataFrame(columns=["item_id", "vintage"])
    return pd.read_csv(p, dtype={"vintage": str})


@st.cache_data(show_spinner=False)
def load_ratings() -> pd.DataFrame:
    p = _meta("rating_mix.csv")
    if not p.exists():
        return pd.DataFrame(columns=["user_id", "item_id", "timestamp", "rating", "vintage", "experience_level"])
    return pd.read_csv(p, usecols=["user_id", "item_id", "timestamp", "rating", "vintage", "experience_level"],
                       dtype={"vintage": str})


@st.cache_data(show_spinner=False)
def label_index() -> dict[int, str]:
    """라벨 이미지 파일을 와인 ID로 찾는 표. 파일 이름의 숫자를 와인 ID로 본다.
    (예: '100001.jpeg', 'XWines_100001_label.png') 숫자가 여러 개면 가장 긴 것을 쓴다."""
    idx: dict[int, str] = {}
    if not LABELS_DIR.exists():
        return idx
    for p in LABELS_DIR.rglob("*"):
        if p.suffix.lower() in IMAGE_EXT:
            nums = re.findall(r"\d+", p.stem)
            if nums:
                idx.setdefault(int(max(nums, key=len)), str(p))
    return idx


def label_path(wine_id) -> str | None:
    try:
        return label_index().get(int(wine_id))
    except (TypeError, ValueError):
        return None


@st.cache_data(show_spinner=False)
def load_critic_reviews() -> pd.DataFrame:
    """WineEnthusiast 평론가 리뷰 원문 (같은 와인으로 매칭된 것만, scripts/16 또는 03 이 만든다). 없으면 빈 표."""
    p = _meta("critic_reviews.csv")
    cols = ["item_id", "we_title", "vintage", "points", "price_usd", "taster", "description"]
    if not p.exists():
        return pd.DataFrame(columns=cols)
    return pd.read_csv(p, dtype={"vintage": str})
