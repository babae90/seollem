"""8단계: 국내 판매가 일부 수집 (네이버 쇼핑 검색 API) → data/source/price/naver_prices.csv

빌드를 한 번 돌린 뒤 실행한다 (meta/items_meta.csv의 인기 순으로 조회 대상을 고름).
수집 후 python build_dataset.py 를 다시 돌리면 items_meta.csv의 price_krw에 들어간다.

준비
- 네이버 개발자센터(developers.naver.com)에서 애플리케이션을 등록하고 '검색' API를 선택한다.
  쇼핑 검색은 NAVER API HUB에는 없고 개발자센터 API(openapi.naver.com)에만 있다.
- 프로젝트 폴더의 .env 에 키를 넣는다 (.env.example 참고). .env는 모델팀에 보내지 않는다.

정확도
- 국내 상품명은 한글 표기가 많아 영문 이름으로는 못 찾는 와인이 많다.
  data/source/price/manual_queries.csv (item_id, query)에 한글 검색어를 넣으면 그걸로 검색한다.
- 검색 결과 전체는 naver_price_candidates.csv에 남기므로, 채택 결과를 사람이 확인할 수 있다.
- 직접 조사한 가격은 manual_prices.csv (item_id, price_krw, note)에 넣으면 API 값보다 우선한다.

실행: python scripts/08_fetch_prices_kr.py            (config의 price.max_items개)
      python scripts/08_fetch_prices_kr.py --limit 20 (시험 삼아 20개만)
"""
from __future__ import annotations

import argparse
import html
import os
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common import ROOT, get_logger, get_paths, load_config, load_env, slug  # noqa: E402

log = get_logger("08_price")
URL = "https://openapi.naver.com/v1/search/shop.json"
CAND_COLS = ["item_id", "query", "title", "lprice", "mall", "category", "match_score", "is_wine_category", "link"]


def clean(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", str(s)))


def match_score(title: str, winery: str, wine_name: str) -> float:
    """상품명에 와이너리·와인 이름의 영문 단어가 얼마나 들어 있는지 (0~1).
    와이너리 단어가 하나도 없으면 0 (다른 생산자의 같은 품종 와인을 막기 위함)."""
    t = set(slug(title).split("_"))
    wt = [x for x in slug(winery).split("_") if len(x) >= 3]
    nt = [x for x in slug(wine_name).split("_") if len(x) >= 3]
    if wt and not any(x in t for x in wt):
        return 0.0
    words = wt + nt
    return round(sum(x in t for x in words) / len(words), 3) if words else 0.0


def search(query: str, cfg: dict, headers: dict) -> list[dict]:
    pc = cfg["price"]
    r = requests.get(URL, headers=headers, params={"query": query, "display": pc["display"], "sort": "sim"},
                     timeout=20)
    if r.status_code == 429:
        log.warning("호출 한도 초과 (429). 잠시 후 다시 실행하세요.")
        sys.exit(1)
    if r.status_code in (401, 403):
        log.error("인증 실패 (%d). .env의 NAVER_CLIENT_ID / NAVER_CLIENT_SECRET과 "
                  "애플리케이션의 '검색' API 사용 설정을 확인하세요.", r.status_code)
        sys.exit(1)
    r.raise_for_status()
    return r.json().get("items", [])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    cfg = load_config()
    P = get_paths(cfg)
    pc = cfg["price"]
    load_env()
    cid, sec = os.getenv("NAVER_CLIENT_ID"), os.getenv("NAVER_CLIENT_SECRET")
    if not cid or not sec:
        sys.exit(".env에 NAVER_CLIENT_ID, NAVER_CLIENT_SECRET이 없습니다. .env.example을 참고하세요.")
    headers = {"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec}

    meta_path = P["meta"] / "items_meta.csv"
    if not meta_path.exists():
        sys.exit("meta/items_meta.csv가 없습니다. python build_dataset.py 를 먼저 실행하세요.")
    items = pd.read_csv(meta_path).sort_values("popularity_rank")
    items = items.head(args.limit or pc["max_items"])

    out_dir = ROOT / pc["dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    qpath = out_dir / pc["query_file"]
    custom_q = dict(pd.read_csv(qpath)[["item_id", "query"]].values) if qpath.exists() else {}

    # 이미 조회한 와인은 건너뛴다 (중간에 멈춰도 이어서 실행 가능)
    cpath = out_dir / pc["candidates_file"]
    done = set(pd.read_csv(cpath)["item_id"]) if cpath.exists() else set()
    todo = items[~items["item_id"].isin(done)]
    log.info("조회 대상 %d개 (이미 조회 %d개)", len(todo), len(done))

    cats = pc["category_keywords"]
    for i, row in enumerate(todo.itertuples(index=False), 1):
        query = custom_q.get(row.item_id) or f"{row.winery} {row.wine_name}"
        rows = []
        for it in search(query, cfg, headers):
            title = clean(it.get("title", ""))
            cat = " > ".join(str(it.get(f"category{k}", "")) for k in range(1, 5) if it.get(f"category{k}"))
            score = match_score(f"{title} {it.get('brand', '')} {it.get('maker', '')}", row.winery, row.wine_name)
            # 한글 검색어를 직접 지정한 와인은 사람이 고른 검색어이므로 영문 단어 일치를 요구하지 않는다
            if row.item_id in custom_q:
                score = max(score, pc["min_match_score"])
            rows.append({
                "item_id": row.item_id, "query": query, "title": title, "lprice": it.get("lprice"),
                "mall": it.get("mallName"), "category": cat, "match_score": score,
                "is_wine_category": any(c in cat for c in cats), "link": it.get("link"),
            })
        if not rows:
            rows = [{"item_id": row.item_id, "query": query, "match_score": 0.0, "is_wine_category": False}]
        pd.DataFrame(rows, columns=CAND_COLS).to_csv(cpath, mode="a", header=not cpath.exists(), index=False)
        if i % 50 == 0:
            log.info("%d / %d", i, len(todo))
        time.sleep(pc["sleep_sec"])

    # 채택: 와인 카테고리 + 일치 점수 기준 통과한 상품들의 최저가 중앙값
    c = pd.read_csv(cpath)
    c["lprice"] = pd.to_numeric(c["lprice"], errors="coerce")
    c["is_wine_category"] = c["is_wine_category"].astype(str).str.lower().eq("true")
    ok = c[c["is_wine_category"] & (c["match_score"] >= pc["min_match_score"]) & (c["lprice"] > 0)]
    res = ok.groupby("item_id").agg(price_krw=("lprice", "median"), n_offers=("lprice", "size"),
                                     min_price_krw=("lprice", "min"), example_title=("title", "first"))
    res["price_krw"] = res["price_krw"].round(-2).astype(int)
    res.reset_index().to_csv(out_dir / pc["naver_file"], index=False)
    log.info("가격 채택 %d / 조회 %d개 → %s", len(res), c["item_id"].nunique(), out_dir / pc["naver_file"])
    log.info("다음: python build_dataset.py 를 다시 실행하면 items_meta.csv에 반영됩니다.")


if __name__ == "__main__":
    main()
