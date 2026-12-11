"""모델팀 export zip 을 앱에 설치한다.

    python tools/install_model.py 경로/export_wine_v1.zip

- 압축을 풀고 manifest 의 sha256 으로 모든 파일을 검사한다
- sample_scores.csv 를 벡터로 다시 계산해 같은지 확인한다 (파일을 제대로 읽는지 점검)
- 앱 카탈로그(items_meta.csv)와 와인 id 가 얼마나 겹치는지 알려 준다
- 앱에 필요한 파일(manifest.json, item_emb.f32, item_ids.txt)만 lingering/model/spike_v1/ 에 복사한다
  (사용자 벡터 user_emb.f32 등은 앱에 필요 없어서 넣지 않는다)
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lingering.settings import META_DIR, MODEL_DIR  # noqa: E402

KEEP = ["manifest.json", "item_emb.f32", "item_ids.txt"]


def main(zip_path: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)
        mf = next(tmp.rglob("manifest.json"))
        src = mf.parent
        m = json.loads(mf.read_text(encoding="utf-8"))
        print(f"모델 {m.get('modelVersion')} · 데이터 {m.get('dataset')} · 차원 {m['dim']} · 점수 {m['score']}")
        bad = [f for f, h in m["sha256"].items()
               if (src / f).exists() and hashlib.sha256((src / f).read_bytes()).hexdigest() != h.split(":", 1)[1]]
        if bad:
            sys.exit(f"sha256 불일치: {bad} — 파일이 깨졌어요. 모델팀에 다시 받아 주세요.")
        print("sha256 검사 통과")
        dim = int(m["dim"])
        I = np.fromfile(src / "item_emb.f32", "<f4").reshape(-1, dim).astype(np.float64)
        iids = (src / "item_ids.txt").read_text(encoding="utf-8").split()
        if (src / "user_emb.f32").exists() and (src / "sample_scores.csv").exists():
            U = np.fromfile(src / "user_emb.f32", "<f4").reshape(-1, dim).astype(np.float64)
            P = [list(map(int, l.split())) for l in (src / "purchases.txt").read_text().splitlines()]
            s = pd.read_csv(src / "sample_scores.csv")
            for r in s.itertuples():
                sc = U[r.user_row] @ I.T
                sc[P[r.user_row]] = -np.inf
                top = np.argsort(-sc)[: r.rank]
                if iids[top[-1]] != r.item_id or abs(sc[top[-1]] - r.score) > 1e-4:
                    sys.exit(f"sample_scores 재현 실패 ({r.user_id} {r.rank}위) — 읽는 방식이 manifest 와 달라요.")
            print(f"sample_scores {len(s)}줄 재현 확인")
        meta = META_DIR / "items_meta.csv"
        if meta.exists():
            app_ids = set(pd.read_csv(meta, usecols=["item_id"])["item_id"])
            both = app_ids & set(iids)
            print(f"앱 와인 {len(app_ids)}개 중 모델이 아는 와인 {len(both)}개 ({len(both) / max(1, len(app_ids)):.0%}). "
                  f"나머지는 맛 기반 점수로 추천돼요.")
        else:
            print(f"(앱 카탈로그 {meta} 가 없어 겹침 확인은 건너뜀)")
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        for f in KEEP:
            shutil.copy2(src / f, MODEL_DIR / f)
        print(f"설치 완료 → {MODEL_DIR}  (앱을 다시 시작하면 적용)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
