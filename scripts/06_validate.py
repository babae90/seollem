"""6단계: 필수 검증 → meta/build_report.txt

하나라도 실패하면 종료 코드 1로 끝나고, 리포트에 '필수 검증 실패'가 적힌다.
모델팀에 보내기 전에 리포트에 '필수 검증 통과'가 있어야 한다.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common import RAW_FILES, get_logger, get_paths, load_config  # noqa: E402

log = get_logger("06_validate")


def main() -> None:
    cfg = load_config()
    P = get_paths(cfg)
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))

    # 1) 파일과 컬럼
    for fname, cols in RAW_FILES.items():
        p = P["raw"] / fname
        if not p.exists():
            check(f"{fname} 존재", False, "파일 없음")
            continue
        df = pd.read_json(p, lines=True, convert_dates=False) if fname.endswith(".jsonl") else pd.read_csv(p)
        check(f"{fname} 컬럼", list(df.columns) == cols, f"{list(df.columns)}")
    if not all(ok for _, ok, _ in checks):
        return finish(P, cfg, checks, {})

    inter = pd.read_json(P["raw"] / "interactions.jsonl", lines=True, convert_dates=False, dtype={"timestamp": str})
    items = pd.read_csv(P["raw"] / "items.csv")
    auxs = pd.read_csv(P["raw"] / "auxs.csv")
    kg = pd.read_csv(P["raw"] / "kg.csv")
    rels = pd.read_csv(P["raw"] / "relations.csv")
    im = pd.read_csv(P["meta"] / "interaction_meta.csv")
    users = pd.read_csv(P["meta"] / "users_meta.csv")

    # 2) ID 무결성
    check("상호작용 아이템이 모두 items.csv에 있음", inter["item_id"].isin(items["item_id"]).all())
    check("items.csv 아이템이 모두 상호작용에 나옴", items["item_id"].isin(inter["item_id"]).all())
    check("아이템·보조 엔티티 ID 중복 없음", items["item_id"].is_unique and auxs["aux_id"].is_unique)
    check("사용자-아이템 상호작용 중복 없음", not inter.duplicated(["user_id", "item_id"]).any())
    check("리뷰가 비어 있지 않음", inter["review"].str.len().gt(0).all())
    check("timestamp 형식 (UTC ISO)", inter["timestamp"].str.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$").all())

    # 3) KG 구조
    item_heads = kg[kg["head_type"] == "item"]
    check("KG의 아이템이 모두 items.csv에 있음", item_heads["head"].isin(items["item_id"]).all())
    check("모든 아이템이 KG에 연결됨", items["item_id"].isin(item_heads["head"]).all())
    aux_in_kg = set(kg.loc[kg["head_type"] != "item", "head"]) | set(kg["tail"])
    check("KG의 보조 엔티티가 모두 auxs.csv에 있음", aux_in_kg <= set(auxs["aux_id"]))
    check("모든 보조 엔티티가 아이템과 직접 연결됨", set(auxs["aux_id"]) <= set(item_heads["tail"]))
    check("KG 관계가 모두 relations.csv에 있음", set(kg["relation"]) <= set(rels["relation"]))
    rel_types = rels.set_index("relation")[["head_type", "tail_type"]]
    merged = kg.join(rel_types, on="relation", rsuffix="_rel")
    check("KG head/tail 타입이 relations.csv와 일치",
          ((merged["head_type"] == merged["head_type_rel"]) & (merged["tail_type"] == merged["tail_type_rel"])).all())
    check("관계 문장 템플릿에 {head}, {tail} 포함",
          rels["sentence"].str.contains("{head}", regex=False).all()
          and rels["sentence"].str.contains("{tail}", regex=False).all()
          and rels["reverse_sentence"].str.contains("{head}", regex=False).all())

    # 4) 리뷰 누출 방지 (분할은 모델팀이 하므로 여기서는 리뷰 내용만 확인)
    im["ts"] = pd.to_datetime(im["timestamp"])
    check("interaction_meta와 interactions.jsonl 행 일치",
          len(im) == len(inter) and (im["user_id"].values == inter["user_id"].values).all())
    check("리뷰의 와인 이전 평점 수가 평점 순서대로만 증가 (이후 평점 정보 없음)",
          (im.sort_values("ts", kind="stable").groupby("item_id")["prior_item_ratings"].diff().fillna(1) >= 0).all())
    check("리뷰의 사용자 이전 평점 수가 평점 순서대로만 증가",
          (im.sort_values("ts", kind="stable").groupby("user_id")["prior_user_ratings"].diff().fillna(1) > 0).all())
    check("리뷰에 경험 수준 라벨 없음 (UX 전용 변수)",
          not inter["review"].str.contains(r"\b(?:beginner|intermediate|expert)\b", regex=True).any())
    check("meta에 split·기간 컬럼 없음 (분할은 모델팀 담당)",
          not any(c in df.columns for df in (im, users)
                  for c in ["split", "period", "first_period", "last_period", "eval_periods"]))

    # 5) 빈티지 meta
    vm = pd.read_csv(P["meta"] / "vintage_meta.csv", dtype={"vintage": str})
    check("vintage_meta의 와인이 모두 items.csv에 있음", vm["item_id"].isin(items["item_id"]).all())
    check("vintage_meta에 와인×빈티지 중복 없음", not vm.duplicated(["item_id", "vintage"]).any())
    check("와인마다 최고 빈티지 표시가 1개 이하", vm.groupby("item_id")["is_best_vintage"].sum().le(1).all())

    # 규모
    imeta = pd.read_csv(P["meta"] / "items_meta.csv")
    heavy = pd.read_csv(P["interim"] / "kg_heavy_aux.csv")
    n_items_rel = vm[vm["reliable"]]["item_id"].nunique()
    stats = {
        "dataset_version": cfg["dataset_version"],
        "interaction_mode": cfg["interaction_mode"],
        "positive_threshold": cfg["interaction"]["positive_threshold"],
        "사용자": inter["user_id"].nunique(),
        "아이템": len(items),
        "상호작용": len(inter),
        "사용자당 상호작용 중앙값": float(inter.groupby("user_id").size().median()),
        "보조 엔티티": len(auxs),
        "보조 엔티티 타입별": auxs["aux_type"].value_counts().to_dict(),
        "KG 트리플": len(kg),
        "관계별 트리플": kg["relation"].value_counts().to_dict(),
        "아이템 50% 이상과 연결된 보조 엔티티": heavy.to_dict("records"),
        "리뷰 길이 중앙값(자)": int(inter["review"].str.len().median()),
        "경험 수준(전체 평점 기준)": users.loc[users["in_interactions"], "experience_level"].value_counts().to_dict(),
        "필터": {k: v for k, v in cfg["filter"].items() if v},
        "WineEnthusiast 매칭": imeta["we_match_level"].fillna("none").value_counts().to_dict(),
        "WineEnthusiast 특성 비율 (상호작용 기준)": {
            "이 와인 자체 (wine, producer_variety)": round(float(inter["item_id"].map(
                imeta.set_index("item_id")["we_match_level"]).isin(["wine", "producer_variety"]).mean()), 3),
            "산지×품종 대표 특성 포함 전체": round(float(inter["item_id"].map(
                imeta.set_index("item_id")["we_match_level"]).fillna("none").ne("none").mean()), 3),
        },
        "국내 가격 있는 와인": imeta["price_source"].value_counts().to_dict(),
        "빈티지가 있는 상호작용 비율": round(float(im["vintage"].astype(str).str.isdigit().mean()), 3),
        "와인×빈티지 조합": len(vm),
        "그해 전문가 특성이 있는 빈티지": int(vm["critic_n_reviews"].notna().sum()),
        "그해 전문가 특성을 쓴 상호작용 비율": round(float(im["critic_vintage"].mean()), 3),
        "와인당 빈티지 수 중앙값": float(vm[vm["n_ratings"] > 0].groupby("item_id").size().median()),
        "빈티지당 평점 수 중앙값": float(vm.loc[vm["n_ratings"] > 0, "n_ratings"].median()),
        f"평점 {cfg['vintage']['min_ratings']}건 이상 빈티지 (reliable)": f"{int(vm['reliable'].sum())} ({vm['reliable'].mean():.1%})",
        "reliable 빈티지가 있는 와인": f"{n_items_rel} / {len(items)}",
        "reliable 빈티지끼리 보정 평점 차이 중앙값 (와인 내 최고-최저)":
            round(float(vm[vm["reliable"]].groupby("item_id")["adj_avg_rating"].agg(lambda x: x.max() - x.min())
                  [vm[vm["reliable"]].groupby("item_id").size() >= 2].median()), 3) if n_items_rel else None,
    }
    finish(P, cfg, checks, stats)


def finish(P, cfg, checks, stats) -> None:
    passed = all(ok for _, ok, _ in checks)
    lines = [f"와인 SPiKE 빌드 리포트 ({datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC)", ""]
    lines.append("결과: 필수 검증 통과" if passed else "결과: 필수 검증 실패")
    lines.append(f"WineEnthusiast 맛 특성 포함: {'예' if cfg['winemag']['enabled'] else '아니오'}")
    lines += ["", "[검증 항목]"]
    lines += [f"  {'OK  ' if ok else 'FAIL'} {name}" + (f"  ({d})" if d and not ok else "") for name, ok, d in checks]
    if stats:
        lines += ["", "[규모]"]
        lines += [f"  {k}: {v}" for k, v in stats.items()]
    report = "\n".join(lines)
    (P["meta"] / "build_report.txt").write_text(report + "\n", encoding="utf-8")
    print(report)
    if not passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
