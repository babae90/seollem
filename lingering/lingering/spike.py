"""SPiKE 모델(모델팀 export) 적용.

쓰는 파일 (tools/install_model.py 가 settings.MODEL_DIR 에 넣는다):
  manifest.json, item_emb.f32 (와인 수 x 64, float32 little-endian), item_ids.txt

1) 내 기록 반영 추천 (fold-in): 좋아한 와인(4점 이상)의 아이템 벡터를 (점수-3) 가중 평균해 '내 벡터'로 쓰고,
   후보 와인과 내적한다. 모델팀 v2 콜드스타트 실험에서 맛 기반(taste_app)보다 나았던 방식이다.
   사용자 벡터 학습 없이 바로 계산되므로, 앱에서 새로 가입한 사람에게도 기록 1개부터 쓸 수 있다.
2) 상세 화면 '비슷한 와인': 아이템 벡터의 코사인 유사도 (같이 좋아한 패턴 + 지식 그래프).

모델이 모르는 와인(학습에 없던 와인)은 기존 맛 기반 점수로 대신한다. 파일이 없으면 None → 앱은 예전처럼 동작한다.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

import numpy as np
import pandas as pd

from lingering.settings import MODEL_DIR, SPIKE_ON


@dataclass
class SpikeModel:
    version: str
    ids: list[str]
    row: dict[str, int]
    emb: np.ndarray          # (n, dim) 원래 벡터 (내적용)
    unit: np.ndarray         # (n, dim) 길이 1 (코사인용)

    def has(self, item_id) -> bool:
        return item_id in self.row

    def user_vector(self, liked: dict[str, float]) -> np.ndarray | None:
        rows = [(self.row[i], w) for i, w in liked.items() if i in self.row and w > 0]
        if not rows:
            return None
        idx, wts = zip(*rows)
        return np.average(self.emb[list(idx)], axis=0, weights=np.asarray(wts, float))

    def scores(self, u: np.ndarray, item_ids) -> pd.Series:
        """후보마다 내적 점수. 모델이 모르는 와인은 NaN."""
        idx = pd.Index(item_ids)
        out = pd.Series(np.nan, index=idx)
        known = [i for i in idx if i in self.row]
        if known:
            out.loc[known] = self.emb[[self.row[i] for i in known]] @ u
        return out

    def cosine_to(self, item_id: str, item_ids) -> pd.Series:
        idx = pd.Index(item_ids)
        out = pd.Series(np.nan, index=idx)
        if item_id not in self.row:
            return out
        known = [i for i in idx if i in self.row]
        if known:
            out.loc[known] = self.unit[[self.row[i] for i in known]] @ self.unit[self.row[item_id]]
        return out

    def nearest_liked(self, liked: dict[str, float], item_ids) -> tuple[pd.Series, pd.Series]:
        """후보마다 가장 닮은(코사인) 좋아한 와인 id 와 그 코사인 (추천 이유용)."""
        idx = pd.Index(item_ids)
        best_id = pd.Series("", index=idx)
        best = pd.Series(-1.0, index=idx)
        for lid in liked:
            c = self.cosine_to(lid, idx).fillna(-1.0)
            better = c > best
            best[better] = c[better]
            best_id[better] = lid
        return best_id, best


def _load(path) -> SpikeModel | None:
    try:
        m = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        it = m["items"]
        for f in (it["vectors"], it["ids"]):     # 파일이 깨졌으면 쓰지 않는다
            want = m["sha256"][f].split(":", 1)[1]
            if hashlib.sha256((path / f).read_bytes()).hexdigest() != want:
                return None
        dim = int(m["dim"])
        emb = np.fromfile(path / it["vectors"], dtype="<f4").reshape(-1, dim).astype(np.float64)
        ids = (path / it["ids"]).read_text(encoding="utf-8").split()
        if len(ids) != emb.shape[0] or m.get("score") != "dot":
            return None
        unit = emb / np.maximum(np.linalg.norm(emb, axis=1, keepdims=True), 1e-12)
        return SpikeModel(m.get("modelVersion", "?"), ids, {i: k for k, i in enumerate(ids)}, emb, unit)
    except Exception:
        return None


try:
    import streamlit as st
    _cached = st.cache_resource(show_spinner=False)(_load)
except Exception:   # streamlit 없이 쓸 때
    _cached = _load


def model() -> SpikeModel | None:
    if not SPIKE_ON or not (MODEL_DIR / "manifest.json").exists():
        return None
    return _cached(MODEL_DIR)


def pct(s: pd.Series) -> pd.Series:
    """후보 안에서의 백분위 0~1 (점수 크기가 다른 신호를 섞기 위해)."""
    return s.rank(pct=True, method="average")
