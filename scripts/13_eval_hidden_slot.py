"""'숨은 와인' 한 자리 규칙의 효과 재기 (재학습 없이, 추천 결과를 다시 정렬만).

앱(lingering/recommender.py 의 hidden_slot)과 같은 규칙:
  상위 5개에 인기 상위 10% 밖 와인('숨은 와인')이 하나도 없으면,
  5번째 자리를 원래 순위 max_rank 안에서 가장 높은 숨은 와인으로 바꾼다.

입력: 신규 사용자 실험의 predictions CSV (user_id, k, rank, item_id, score; 사용자·k마다 상위 50개)
      예) 모델팀 결과 zip 의 coldstart/predictions_spike_foldin.csv
출력: 규칙 없음 / max_rank 10·20·50 별 R@5·N@5·cov@5·pop@5 비교표 (k별)

실행 (wine_spike 폴더에서, 10_build_coldstart.py 를 돌린 뒤):
    python scripts\\13_eval_hidden_slot.py data\\spike\\coldstart\\predictions_spike_foldin.csv
결과: 화면과 data\\spike\\coldstart\\hidden_slot_<방법>.csv
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
N = 5
MAX_RANKS = (10, 20, 50)


def _eval():
    spec = importlib.util.spec_from_file_location("eval_cs", ROOT / "scripts" / "12_eval_coldstart.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def apply_hidden_slot(pred: pd.DataFrame, seeds: pd.DataFrame, popular: set, max_rank: int) -> pd.DataFrame:
    seed = seeds.groupby(["user_id", "k"])["item_id"].apply(set).to_dict()
    out = []
    for (uid, k), g in pred.groupby(["user_id", "k"], sort=False):
        known = seed.get((uid, k), set())
        items = [i for i in g.sort_values("rank")["item_id"] if i not in known]
        top = items[:N]
        if len(top) == N and not any(i not in popular for i in top):
            cand = [i for i in items[N:max_rank] if i not in popular]
            if cand:
                top = top[:N - 1] + [cand[0]]
        rest = [i for i in items if i not in top]
        out += [{"user_id": uid, "k": k, "rank": r + 1, "item_id": i} for r, i in enumerate(top + rest)]
    return pd.DataFrame(out)


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("predictions CSV 경로를 주세요. 예: python scripts\\13_eval_hidden_slot.py data\\spike\\coldstart\\predictions_spike_foldin.csv")
    cs = ROOT / "data" / "spike" / "coldstart"
    ev = _eval()
    targets, seeds, n_items, popular = ev.load_common(cs)
    for f in sys.argv[1:]:
        p = Path(f)
        pred = pd.read_csv(p)
        name = p.stem.replace("predictions_", "")
        rows = [ev.evaluate(pred, targets, seeds, n_items, popular, f"{name} (규칙 없음)")]
        for mr in MAX_RANKS:
            rows.append(ev.evaluate(apply_hidden_slot(pred, seeds, popular, mr), targets, seeds, n_items, popular,
                                    f"{name} + 숨은 와인 (순위 {mr} 안)"))
        res = pd.concat(rows)[["method", "k_seeds", "n_users", "R@5", "N@5", "R@10", "cov@5", "pop@5"]]
        res = res.sort_values(["k_seeds", "method"], kind="stable")
        out = cs / f"hidden_slot_{name}.csv"
        res.to_csv(out, index=False, encoding="utf-8-sig")
        pd.set_option("display.width", 200)
        print(f"\n[{p.name}]\n{res.to_string(index=False)}\n→ {out}")
    print("\n읽는 법: pop@5(인기 와인 비율)가 내려가고 cov@5(다양성)가 오르면서 R@5·N@5가 거의 그대로인 순위 범위를 고른다."
          "\n앱 기본값은 lingering/settings.py 의 HIDDEN_MAX_RANK (지금 20).")


if __name__ == "__main__":
    main()
