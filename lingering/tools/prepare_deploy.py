"""배포용 데이터 묶기: 앱이 쓰는 파일만 lingering/deploy_data/ 에 복사한다.

서버에는 wine_spike/data 전체(원본 수백 MB)를 올릴 필요가 없다. 앱이 읽는 것은 아래뿐이다.
  - spike/meta/items_meta.csv, vintage_meta.csv, critic_reviews.csv, rating_mix.csv(필요한 열만, gzip 압축)
  - 라벨 이미지: 추천 목록에 있는 와인 것만, 가로 480px JPEG 로 줄여서

실행 (wine_spike 폴더에서, build_dataset.py 를 끝낸 뒤):
    python lingering\\tools\\prepare_deploy.py
그다음 lingering 폴더를 GitHub 에 올리면 deploy_data 도 함께 올라간다.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

import pandas as pd
from PIL import Image

APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))
OUT = APP_ROOT / "deploy_data"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
RATING_COLS = ["user_id", "item_id", "timestamp", "rating", "vintage", "experience_level"]


def size_mb(path: Path) -> float:
    if path.is_file():
        return path.stat().st_size / 1e6
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 1e6


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(APP_ROOT.parent / "data"), help="wine_spike/data 폴더")
    ap.add_argument("--labels", default=None, help="라벨 이미지 폴더 (기본 data/source/xwines/labels)")
    ap.add_argument("--width", type=int, default=480, help="라벨 이미지 최대 가로(px)")
    a = ap.parse_args()

    data = Path(a.data)
    meta = data / "spike" / "meta"
    labels = Path(a.labels) if a.labels else data / "source" / "xwines" / "labels"
    if not (meta / "items_meta.csv").exists():
        sys.exit(f"{meta / 'items_meta.csv'} 이 없습니다. wine_spike 폴더에서 python build_dataset.py 를 먼저 실행하세요.")

    if OUT.exists():
        shutil.rmtree(OUT)
    out_meta = OUT / "spike" / "meta"
    out_meta.mkdir(parents=True)

    items = pd.read_csv(meta / "items_meta.csv")
    shutil.copy2(meta / "items_meta.csv", out_meta / "items_meta.csv")
    if (meta / "vintage_meta.csv").exists():
        shutil.copy2(meta / "vintage_meta.csv", out_meta / "vintage_meta.csv")
    if (meta / "critic_reviews.csv").exists():   # 와인 상세 '리뷰' 탭의 평론가 리뷰 원문
        shutil.copy2(meta / "critic_reviews.csv", out_meta / "critic_reviews.csv")
    if (meta / "rating_mix.csv").exists():
        r = pd.read_csv(meta / "rating_mix.csv", usecols=lambda c: c in RATING_COLS, dtype={"vintage": str})
        r = r[r["item_id"].isin(items["item_id"])]
        r.to_csv(out_meta / "rating_mix.csv.gz", index=False, compression="gzip")
    print(f"meta 복사: {size_mb(out_meta):.1f} MB")

    n_img = 0
    if labels.exists():
        want = set(items["wine_id"].astype(int))
        out_lbl = OUT / "source" / "xwines" / "labels"
        out_lbl.mkdir(parents=True)
        done: set[int] = set()
        for p in sorted(labels.rglob("*")):
            if p.suffix.lower() not in IMAGE_EXT:
                continue
            nums = re.findall(r"\d+", p.stem)
            if not nums:
                continue
            wid = int(max(nums, key=len))
            if wid not in want or wid in done:
                continue
            try:
                im = Image.open(p)
                im = im.convert("RGB") if im.mode != "RGB" else im
                if im.width > a.width:
                    im = im.resize((a.width, round(im.height * a.width / im.width)), Image.LANCZOS)
                im.save(out_lbl / f"{wid}.jpg", "JPEG", quality=82, optimize=True)
                done.add(wid)
            except Exception as e:   # 깨진 이미지는 건너뛴다 (앱에서는 병 그림으로 대신 보임)
                print(f"  건너뜀 {p.name}: {e}")
        n_img = len(done)
        print(f"라벨 이미지: {n_img} / {len(want)}개, {size_mb(out_lbl):.1f} MB")
    else:
        print(f"라벨 폴더가 없어 이미지는 건너뜁니다: {labels}")

    total = size_mb(OUT)
    print(f"완료: {OUT}  (전체 {total:.1f} MB)")
    if total > 500:
        print("※ 500MB가 넘습니다. --width 를 줄이거나 라벨 이미지를 빼는 것을 고려하세요.")


if __name__ == "__main__":
    main()
