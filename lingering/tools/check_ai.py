"""AI 연결 점검: 키·패키지·모델을 차례로 확인하고, 라벨 사진을 주면 실제로 읽어 본다.

    python tools/check_ai.py                      (lingering 폴더에서, 앱과 같은 secrets.toml 을 읽는다)
    python tools/check_ai.py 경로/라벨사진.jpg      (사진까지 읽고, 설렘 와인 목록에서 후보를 찾는다)

라벨 인식이나 AI 소믈리에가 '읽지 못했어요'만 보일 때 원인을 찾는 용도다. 키 값은 화면에 찍지 않는다.
"""
from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

import logging  # noqa: E402

import streamlit  # noqa: E402,F401  (streamlit 밖에서 실행할 때 나오는 경고 숨기기)
for _n in ("streamlit", "streamlit.runtime.caching.cache_data_api", "streamlit.runtime.scriptrunner_utils.script_run_context",
           "streamlit.runtime.state.session_state_proxy"):
    logging.getLogger(_n).setLevel(logging.ERROR)


def main() -> None:
    # 1) 키
    key = os.getenv("ANTHROPIC_API_KEY")
    wid = os.getenv("ANTHROPIC_WORKSPACE_ID")
    where = "환경 변수 ANTHROPIC_API_KEY"
    sec = APP / ".streamlit" / "secrets.toml"
    llm = {}
    if sec.exists():
        try:
            llm = tomllib.loads(sec.read_text(encoding="utf-8")).get("llm", {})
        except Exception as e:
            sys.exit(f"secrets.toml 을 읽지 못했어요 (형식 오류): {e}")
    if not key and llm.get("anthropic_api_key"):
        key, where = llm["anthropic_api_key"], f"{sec} 의 [llm] anthropic_api_key"
    wid = wid or llm.get("workspace_id")
    cwd_sec = Path.cwd() / ".streamlit" / "secrets.toml"
    if cwd_sec.exists() and cwd_sec.resolve() != sec.resolve():
        try:
            other = tomllib.loads(cwd_sec.read_text(encoding="utf-8")).get("llm", {})
        except Exception:
            other = {}
        print(f"[!] 지금 폴더에도 {cwd_sec} 가 있어요. 여기서 streamlit run 을 하면 앱은 이 파일을 먼저 읽어요"
              + (" — 이 파일의 [llm] 에는 workspace_id 가 없어요." if other.get("anthropic_api_key") and not other.get("workspace_id") else "."))
    if not key:
        sys.exit("API 키가 없어요. .streamlit/secrets.toml 에 [llm] anthropic_api_key = \"sk-ant-...\" 를 넣어 주세요.")
    os.environ["ANTHROPIC_API_KEY"] = key
    if wid:
        os.environ["ANTHROPIC_WORKSPACE_ID"] = wid
    print(f"[1] 키: 찾음 ({where}, sk-ant-…{key[-4:]})"
          + (f" · 작업 공간 {wid}" if wid else " · 작업 공간 ID 없음 (작업 공간에 묶인 키면 필요 없음)"))

    # 2) 패키지
    try:
        import anthropic
        print(f"[2] anthropic 패키지: {getattr(anthropic, "__version__", "설치됨")}")
    except ImportError:
        sys.exit("[2] anthropic 패키지가 없어요 → pip install -r requirements.txt")

    # 3) 모델마다 짧은 호출
    from lingering.settings import LLM_MODELS
    client = anthropic.Anthropic(api_key=key, default_headers={"anthropic-workspace-id": wid} if wid else None)
    ok_model = None
    for m in LLM_MODELS:
        try:
            r = client.messages.create(model=m, max_tokens=10, messages=[{"role": "user", "content": "ping"}])
            print(f"[3] 모델 {m}: OK ({r.usage.input_tokens}+{r.usage.output_tokens} 토큰)")
            ok_model = ok_model or m
        except Exception as e:
            print(f"[3] 모델 {m}: 실패 → {type(e).__name__}: {str(e)[:200]}")
            if "workspace" in str(e).lower():
                print("    → 해결: Claude Console 에서 작업 공간을 골라 키를 새로 만들거나, secrets.toml [llm] 에 "
                      "workspace_id = \"wrkspc_...\" 를 넣으세요.")
                break
    if not ok_model:
        sys.exit("쓸 수 있는 모델이 없어요. 키·결제(크레딧) 상태, settings.LLM_MODELS 를 확인해 주세요.")

    # 4) 라벨 사진
    if len(sys.argv) > 1:
        import pandas as pd  # noqa: F401
        from lingering import agent
        from lingering.labels import match_label, suggest_similar
        data = Path(sys.argv[1]).read_bytes()
        fields = agent.read_label(data)
        if not fields:
            sys.exit(f"[4] 라벨 읽기 실패 → {agent.last_error()}")
        print("[4] 읽은 라벨:", {k: v for k, v in fields.items() if v})
        try:
            from lingering.data import load_items
            items = load_items()
        except Exception as e:
            sys.exit(f"[5] 와인 목록을 못 읽었어요: {e}")
        cands = match_label(fields, items)
        if len(cands):
            print("[5] 후보:", [f"{w.wine_name} · {w.winery} ({s:.2f})" for w, s in zip(cands.itertuples(), cands["score"])])
        else:
            sim, why = suggest_similar(fields, items)
            print(f"[5] 목록에 없는 와인이에요. {why}:", [f"{w.wine_name} · {w.winery}" for w in sim.itertuples()])
    print("점검 끝.")


if __name__ == "__main__":
    main()
