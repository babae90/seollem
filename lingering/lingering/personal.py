"""내 와인 기록 → 취향 프로필 → 추천 반영.

점수: 4.0 이상은 좋아함, 2.5 이하는 싫어함으로 보고 (점수 − 3)을 가중치로 쓴다.
맛: 기록에서 직접 고른 체감 맛(1~5)이 있으면 그것을, 없으면 노트 속 표현(달콤, 떫은, 상큼…)을,
    그것도 없으면 그 와인의 데이터 값을 쓴다.
향: 기록에서 고른 향 + 노트 속 향 표현 + 좋아한 와인의 향을 세어 많이 나온 3가지.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

DIMS = ["body", "acidity", "tannin", "sweetness"]

# 노트 속 한국어 표현 → 맛 점수 (1~5)
NOTE_TASTE = [
    ("sweetness", 4.0, r"달콤|달달|단맛|달다|달았|스위트"), ("sweetness", 1.5, r"드라이|달지 ?않"),
    ("tannin", 4.0, r"떫|텁텁|타닌이 ?강|탄닌이 ?강"), ("tannin", 2.0, r"부드러|목넘김|타닌이 ?약|탄닌이 ?약"),
    ("acidity", 4.0, r"상큼|산미|새콤|산뜻|시큼"), ("acidity", 2.0, r"산미가 ?약|밋밋"),
    ("body", 2.0, r"가볍|가벼|라이트"), ("body", 4.5, r"묵직|진하|무겁|무거|풀바디|바디감"),
]
# 노트 속 한국어 표현 → 향 코드
NOTE_AROMA = {
    "red_fruit": r"체리|딸기|라즈베리|크랜베리|붉은 ?과일|베리",
    "black_fruit": r"블랙베리|블루베리|자두|카시스|검은 ?과일",
    "citrus": r"레몬|라임|자몽|오렌지|시트러스|귤",
    "orchard_fruit": r"사과|배향|복숭아|살구",
    "tropical_fruit": r"파인애플|망고|열대|패션후르츠|멜론|바나나",
    "floral": r"꽃|장미|제비꽃|아카시아",
    "herbal": r"허브|민트|풀내음|풀 ?향",
    "spice": r"후추|스파이스|계피|정향|감초",
    "oak": r"오크|바닐라|토스트|스모키|훈연",
    "earth": r"흙|미네랄|가죽|담배|버섯",
    "sweet_notes": r"꿀|캐러멜|카라멜|초콜릿|커피|모카",
}


@dataclass
class HistoryProfile:
    targets: dict[str, float] = field(default_factory=dict)   # 좋아한 와인들의 맛 평균
    aromas: set[str] = field(default_factory=set)
    liked: dict[str, float] = field(default_factory=dict)     # item_id → 가중치(+)
    disliked: dict[str, float] = field(default_factory=dict)  # item_id → 가중치(+, 클수록 싫어함)
    tasted: set[str] = field(default_factory=set)             # 이미 기록한 와인 (추천에서 뺀다)
    names: dict[str, str] = field(default_factory=dict)
    n_entries: int = 0
    aroma_weights: dict[str, float] = field(default_factory=dict)   # 향 → 가중치 (그래프용)
    abv: float | None = None                                       # 좋아한 와인의 평균 도수(%)

    @property
    def usable(self) -> bool:
        return bool(self.liked or self.disliked)


def note_cues(note: str | None) -> tuple[dict[str, float], set[str]]:
    taste: dict[str, list[float]] = {}
    aromas: set[str] = set()
    if not isinstance(note, str) or not note.strip():
        return {}, aromas
    for dim, val, pat in NOTE_TASTE:
        if re.search(pat, note):
            taste.setdefault(dim, []).append(val)
    for code, pat in NOTE_AROMA.items():
        if re.search(pat, note):
            aromas.add(code)
    return {k: float(np.mean(v)) for k, v in taste.items()}, aromas


def build_profile(entries: pd.DataFrame, items: pd.DataFrame) -> HistoryProfile:
    prof = HistoryProfile(n_entries=len(entries))
    if entries.empty:
        return prof
    acc: dict[str, list[tuple[float, float]]] = {d: [] for d in DIMS}
    abv_acc: list[tuple[float, float]] = []
    aroma_count: dict[str, float] = {}
    for e in entries.itertuples():
        item_ok = isinstance(e.item_id, str) and e.item_id in items.index
        if item_ok:
            prof.tasted.add(e.item_id)
            prof.names[e.item_id] = e.wine_name
        wgt = float(e.rating) - 3.0
        cue_taste, cue_aroma = note_cues(e.note)
        if item_ok and wgt >= 1.0:          # 4.0 이상
            prof.liked[e.item_id] = max(prof.liked.get(e.item_id, 0), wgt)
        elif item_ok and wgt <= -0.5:       # 2.5 이하
            prof.disliked[e.item_id] = max(prof.disliked.get(e.item_id, 0), -wgt)
        if wgt < 1.0:
            continue
        # 좋아한 기록의 맛: 체감 맛 > 노트 표현 > 와인 데이터
        for d in DIMS:
            v = getattr(e, d)
            if v is None or (isinstance(v, float) and np.isnan(v)):
                v = cue_taste.get(d)
            if v is None and item_ok:
                v = items.at[e.item_id, f"f_{d}"]
            if v is not None and not pd.isna(v):
                acc[d].append((float(v), wgt))
        if item_ok and "abv" in items.columns and not pd.isna(items.at[e.item_id, "abv"]):
            abv_acc.append((float(items.at[e.item_id, "abv"]), wgt))
        chosen = set(str(e.aromas).split(";")) if isinstance(e.aromas, str) and e.aromas else set()
        from_item = items.at[e.item_id, "aroma_set"] if item_ok else set()
        for a in chosen | cue_aroma:
            aroma_count[a] = aroma_count.get(a, 0) + 2 * wgt     # 내가 직접 고르거나 쓴 향은 두 배
        for a in from_item:
            aroma_count[a] = aroma_count.get(a, 0) + wgt
    for d, vals in acc.items():
        if vals:
            prof.targets[d] = float(np.average([v for v, _ in vals], weights=[w for _, w in vals]))
    prof.aromas = {a for a, _ in sorted(aroma_count.items(), key=lambda x: -x[1])[:3]}
    prof.aroma_weights = dict(sorted(aroma_count.items(), key=lambda x: -x[1]))
    if abv_acc:
        prof.abv = float(np.average([v for v, _ in abv_acc], weights=[w for _, w in abv_acc]))
    return prof


def _pair_sim(cand: pd.DataFrame, base: pd.Series) -> pd.Series:
    """후보 와인들과 기준 와인 하나의 유사도 0~1 (recommender.similar_to와 같은 비율)."""
    taste = 1 - sum((cand[f"f_{k}"] - base[f"f_{k}"]).abs() for k in DIMS) / 16.0
    same_type = (cand["wine_type"] == base["wine_type"]).astype(float)
    g0 = set(base["grapes_list"])
    grape = cand["grapes_list"].map(lambda g: len(g0 & set(g)) / max(1, len(g0 | set(g))))
    same_country = (cand["country"] == base["country"]).astype(float)
    same_region = (cand["region"] == base["region"]).astype(float)
    a0 = base["aroma_set"]
    aroma = cand["aroma_set"].map(lambda s: len(a0 & s) / max(1, len(a0 | s)))
    return 0.50 * taste + 0.15 * same_type + 0.20 * grape + 0.05 * same_country + 0.05 * same_region + 0.05 * aroma


def affinity(cand: pd.DataFrame, items: pd.DataFrame, prof: HistoryProfile) -> tuple[pd.Series, pd.Series]:
    """후보마다 '내 기록과의 친밀도'(좋아한 와인과 닮을수록 +, 싫어한 와인과 닮을수록 −)와
    가장 닮은 좋아한 와인의 이름(추천 이유용)."""
    score = pd.Series(0.0, index=cand.index)
    best_sim = pd.Series(0.0, index=cand.index)
    best_name = pd.Series("", index=cand.index)
    total = sum(prof.liked.values()) or 1.0
    for iid, w in prof.liked.items():
        s = _pair_sim(cand, items.loc[iid])
        score += w * s / total
        better = s > best_sim
        best_sim[better] = s[better]
        best_name[better] = prof.names.get(iid, items.at[iid, "wine_name"])
    for iid, w in prof.disliked.items():
        score -= 0.5 * w * _pair_sim(cand, items.loc[iid]) / max(1.0, len(prof.disliked))
    return score, best_name.where(best_sim >= 0.6, "")
