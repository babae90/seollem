"""신규 사용자(콜드 스타트) 실험 평가. 앱 쪽 기준 방법과 모델팀 SPiKE 결과를 같은 코드로 잰다.

입력 (10_build_coldstart.py 가 만든 data/spike/coldstart/ 폴더)
  cold_targets.csv : user_id, item_id            (맞혀야 할 정답)
  cold_seeds.csv   : user_id, k, order, item_id  (앱 기록처럼 미리 알려 주는 와인, 추천에서 뺀다)
  predictions_*.csv: user_id, k, rank, item_id, score   (사용자·k마다 상위 50개 이상)

지표 (K = 5, 10, 20)
  R@K   : 정답 중 상위 K 추천에 들어간 비율의 사용자 평균
  N@K   : 이진 NDCG (정답을 위쪽에 둘수록 높음)
  cov@5 : 상위 5개 추천에 한 번이라도 나온 와인 수 / 전체 와인 수 (다양성)
  pop@5 : 상위 5개 추천 중 인기 상위 10% 와인의 비율 (인기 편향)

실행:
    python scripts\\12_eval_coldstart.py data\\spike\\coldstart\\predictions_spike.csv [더 많은 파일 ...]
결과는 화면과 data\\spike\\coldstart\\metrics_<파일이름>.csv
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pandas as pd

KS = (5, 10, 20)


def evaluate(pred: pd.DataFrame, targets: pd.DataFrame, seeds: pd.DataFrame,
             n_items: int, popular: set[str], method: str) -> pd.DataFrame:
    tgt = targets.groupby("user_id")["item_id"].apply(set).to_dict()
    seed = seeds.groupby(["user_id", "k"])["item_id"].apply(set).to_dict()
    rows = []
    for k, pk in pred.groupby("k"):
        rec, ndcg, top5 = {K: [] for K in KS}, {K: [] for K in KS}, []
        for uid, g in pk.groupby("user_id"):
            if uid not in tgt:
                continue
            known = seed.get((uid, k), set())
            items = [i for i in g.sort_values("rank")["item_id"] if i not in known]   # 앱이 아는 와인은 추천에서 뺀다
            t = tgt[uid]
            for K in KS:
                top = items[:K]
                hits = [1 if i in t else 0 for i in top]
                rec[K].append(sum(hits) / len(t))
                dcg = sum(h / math.log2(r + 2) for r, h in enumerate(hits))
                idcg = sum(1 / math.log2(r + 2) for r in range(min(len(t), K)))
                ndcg[K].append(dcg / idcg if idcg else 0.0)
            top5.extend(items[:5])
        n_users = len(rec[5])
        if not n_users:
            continue
        row = {"method": method, "k_seeds": int(k), "n_users": n_users}
        for K in KS:
            row[f"R@{K}"] = round(sum(rec[K]) / n_users, 4)
        for K in KS:
            row[f"N@{K}"] = round(sum(ndcg[K]) / n_users, 4)
        row["cov@5"] = round(len(set(top5)) / n_items, 4)
        row["pop@5"] = round(sum(i in popular for i in top5) / len(top5), 4) if top5 else 0.0
        rows.append(row)
    return pd.DataFrame(rows)


def load_common(cs_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, int, set[str]]:
    targets = pd.read_csv(cs_dir / "cold_targets.csv")
    seeds = pd.read_csv(cs_dir / "cold_seeds.csv")
    items = pd.read_csv(cs_dir / "raw" / "items.csv")
    train = pd.read_json(cs_dir / "raw" / "interactions.jsonl", lines=True, convert_dates=False)
    cnt = train["item_id"].value_counts()
    popular = set(cnt.head(max(1, len(items) // 10)).index)
    return targets, seeds, len(items), popular


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    cs_dir = root / "data" / "spike" / "coldstart"
    if len(sys.argv) < 2:
        sys.exit("평가할 predictions CSV 경로를 주세요. 예: python scripts\\12_eval_coldstart.py data\\spike\\coldstart\\predictions_spike.csv")
    targets, seeds, n_items, popular = load_common(cs_dir)
    pd.set_option("display.width", 200)
    for f in sys.argv[1:]:
        p = Path(f)
        pred = pd.read_csv(p)
        need = {"user_id", "k", "rank", "item_id"}
        if not need <= set(pred.columns):
            sys.exit(f"{p.name}: 컬럼 {sorted(need)} 이 필요합니다 (score 는 선택).")
        m = evaluate(pred, targets, seeds, n_items, popular, p.stem.replace("predictions_", ""))
        out = cs_dir / f"metrics_{p.stem.replace('predictions_', '')}.csv"
        m.to_csv(out, index=False)
        print(f"\n[{p.name}]\n{m.to_string(index=False)}\n→ {out}")


if __name__ == "__main__":
    main()
