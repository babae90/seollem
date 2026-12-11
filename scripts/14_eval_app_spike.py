"""모델팀 export 로 '앱에서 쓸 추천 방식'을 비교한다 (내 PC에서 실행).

    python scripts/14_eval_app_spike.py 경로/export_wine_v1.zip [--users 2000]

export 의 실제 사용자 구매(purchases.txt)에서 와인 k개(1, 3, 5)만 '내 기록(좋아한 와인)'으로 주고,
나머지를 맞히는지 본다. 앱 화면처럼 후보는 앱 카탈로그에 있고 평점 수 5개 이상인 와인.

비교 방식
- popularity    : 평점 많은 순 (아무것도 모를 때)
- app_content   : 지금까지 앱의 '내 기록 반영' (좋아한 와인과의 맛·품종·산지 유사도, personal.affinity)
- spike_foldin  : 좋아한 와인 벡터 평균 · 후보 벡터 (내적)
- app_blend     : 앱에 넣은 식 = 모델 백분위 0.8 + 맛 친밀도 백분위 0.2

주의: 학습에 쓰인 구매로 평가하므로 SPiKE 쪽 점수가 실제보다 조금 높게 나올 수 있다(낙관적).
모델팀 v2 콜드스타트(학습에서 뺀 사용자) 결과와 함께 본다.
지표: P@10, R@10, pop@10(추천 와인의 평균 인기 백분위, 1에 가까울수록 인기 쏠림), cov@10(추천에 한 번이라도 나온 와인 비율)
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lingering"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("export_zip")
    ap.add_argument("--users", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    from lingering.data import load_items
    from lingering.personal import HistoryProfile, affinity
    items = load_items.__wrapped__() if hasattr(load_items, "__wrapped__") else load_items()

    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(a.export_zip).extractall(tmp)
        src = next(Path(tmp).rglob("manifest.json")).parent
        m = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
        dim = int(m["dim"])
        I = np.fromfile(src / "item_emb.f32", "<f4").reshape(-1, dim).astype(np.float64)
        iids = (src / "item_ids.txt").read_text().split()
        P = [np.array(list(map(int, l.split())), dtype=int) for l in (src / "purchases.txt").read_text().splitlines()]

    cand = [k for k, i in enumerate(iids) if i in items.index and items.at[i, "n_ratings"] >= 5]
    cand_ids = [iids[k] for k in cand]
    cset = set(cand)
    print(f"모델 와인 {len(iids)} · 앱 후보(카탈로그∩모델, 평점≥5) {len(cand)}")
    cw = items.loc[cand_ids]
    pop = cw["n_ratings"].astype(float).values
    pop_pct = pd.Series(pop).rank(pct=True).values
    Ic = I[cand]
    pos = {k: j for j, k in enumerate(cand)}

    rng = np.random.default_rng(a.seed)
    users = rng.permutation(len(P))
    rows = []
    for k in (1, 3, 5):
        res = {n: {"p": [], "r": [], "pop": [], "seen": set()} for n in
               ("popularity", "app_content", "spike_foldin", "app_blend")}
        used = 0
        for u in users:
            p = [x for x in P[u] if x in cset]
            if len(p) < k + 2:
                continue
            p = rng.permutation(p)
            seeds, hold = p[:k], set(p[k:])
            mask = np.zeros(len(cand), bool)
            mask[[pos[x] for x in seeds]] = True
            liked = {iids[x]: 1.0 for x in seeds}
            sp = Ic @ I[seeds].mean(0)
            prof = HistoryProfile(liked=liked, names={i: items.at[i, "wine_name"] for i in liked})
            aff, _ = affinity(cw, items, prof)
            aff = aff.values
            blend = 0.8 * pd.Series(sp).rank(pct=True).values + 0.2 * pd.Series(aff).rank(pct=True).values
            for name, sc in (("popularity", pop), ("app_content", aff), ("spike_foldin", sp), ("app_blend", blend)):
                sc = np.where(mask, -np.inf, sc)
                top = np.argsort(-sc)[:10]
                hit = len({cand[t] for t in top} & hold)
                res[name]["p"].append(hit / 10)
                res[name]["r"].append(hit / min(10, len(hold)))
                res[name]["pop"].append(pop_pct[top].mean())
                res[name]["seen"].update(top.tolist())
            used += 1
            if used >= a.users:
                break
        if used == 0:
            print(f"seeds={k}: 해당 사용자가 없어 건너뜀")
            continue
        for name, d in res.items():
            rows.append(dict(seeds=k, method=name, users=used, **{"P@10": np.mean(d["p"]), "R@10": np.mean(d["r"]),
                             "pop@10": np.mean(d["pop"]), "cov@10": len(d["seen"]) / len(cand)}))
    out = pd.DataFrame(rows)
    pd.set_option("display.width", 140)
    print(out.round(3).to_string(index=False))
    dst = ROOT / "data" / "spike" / "eval_app_spike.csv"
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(dst, index=False)
    print(f"저장: {dst}")


if __name__ == "__main__":
    main()
