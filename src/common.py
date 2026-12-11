"""와인 SPiKE 빌드 공통 함수와 상수."""
from __future__ import annotations

import ast
import logging
import math
import re
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]

RAW_FILES = {
    "interactions.jsonl": ["user_id", "item_id", "review", "timestamp"],
    "items.csv": ["item_id", "name"],
    "auxs.csv": ["aux_id", "name", "aux_type"],
    "kg.csv": ["head_type", "head", "relation", "tail_type", "tail"],
    "relations.csv": ["relation", "head_type", "tail_type", "sentence", "reverse_sentence"],
}

# X-Wines 범주값 → 1~5 점수 (UX 슬라이더와 콘텐츠 기반 유사도에 사용)
BODY_SCORE = {
    "Very light-bodied": 1, "Light-bodied": 2, "Medium-bodied": 3,
    "Full-bodied": 4, "Very full-bodied": 5,
}
ACID_SCORE = {"Low": 2, "Medium": 3, "High": 4}
# 당도는 X-Wines에 없어 와인 타입으로 추정한 값 (추정치임을 items_meta에 표시)
SWEETNESS_EST = {"Red": 1, "White": 2, "Rosé": 2, "Sparkling": 2, "Dessert": 5, "Dessert/Port": 5}
TYPE_KO = {"Red": "레드", "White": "화이트", "Rosé": "로제", "Sparkling": "스파클링",
           "Dessert": "디저트", "Dessert/Port": "포트"}


def load_config(path: str | Path | None = None) -> dict:
    """설정 읽기. 환경 변수 WINE_SPIKE_CONFIG 가 있으면 그 파일을 쓴다 (비교 실험용 데이터셋을 따로 만들 때)."""
    import os
    env = os.getenv("WINE_SPIKE_CONFIG")
    p = Path(path) if path else (Path(env) if env else ROOT / "config.yaml")
    if not p.is_absolute():
        p = ROOT / p
    with open(p, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_paths(cfg: dict) -> dict[str, Path]:
    paths = {k: ROOT / v for k, v in cfg["paths"].items()}
    for p in paths.values():
        p.mkdir(parents=True, exist_ok=True)
    return paths


def load_env(path: str | Path | None = None) -> None:
    """프로젝트 폴더의 .env를 읽어 환경 변수로 넣는다 (python-dotenv 없이)."""
    import os
    p = Path(path) if path else ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def find_xwines_files(folder: Path) -> tuple[list[Path], list[Path]]:
    """폴더의 X-Wines CSV를 (와인 파일들, 평점 파일들)로 나눈다.

    Windows는 파일 이름 대소문자를 구분하지 않아 '*wines*'가 'XWines_..._ratings.csv'에도 걸린다.
    그래서 소문자로 바꾼 이름으로 직접 판단한다: 'ratings'가 들어가면 평점, 아니고 'wines'로 끝나면 와인.
    """
    csvs = [p for p in Path(folder).glob("*") if p.is_file() and p.suffix.lower() == ".csv"]
    ratings = sorted(p for p in csvs if "ratings" in p.stem.lower())
    wines = sorted(p for p in csvs if "ratings" not in p.stem.lower() and p.stem.lower().endswith("wines"))
    return wines, ratings


def get_logger(name: str) -> logging.Logger:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s",
                        datefmt="%H:%M:%S")
    return logging.getLogger(name)


def is_missing(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x)) or (isinstance(x, str) and not x.strip())


def parse_list(x) -> list:
    """X-Wines의 "['Merlot', 'Syrah']" 문자열을 리스트로."""
    if isinstance(x, list):
        return x
    if is_missing(x):
        return []
    try:
        v = ast.literal_eval(str(x))
        return [str(i).strip() for i in v] if isinstance(v, (list, tuple)) else [str(v).strip()]
    except (ValueError, SyntaxError):
        return [s.strip(" '\"") for s in str(x).strip("[]").split(",") if s.strip(" '\"")]


def slug(s) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
    return s or "unknown"


def abv_band(abv) -> str | None:
    if is_missing(abv):
        return None
    if abv < 11:
        return "low"
    if abv < 13.5:
        return "moderate"
    if abv < 16:
        return "high"
    return "fortified"


ABV_BAND_NAME = {
    "low": "low alcohol (under 11%)",
    "moderate": "moderate alcohol (11-13.5%)",
    "high": "high alcohol (13.5-16%)",
    "fortified": "fortified-level alcohol (16% or more)",
}


def easy_label(wine_type: str, body: int | None, acid: int | None) -> tuple[str, str]:
    """초보자용 쉬운 맛 표현 (영문, 한글). 화면에서는 한글, 리뷰에는 영문을 쓴다."""
    body_key = None if body is None else ("light" if body <= 2 else "rich" if body >= 4 else "medium")
    acid_key = None if acid is None else ("fresh" if acid >= 4 else "smooth" if acid <= 2 else "balanced")
    body_ko_conn = {"light": "가볍고", "medium": "적당한 무게감에", "rich": "묵직하고"}
    body_ko_adj = {"light": "가벼운", "medium": "중간 무게의", "rich": "묵직한"}
    acid_ko = {"fresh": "상큼한", "smooth": "부드러운", "balanced": "균형 잡힌"}

    en = [w for w in (body_key, acid_key) if w]
    if body_key and acid_key:
        ko = [body_ko_conn[body_key], acid_ko[acid_key]]
    elif body_key:
        ko = [body_ko_adj[body_key]]
    elif acid_key:
        ko = [acid_ko[acid_key]]
    else:
        ko = []
    type_en = wine_type.lower().replace("dessert/port", "port")
    type_ko = TYPE_KO.get(wine_type, wine_type)
    en_label = (" and ".join(en) + " " + type_en) if en else type_en
    ko_label = (" ".join(ko) + " " + type_ko) if ko else type_ko
    return en_label, ko_label


def experience_level(n_ratings: int, n_types: int, n_countries: int, cfg: dict) -> str:
    e = cfg["experience"]
    if n_ratings <= e["beginner_max_ratings"]:
        return "beginner"
    if (n_ratings >= e["expert_min_ratings"] and n_types >= e["expert_min_types"]
            and n_countries >= e["expert_min_countries"]):
        return "expert"
    return "intermediate"


def join_en(words: list[str]) -> str:
    words = [w for w in words if w]
    if len(words) <= 1:
        return "".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]
