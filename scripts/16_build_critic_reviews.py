"""16단계: 평론가 리뷰 원문 파일만 만들기 → data/spike/meta/critic_reviews.csv

앱 와인 상세의 '리뷰' 탭에 보여 줄 WineEnthusiast 리뷰 원문(같은 와인으로 매칭된 것만)을 만든다.
3단계(03_preprocess)도 이제 이 파일을 함께 만들지만, 전체를 다시 빌드하지 않고 이 파일만 만들 때 쓴다.
필요: data/interim/wines.pkl (빌드 1회), data/source/winemag/winemag-data-130k-v2.csv

실행 (wine_spike 폴더):  python scripts/16_build_critic_reviews.py
그다음 앱에 반영:        python lingering/tools/prepare_deploy.py   (또는 앱이 data 폴더를 바로 읽으면 재시작만)

라이선스: 리뷰 원문은 Kaggle 'Wine Reviews'(Zack Thoutt, WineEnthusiast 수집, CC BY-NC-SA 4.0).
비상업적 이용, 출처 표시, 동일 조건 변경 허락 조건으로만 보여 준다.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import importlib.util  # noqa: E402

from src.common import ROOT, get_logger, get_paths, load_config  # noqa: E402
from src.taste import load_winemag, match_and_profile  # noqa: E402

log = get_logger("16_reviews")


def main() -> None:
    cfg = load_config()
    P = get_paths(cfg)
    wm = cfg["winemag"]
    path = ROOT / wm["dir"] / wm["file"]
    if not (P["interim"] / "wines.pkl").exists():
        sys.exit("data/interim/wines.pkl 이 없습니다. python build_dataset.py 를 먼저 실행하세요.")
    if not path.exists():
        sys.exit(f"{path} 이 없습니다. python scripts/02_fetch_winemag.py 를 먼저 실행하세요.")
    wines = pd.read_pickle(P["interim"] / "wines.pkl")
    wines = wines.drop(columns=[c for c in wines.columns if c.startswith("we_") or c == "critic_points"], errors="ignore")
    m = load_winemag(path)
    reviews: list = []
    match_and_profile(wines, m, cfg, reviews_out=reviews)
    spec = importlib.util.spec_from_file_location("pre03", ROOT / "scripts" / "03_preprocess.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.save_critic_reviews(reviews, cfg)


if __name__ == "__main__":
    main()
