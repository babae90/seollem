"""설렘과 기다림 (코드 이름 Lingering) — 개인 맞춤 와인 추천 (Streamlit)

실행: streamlit run app.py   (lingering 폴더에서)
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from datetime import date

from lingering import db
from lingering.data import AROMA_KO, COUNTRY_KO, load_items, load_ratings, load_vintages
from lingering.personal import DIMS as P_DIMS, build_profile
from lingering.recommender import (DIMS, EASY_TASTES, Preference, preference_from_easy, random_pick,
                                   recommend, search, similar_to)
from lingering.logo import LOGO_STYLES
from lingering.settings import BRAND, LEVELS, MIN_RATINGS_FOR_REC, OPERATOR_EMAIL, OPERATOR_PHONE
from lingering.ui import (STAR, abv_score, aroma_bars, bar, taste_radar, bottle_html, brand, chips, esc, footer, inject_css, level_words, wine_card,
                          wine_image)
from lingering import chatbot
from lingering.content import CONTACT_TEXT, GUIDE_ADVANCED, GUIDE_BASIC, HELP_INTRO, HOWTO, POLICY_MD

st.set_page_config(page_title=BRAND, layout="wide")
font_picker = st.query_params.get("fonts") == "1"
inject_css(all_fonts=font_picker)

items = load_items()
vintages = load_vintages()
ratings = load_ratings()
try:
    db.init()
except RuntimeError as e:   # Docker 공유 모드인데 DB 주소가 없음
    st.error(str(e))
    st.stop()
except Exception as e:   # 배포 DB 주소가 틀렸거나 DB 서버가 잠든 경우
    st.error("계정·기록 DB에 연결하지 못했어요. secrets 의 [database] url(또는 DATABASE_URL)과 "
             f"DB 서버 상태를 확인해 주세요.\n\n오류: {type(e).__name__}")
    st.stop()
st.session_state.setdefault("user", None)
st.session_state.setdefault("view", "home")
st.session_state.setdefault("level", LEVELS[0])
st.session_state.setdefault("page", "추천")
# '추천 | 검색'이나 상세 화면으로 옮겨 가면 보이지 않는 위젯의 값은 Streamlit이 지운다.
# 매번 같은 값을 다시 넣어 두면 지워지지 않아, 돌아왔을 때 검색어·고른 조건이 그대로 남는다
KEEP_KEYS = ["query", "s_types", "s_sort", "types", "easy", "aromas", "min_r", "country", "region",
             "different", "random", "use_history", "t_body", "t_acidity", "t_tannin", "t_sweetness"]
# (기본값은 위젯에 default= 로 주지 않고 여기서 넣는다. 둘 다 쓰면 Streamlit 이 경고를 띄운다)
KEEP_DEFAULTS = {"s_sort": "평점 많은 순", "easy": ["가볍고 상큼한"], "min_r": "상관없음",
                 "t_body": "상관없음", "t_acidity": "상관없음", "t_tannin": "상관없음", "t_sweetness": "상관없음"}
for _k in KEEP_KEYS:
    if _k in st.session_state:
        st.session_state[_k] = st.session_state[_k]
    elif _k in KEEP_DEFAULTS:
        st.session_state[_k] = KEEP_DEFAULTS[_k]


def google_enabled() -> bool:
    """.streamlit/secrets.toml 에 [auth] client_id 가 있으면 Google 로그인을 쓴다 (없으면 아이디 로그인만)."""
    try:
        auth = st.secrets.get("auth")
        return bool(auth and auth.get("client_id"))
    except Exception:
        return False


# Google로 로그인한 상태면(쿠키 30일 유지) lingering.db의 계정과 연결
if google_enabled() and getattr(st.user, "is_logged_in", False):
    if not st.session_state["user"] or st.session_state["user"].get("provider") != "google":
        sub = st.user.get("sub") or st.user.get("email")
        st.session_state["user"] = db.google_user(sub, st.user.get("email"), st.user.get("name"))

LEVEL_KO = {"beginner": LEVELS[0], "intermediate": "중급자", "expert": LEVELS[1]}
TYPE_ORDER = ["레드", "화이트", "로제", "스파클링", "디저트", "포트"]
AROMA_CODES = list(AROMA_KO)


# ---------- 화면 전환 ----------
def open_wine(item_id: str) -> None:
    st.session_state["item"] = item_id
    st.session_state["vintage_pick"] = None
    st.query_params["wine"] = item_id


def back_home() -> None:
    st.session_state["item"] = None
    st.session_state["view"] = "home"
    st.query_params.clear()


def set_page(page: str) -> None:
    """'이용 방식' 메뉴: 추천 / 검색. 이미 고른 쪽을 다시 눌러도 그 화면의 처음으로 돌아간다."""
    st.session_state["page"] = page
    back_home()


def set_level(lv: str) -> None:
    """'경험 수준' 메뉴: 입문자 / 애호가. 보던 화면은 그대로 둔다."""
    st.session_state["level"] = lv


PAGES = ("howto", "guide", "chat", "policy")


def open_view(name: str) -> None:
    """About 메뉴·도우미·처리방침 같은 별도 화면으로."""
    st.session_state["item"] = None
    st.session_state["view"] = name
    st.query_params.clear()


def open_journal() -> None:
    st.session_state["item"] = None
    st.session_state["view"] = "journal"
    st.query_params.clear()


def logout() -> None:
    was_google = (st.session_state.get("user") or {}).get("provider") == "google"
    st.session_state["user"] = None
    st.session_state["use_history"] = False
    back_home()
    if was_google:
        st.logout()      # 쿠키를 지우고 새 세션으로 시작 (Google 계정 자체 로그인은 브라우저에 남음)
    else:
        st.rerun()


def user_entries() -> pd.DataFrame:
    u = st.session_state.get("user")
    return db.list_entries(u["id"]) if u else db.list_entries(-1)


# ---------- 로그인 · 기록 창 ----------
@st.dialog("설렘과 기다림 로그인")
def login_dialog() -> None:
    if google_enabled():
        if st.button("Google로 로그인", type="primary", width="stretch"):
            st.login()
        st.caption("Google 계정이 없으면 아래에서 아이디로 가입해 쓸 수 있어요. 두 방식 모두 기록은 같은 곳에 저장돼요.")
        st.divider()
    else:
        st.caption("Google 로그인은 아직 설정되지 않았어요 (README의 'Google 로그인 설정' 참고). 아이디로 가입해 쓸 수 있어요.")
    t_login, t_join = st.tabs(["아이디로 로그인", "회원가입"])
    with t_login, st.form("login"):
        uid = st.text_input("아이디")
        pw = st.text_input("비밀번호", type="password")
        if st.form_submit_button("로그인", type="primary", width="stretch"):
            user = db.verify_user(uid, pw)
            if user:
                st.session_state["user"] = user
                st.rerun()
            st.error("아이디 또는 비밀번호가 맞지 않아요.")
    with t_join, st.form("join"):
        uid = st.text_input("아이디 (영문·숫자 3~30자)")
        name = st.text_input("이름 (화면에 보일 이름)")
        pw = st.text_input("비밀번호 (8자 이상)", type="password")
        pw2 = st.text_input("비밀번호 확인", type="password")
        if st.form_submit_button("가입하기", type="primary", width="stretch"):
            if pw != pw2:
                st.error("비밀번호가 서로 달라요.")
            else:
                ok, msg = db.create_user(uid, pw, name or uid)
                if ok:
                    st.session_state["user"] = db.verify_user(uid, pw)
                    st.rerun()
                st.error(msg)


RATING_STEPS = [x / 2 for x in range(1, 11)]


ED_KEYS = ("ed_note", "ed_aromas", "ed_food", "ed_open", "ed_coach_msg", "ed_label_pick", "ed_label_res",
           "ed_vintage", *[f"felt_{d}" for d in P_DIMS])


def entry_dialog(item_id: str | None = None, entry: dict | None = None, vintage: str = "") -> None:
    """기록 창을 새로 연다: 지난번 창에서 남은 입력값을 지우고 시작."""
    for k in ED_KEYS:
        st.session_state.pop(k, None)
    e = entry or {}
    st.session_state["ed_note"] = e.get("note") or ""
    st.session_state["ed_food"] = e.get("food") or ""
    st.session_state["ed_vintage"] = e.get("vintage") or vintage or ""
    st.session_state["ed_aromas"] = [a for a in str(e.get("aromas") or "").split(";") if a in AROMA_KO]
    for d in P_DIMS:
        cur = e.get(d)
        st.session_state[f"felt_{d}"] = int(cur) if cur is not None and not pd.isna(cur) else "모름"
    st.session_state["ed_open"] = bool(entry)
    _entry_dialog(item_id, entry)


def coach_fill() -> None:
    """노트 코치: 노트 글 → 맛·향·음식 칸 채우기 (버튼 콜백)."""
    from lingering.notecoach import coach
    text = st.session_state.get("ed_note", "")
    if len(text.strip()) < 4:
        st.session_state["ed_coach_msg"] = ("warn", "느낌을 한두 문장 먼저 적어 주세요. 예: 체리 향, 상큼하고 가벼움, 치킨이랑 먹음")
        return
    r = coach(text)
    filled = []
    for d, lbl in zip(P_DIMS, ["바디", "산도", "타닌", "당도"]):
        if r.get(d) is not None:
            st.session_state[f"felt_{d}"] = int(r[d])
            filled.append(lbl)
    if r.get("aromas"):
        st.session_state["ed_aromas"] = sorted(set(st.session_state.get("ed_aromas") or []) | set(r["aromas"]))
        filled.append("향")
    if r.get("food") and not st.session_state.get("ed_food"):
        st.session_state["ed_food"] = r["food"]
        filled.append("음식")
    if r.get("source") == "ai" and r.get("note"):
        st.session_state["ed_note"] = r["note"]
    st.session_state["ed_open"] = True
    how = "AI가 노트를 다듬고" if r.get("source") == "ai" else "노트에 쓴 말로"
    st.session_state["ed_coach_msg"] = (("ok", f"{how} {'·'.join(filled)}을(를) 채웠어요. 아래에서 확인하고 고쳐 주세요.")
                                        if filled else ("warn", "노트에서 맛·향 표현을 찾지 못했어요. 아래에서 직접 골라 주세요."))


def label_finder(key: str) -> tuple[pd.DataFrame, dict] | None:
    """라벨 사진(업로드 또는 카메라) → 앱 와인 후보. AI 연결이 없으면 안내만 한다."""
    from lingering import agent
    from lingering.labels import match_label
    if not agent.available():
        st.info("라벨 사진 인식은 AI 연결(운영자 설정)이 있을 때 쓸 수 있어요. 지금은 라벨에 적힌 이름이나 와이너리로 검색해 주세요.")
        return None
    src = st.segmented_control("사진", ["사진 올리기", "카메라로 찍기"], default="사진 올리기", key=f"{key}_src",
                               label_visibility="collapsed")
    if src == "카메라로 찍기":
        f = st.camera_input("라벨이 화면에 꽉 차게 찍어 주세요", key=f"{key}_cam")
    else:
        f = st.file_uploader("라벨 사진 (jpg, png)", type=["jpg", "jpeg", "png", "webp", "heic"], key=f"{key}_up")
    st.caption("사진은 라벨 글자를 읽는 데만 쓰고 저장하지 않아요 (AI 처리를 위해 Anthropic에 전송).")
    if f is None:
        return None
    data = f.getvalue()
    cache = st.session_state.setdefault("_label_cache", {})
    sig = (len(data), hash(data[:4096]))
    if sig not in cache:
        with st.spinner("라벨을 읽는 중..."):
            cache[sig] = agent.read_label(data)
    fields = cache[sig]
    if not fields:
        st.warning("라벨을 읽지 못했어요. 더 밝고 가깝게 찍거나, 이름으로 검색해 주세요.")
        return None
    if fields.get("is_wine_label") is False:
        st.warning("와인 라벨로 보이지 않아요. 라벨 앞면을 다시 찍어 주세요.")
        return None
    seen = " · ".join(x for x in [fields.get("producer"), fields.get("wine_name"), fields.get("vintage")] if x)
    st.markdown(f"**읽은 글자:** {esc(seen) or '-'}")
    cands = match_label(fields, items)
    if cands.empty:
        st.warning("우리 와인 목록에서 맞는 와인을 찾지 못했어요. 목록에 없는 와인이라면 직접 입력해 기록할 수 있어요.")
    return cands, fields


def label_panel(key: str) -> None:
    """검색·도우미 화면의 '라벨 사진으로 찾기': 후보 와인 → 자세히 / 기록하기."""
    res = label_finder(key)
    if res is None or res[0].empty:
        return
    cands, fields = res
    st.markdown("**이 와인인가요?**")
    for iid, w in cands.iterrows():
        with st.container(border=True):
            c1, c2, c3 = st.columns([4, 1, 1], vertical_alignment="center")
            c1.markdown(f"**{esc(w['wine_name'])}** · {esc(w['winery'])}<br>"
                        f"<span class='lg-sub'>{esc(w['type_ko'])} · {esc(w['region'])}, {esc(w['country_ko'])} · "
                        f"★ {w['avg_rating']:.1f}</span>", unsafe_allow_html=True)
            c2.button("자세히", key=f"{key}_d_{iid}", on_click=open_wine, args=(iid,), width="stretch")
            if c3.button("기록하기", key=f"{key}_r_{iid}", width="stretch"):
                if st.session_state.get("user"):
                    entry_dialog(item_id=iid, vintage=fields.get("vintage") or "")
                else:
                    st.warning("기록하려면 먼저 로그인해 주세요.")


@st.dialog("와인 기록", width="large")
def _entry_dialog(item_id: str | None = None, entry: dict | None = None) -> None:
    """새 기록(item_id로 와인 지정 가능) 또는 기존 기록(entry) 수정."""
    user = st.session_state["user"]
    e = entry or {}
    item_id = e.get("item_id") or item_id
    wine_name = e.get("wine_name")
    if not item_id and not entry and st.session_state.get("ed_label_pick") in items.index:
        item_id = st.session_state["ed_label_pick"]
    if item_id and item_id in items.index:
        w = items.loc[item_id]
        st.markdown(f"**{w['wine_name']}** · {w['winery']} · {w['region']}, {w['country_ko']}")
        wine_name = w["wine_name"]
        if not entry and st.session_state.get("ed_label_pick") == item_id:
            def _clear():
                st.session_state["ed_label_pick"] = None
            st.button("다른 와인 고르기", key="ed_label_clear", on_click=_clear)
    elif entry and not e.get("item_id"):
        wine_name = st.text_input("와인 이름", value=wine_name or "")
    else:
        with st.expander("📷 라벨 사진으로 찾기"):
            res = label_finder("ed_label")
            if res is not None and not res[0].empty:
                cands, fields = res
                for iid, w in cands.iterrows():
                    c1, c2 = st.columns([4, 1], vertical_alignment="center")
                    c1.markdown(f"**{esc(w['wine_name'])}** · {esc(w['winery'])} · {esc(w['country_ko'])}")
                    if c2.button("이 와인", key=f"ed_lp_{iid}", width="stretch"):
                        st.session_state["ed_label_pick"] = iid
                        if fields.get("vintage") and not st.session_state.get("ed_vintage"):
                            st.session_state["ed_vintage"] = fields["vintage"]
                        st.rerun(scope="fragment")
        q = st.text_input("와인 찾기", placeholder="이름, 와이너리, 품종 (예: Santenay, Moscato)")
        hits = search(items, q) if q else items.iloc[0:0]
        options = list(hits.index) + ["__custom__"]
        pick = st.selectbox("와인 선택", options,
                            format_func=lambda i: "목록에 없는 와인 (직접 입력)" if i == "__custom__" else
                            f"{items.at[i, 'wine_name']} · {items.at[i, 'winery']} · {items.at[i, 'country_ko']}")
        if pick == "__custom__":
            item_id, wine_name = None, st.text_input("와인 이름 (직접 입력)")
            st.caption("목록에 없는 와인은 기록만 되고, 추천 반영에는 쓰이지 않아요.")
        else:
            item_id, wine_name = pick, items.at[pick, "wine_name"]

    c1, c2, c3 = st.columns(3)
    rating = c1.select_slider("내 점수", RATING_STEPS, value=float(e.get("rating") or 4.0),
                              format_func=lambda v: f"★ {v:g}")
    vintage = c2.text_input("빈티지", key="ed_vintage", placeholder="예: 2018 (모르면 비워 두기)")
    tasted = c3.date_input("마신 날", value=date.fromisoformat(e["tasted_on"]) if e.get("tasted_on") else date.today())
    note = st.text_area("테이스팅 노트", key="ed_note", height=110,
                        placeholder="느낀 대로 편하게 적어 주세요. 예: 체리 향이 나고 상큼했어요. 생각보다 가벼워서 치킨이랑 잘 맞았어요.")
    from lingering import agent
    cb, cm = st.columns([1.3, 3], vertical_alignment="center")
    cb.button("✨ 노트로 맛·향 채우기", key="ed_coach", on_click=coach_fill, width="stretch",
              help="노트에 쓴 말을 읽고 아래 바디·산도·타닌·당도, 향, 음식을 채워요." +
                   (" AI가 노트 문장도 다듬어 줘요." if agent.available() else ""))
    msg = st.session_state.get("ed_coach_msg")
    if msg:
        (cm.success if msg[0] == "ok" else cm.warning)(msg[1])
    with st.expander("내가 느낀 맛과 향 (선택)", expanded=bool(st.session_state.get("ed_open"))):
        cols = st.columns(4)
        felt = {}
        for col, d, lbl in zip(cols, P_DIMS, ["바디", "산도", "타닌", "당도"]):
            v = col.select_slider(lbl, ["모름", 1, 2, 3, 4, 5], key=f"felt_{d}")
            felt[d] = None if v == "모름" else int(v)
        aromas = st.pills("느낀 향", AROMA_CODES, format_func=lambda c: AROMA_KO[c], selection_mode="multi",
                          key="ed_aromas")
        food = st.text_input("함께 먹은 음식", key="ed_food")
    st.caption("4.0점 이상은 '좋아한 와인', 2.5점 이하는 '싫어한 와인'으로 추천에 반영돼요 (내 기록 반영을 켰을 때).")
    if st.button("저장", type="primary", width="stretch", disabled=not wine_name):
        data = dict(item_id=item_id, wine_name=wine_name, vintage=vintage.strip() or None, rating=float(rating),
                    tasted_on=tasted.isoformat(), note=note.strip() or None, aromas=";".join(aromas or []) or None,
                    food=food.strip() or None, **felt)
        if entry:
            db.update_entry(user["id"], int(e["id"]), **data)
        else:
            db.add_entry(user["id"], **data)
        st.rerun()


if "item" not in st.session_state:
    q = st.query_params.get("wine")
    st.session_state["item"] = q if q in items.index else None
if st.query_params.get("view") in PAGES:   # 바닥글 링크 (?view=policy 등)
    st.session_state["view"] = st.query_params["view"]
    st.session_state["item"] = None


# ---------- 머리글 ----------
logo_font = None
if font_picker:   # 로고 글꼴 고르기: 주소에 ?fonts=1
    with st.sidebar:
        st.markdown("**로고 글꼴 후보**")
        logo_font = st.radio("글꼴", list(LOGO_STYLES), key="logo_font", label_visibility="collapsed")
        st.caption("마음에 드는 후보 이름을 lingering/settings.py 의 LOGO_FONT 에 그대로 적으면 고정돼요.")

# 머리글: 로고 | 오른쪽 계정, 그 아래 구분선 바로 위에 메뉴 [About ▾] [경험 수준 ▾] [이용 방식 ▾].
# 스크롤해도 맨 위에 고정 (ui.py 의 .st-key-lg_header)
def menu(label: str, key: str, options: list[str], current: str | None, on_pick) -> None:
    """드롭다운 메뉴 하나. 고른 항목은 진하게 표시한다."""
    with st.container(key=key), st.popover(label, width="stretch"):
        for opt in options:
            st.button(opt, key=f"{key}_{opt}", on_click=on_pick, args=(opt,), width="stretch",
                      type="primary" if opt == current else "secondary")


level = st.session_state["level"]
with st.container(key="lg_header"):
    brand(logo_font)   # 로고: 가운데
    u = st.session_state["user"]
    # 구분선 바로 위 한 줄: 왼쪽 메뉴 3개(같은 크기) | 오른쪽 로그인
    # 로그인 후 오른쪽은 두 줄: 이름 · 로그아웃 / 그 아래 내 와인 기록 (아래 줄이 메뉴와 같은 높이)
    cols = st.columns([1.0, 1.0, 1.0, 6.2, 2.4], vertical_alignment="bottom")
    with cols[0]:
        with st.container(key="about_menu"), st.popover("About", width="stretch"):
            st.button(f"{BRAND} 사용법", key="m_howto", on_click=open_view, args=("howto",), width="stretch")
            st.button("와인에 대해", key="m_guide", on_click=open_view, args=("guide",), width="stretch")
    with cols[1]:
        menu("경험 수준", "level_menu", list(LEVELS), level, set_level)
    with cols[2]:
        menu("이용 방식", "page_menu", ["추천", "검색"], st.session_state["page"], set_page)
    with cols[4]:
        if u:
            # 윗줄(이름 · 로그아웃)은 로고 줄로 끌어올려 머리글 높이를 로그인 전과 같게 둔다 (ui.py 의 .st-key-acct)
            with st.container(key="acct"):
                n1, n2 = st.columns([1.4, 1], vertical_alignment="center")
                n1.markdown(f"<div class='lg-user'><b>{esc(u['display_name'])}</b>님"
                            + (" <span class='lg-sub'>· Google</span>" if u.get("provider") == "google" else "") + "</div>",
                            unsafe_allow_html=True)
                if n2.button("로그아웃", key="logout_btn", width="stretch"):
                    logout()
                st.button("내 와인 기록", key="journal_btn", on_click=open_journal, width="stretch")
        else:
            _, lb = st.columns([0.45, 1.95])
            if lb.button("로그인 / 가입", key="login_btn", width="stretch"):
                login_dialog()
beginner = (level or LEVELS[0]) == LEVELS[0]


def render_cards(df: pd.DataFrame, prefix: str, n_cols: int = 5) -> None:
    cols = st.columns(n_cols)
    show_reason = "reason" in df and df["reason"].notna().any()   # 이유가 하나도 없으면(검색 결과) 이유 칸을 뺀다
    for i, (_, w) in enumerate(df.iterrows()):
        with cols[i % n_cols]:
            wine_card(w, key=f"{prefix}-{w['item_id']}", reason=w.get("reason"), on_open=open_wine, show_reason=show_reason)


# ---------- 메인 ----------
def search_view() -> None:
    """검색 화면: 이름·와이너리·품종·산지·국가(한국어도 됨)로 찾는다. 검색어는 화면을 바꿔도 남아 있다."""
    st.markdown("## 어떤 와인을 찾으세요?")
    query = st.text_input("와인 검색", key="query",
                          placeholder="와인 이름, 와이너리, 품종, 산지, 국가로 검색 (예: Pinot Noir, Louis Latour, 이탈리아)",
                          label_visibility="collapsed")
    with st.expander("📷 라벨 사진으로 찾기"):
        label_panel("s_label")
    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    with c1:
        types = st.pills("와인 종류", [t for t in TYPE_ORDER if t in set(items["type_ko"])], selection_mode="multi",
                         key="s_types", label_visibility="collapsed")
    with c2:
        sort = st.segmented_control("정렬", ["평점 많은 순", "별점 높은 순"], key="s_sort",
                                    label_visibility="collapsed")
    if query and query.strip():
        hits = search(items, query, n=len(items))
        title = "검색 결과 {n}개"
    else:
        hits = items[items["n_ratings"] >= MIN_RATINGS_FOR_REC]
        title = "많이 찾는 와인"
    if types:
        hits = hits[hits["type_ko"].isin(types)]
    hits = hits.sort_values("avg_rating" if sort == "별점 높은 순" else "n_ratings", ascending=False)
    n_all = len(hits)
    st.markdown("#### " + title.format(n=n_all) + (" (상위 20개)" if n_all > 20 else ""))
    if hits.empty:
        st.info("찾는 와인이 없어요. 철자나 영문 이름을 확인하거나, 와인 종류 선택을 풀어 보세요.")
        return
    if not (query and query.strip()):
        st.caption("검색어를 넣으면 이름·와이너리·품종·산지·국가에서 찾아요. 지금은 평가가 많은 와인을 보여 줘요.")
    render_cards(hits.head(20).assign(reason=None), "search")


def main_view() -> None:
    if st.session_state.get("page") == "검색":
        search_view()
        return
    st.markdown("## 오늘은 어떤 여운을 남길 와인을 찾으세요?")

    left, right = st.columns([1, 3], gap="large")
    with left, st.container(border=True):
        st.markdown("**추천 방식**")
        random_on = st.session_state.get("random", False)
        different = st.toggle("색다른 와인 추천", key="different", disabled=random_on,
                              help="끄면 취향과 비슷한 와인, 켜면 취향과 거리가 있지만 평이 좋은 와인을 골라요.")
        random_on = st.toggle("랜덤 추천 (3개)", key="random",
                              help="맛·별점 조건 없이 무작위로 3개를 골라요. 와인 종류나 국가를 고르면 그 안에서만 뽑아요.")
        if random_on:
            st.caption("와인 종류·국가를 고르면 그 안에서, 아무것도 안 고르면 전체에서 뽑아요."
                       + (" 입문자는 마시기 편하고 살짝 달콤한 와인이 더 자주 나와요." if beginner else ""))
        else:
            st.caption("내 취향과 거리가 있지만 평이 좋은 와인을 골라요." if different
                       else "고른 맛·종류와 가까운 와인을 골라요."
                       + (" 입문자는 마시기 편하고 살짝 달콤한 와인을 앞에 둬요." if beginner else ""))

        history = None
        if st.session_state["user"]:
            prof = build_profile(user_entries(), items)
            use_hist = st.toggle("내 기록 반영", key="use_history", disabled=not prof.usable,
                                 help="내가 기록한 점수·노트로 취향을 계산해 추천에 반영하고, 이미 마신 와인은 빼요.")
            if prof.usable:
                st.caption(f"기록 {prof.n_entries}개 · 좋아한 와인 {len(prof.liked)}개 · 싫어한 와인 {len(prof.disliked)}개")
                history = prof if use_hist else None
            else:
                st.caption("4.0점 이상 또는 2.5점 이하로 남긴 기록이 생기면 켤 수 있어요.")
        else:
            st.caption("로그인하면 내가 마신 와인 기록을 추천에 반영할 수 있어요.")

        types = st.pills("와인 종류", [t for t in TYPE_ORDER if t in set(items["type_ko"])],
                         selection_mode="multi", key="types")
        st.caption("아무것도 고르지 않으면 모든 종류에서 골라요.")

        easy, targets, aromas = [], {}, []
        if random_on:
            pass   # 랜덤에서는 맛 조건을 쓰지 않음
        elif beginner:
            easy = st.pills("원하는 맛", list(EASY_TASTES), selection_mode="multi",
                            key="easy")
            st.caption(f"{LEVELS[1]}로 바꾸면 바디·산도·타닌·당도를 직접 조절할 수 있어요.")
        else:
            st.markdown("**맛 특색** (1 낮음 ~ 5 높음)")
            targets = {}
            ends = {"body": "바디 (가벼움 → 묵직함)", "acidity": "산도 (부드러움 → 상큼함)",
                    "tannin": "타닌 (부드러움 → 떫음)", "sweetness": "당도 (드라이 → 달콤함)"}
            for d in DIMS:
                v = st.select_slider(ends[d], ["상관없음", "1", "2", "3", "4", "5"], key=f"t_{d}")
                if v != "상관없음":
                    targets[d] = float(v)
            aromas = st.pills("향", AROMA_CODES, format_func=lambda c: AROMA_KO[c],
                              selection_mode="multi", key="aromas")

        min_r = None
        if not random_on:
            min_r = st.segmented_control("최소 별점", ["상관없음", "3.5+", "4.0+", "4.5+"], key="min_r")
        # 선택지는 영문 국가명(내부 값), 화면에는 한국어로 표시
        countries = ["전체 국가"] + items["country"].value_counts().index.tolist()
        country = st.selectbox("국가", countries, key="country",
                               format_func=lambda c: c if c == "전체 국가" else COUNTRY_KO.get(c, c))
        region = None
        if not beginner and country != "전체 국가":
            regions = ["전체 산지"] + items.loc[items["country"] == country, "region"].dropna().value_counts().index.tolist()
            r = st.selectbox("세부 산지", regions, key="region")
            region = None if r == "전체 산지" else r

    common = dict(types=types or [], min_rating=0.0 if min_r in (None, "상관없음") else float(min_r[:-1]),
                  country=None if country == "전체 국가" else country, region=region)
    if beginner:
        pref = preference_from_easy(easy or [], **common)
    else:
        pref = Preference(targets=targets, aromas=set(aromas or []), beginner=False, **common)

    with right:
        if random_on:
            if "rand_seed" not in st.session_state:
                st.session_state["rand_seed"] = int(np.random.default_rng().integers(1_000_000))
            t1, t2 = st.columns([3, 1], vertical_alignment="bottom")
            t1.markdown("### 랜덤 추천 3")
            if t2.button("다시 뽑기", width="stretch"):
                st.session_state["rand_seed"] += 1
            scope = [", ".join(types) if types else None,
                     COUNTRY_KO.get(common["country"], common["country"]) if common["country"] else None, common["region"]]
            scope = " · ".join(x for x in scope if x)
            st.caption((f"{scope} 안에서 무작위로 골랐어요" if scope else "전체 와인에서 무작위로 골랐어요")
                       + (" (입문자: 마시기 편한 와인 위주)" if beginner else ""))
            recs = random_pick(items, types=types or [], country=common["country"], region=common["region"],
                               beginner=beginner, n=3, seed=st.session_state["rand_seed"],
                               exclude=history.tasted if history else None)
            if recs.empty:
                st.warning("이 조건에는 와인이 없어요. 종류나 국가를 바꿔 보세요.")
            else:
                render_cards(recs, "rand")
            return

        mode = "different" if different else "similar"
        recs = recommend(items, pref, mode=mode, history=history)
        title = ("색다른 와인 5" if different else "취향에 맞는 와인 5") + (" · 내 기록 반영" if history else "")
        sub = "익숙한 맛에서 한 걸음 벗어난 추천" if different else "고른 조건과 가까운 순서"
        st.markdown(f"### {title}")
        st.caption(sub)
        if recs.empty:
            st.warning("조건에 맞는 와인이 없어요. 별점이나 산지 조건을 넓혀 보세요.")
        else:
            render_cards(recs, "rec")


# ---------- 상세 ----------
def critic_summary(w) -> str | None:
    level = w.get("we_match_level", "none")
    if not isinstance(level, str) or level == "none":
        return None
    parts = []
    for d, col in [("body", "body_text"), ("acidity", "acidity_text"), ("tannin", "tannin_text"), ("sweetness", "sweetness_text")]:
        if pd.notna(w.get(col)):
            parts.append(f"{ {'body': '바디', 'acidity': '산도', 'tannin': '타닌', 'sweetness': '당도'}[d]} {level_words(d, w[col])}")
    aromas = [AROMA_KO.get(a, a) for a in sorted(w["aroma_set"])]
    n = int(w["we_n_reviews"]) if pd.notna(w.get("we_n_reviews")) else 0
    scope = {"wine": f"이 와인의 평론가 리뷰 {n}건",
             "producer_variety": f"같은 생산자의 같은 품종 리뷰 {n}건"}.get(
        level, f"{esc(w.get('we_basis'))} 리뷰 {n}건의 일반적인 특성 (이 와인 자체 리뷰는 없음)")
    body = ", ".join(parts) + (f". 향: {', '.join(aromas)}" if aromas else "")
    return f"<b>평론가 요약 · {scope}</b><br>{body or '맛 표현이 충분하지 않아요.'}"


def detail_view(item_id: str) -> None:
    w = items.loc[item_id]
    c_back, c_rec = st.columns([3, 1])
    c_back.button("← 추천 목록으로", on_click=back_home)
    if st.session_state["user"]:
        mine = user_entries()
        mine = mine[mine["item_id"] == item_id]
        if c_rec.button("이 와인 기록하기", type="primary", width="stretch"):
            entry_dialog(item_id=item_id)
        if not mine.empty:
            last = mine.iloc[0]
            st.info(f"내 기록 {len(mine)}개 · 최근 {last['tasted_on']} ★ {last['rating']:g}"
                    + (f" · “{last['note'][:60]}”" if isinstance(last['note'], str) and last['note'] else ""))
    else:
        c_rec.caption("로그인하면 이 와인을 기록할 수 있어요.")
    left, right = st.columns(2, gap="large")

    vt = vintages[vintages["item_id"] == item_id].copy()
    vt["is_year"] = vt["vintage"].str.isdigit()
    vt = vt.sort_values(["is_year", "vintage"], ascending=[True, False])
    rt = ratings[ratings["item_id"] == item_id]

    with left, st.container(border=True):
        c1, c2 = st.columns([2, 3])
        with c1:
            wine_image(w, height=240)
        with c2:
            st.markdown(f'<span class="lg-badge">{esc(w["type_ko"])} · {"단일 품종" if w["style_kind"] == "Varietal" else "블렌드"}</span>',
                        unsafe_allow_html=True)
            st.markdown(f"## {w['wine_name']}")
            st.markdown(f'<div class="lg-sub" style="font-size:16px">{esc(w["winery"])}</div>'
                        f'<div style="color:#7B1E3A;font-weight:500;margin:6px 0 10px">{esc(w["easy_label_ko"])}</div>',
                        unsafe_allow_html=True)
            info = [("국가", w["country_ko"]), ("산지", w["region"]), ("품종", ", ".join(w["grapes_list"]) or "-"),
                    ("도수", f"{w['abv']:g}%" if pd.notna(w["abv"]) else "-")]
            if pd.notna(w.get("price_krw")):
                info.append(("가격", f"₩{int(w['price_krw']):,}"))
            st.markdown("".join(f'<div style="display:grid;grid-template-columns:56px 1fr;gap:12px;font-size:14px;margin:4px 0">'
                                f'<span class="lg-sub" style="font-size:14px">{k}</span><span>{esc(v)}</span></div>' for k, v in info),
                        unsafe_allow_html=True)

        st.markdown("#### 맛 특색")
        st.markdown("".join(bar(lbl, w[f"f_{d}"], level_words(d, w[f"f_{d}"]))
                            for d, lbl in [("body", "바디"), ("acidity", "산도"), ("tannin", "타닌"), ("sweetness", "당도")]),
                    unsafe_allow_html=True)
        if w["aroma_set"]:
            st.markdown("#### 향")
            st.markdown(chips(sorted(w["aroma_set"])), unsafe_allow_html=True)
        if w["foods_list"]:
            st.markdown("#### 어울리는 음식")
            st.markdown(" · ".join(w["foods_list"]))

        pick = None
        if not vt.empty:
            st.markdown("#### 빈티지")
            opts = vt["vintage"].tolist()
            best = set(vt.loc[vt["is_best_vintage"] == True, "vintage"])  # noqa: E712
            pick = st.pills("빈티지 선택", opts, selection_mode="single", key="vintage_pick",
                            format_func=lambda v: f"{v} · 최고" if v in best else v, label_visibility="collapsed")
            if pick:
                v = vt[vt["vintage"] == pick].iloc[0]
                note = f"{pick} · 평점 {int(v['n_ratings'])}건"
                if v["n_ratings"] > 0 and pd.notna(v["diff_vs_wine"]):
                    d = v["diff_vs_wine"]
                    note += (" · 이 와인 평균과 비슷해요" if abs(d) < 0.05 else
                             f" · 이 와인 평균보다 {abs(d):.2f}점 {'높아요' if d > 0 else '낮아요'}")
                if not v["reliable"]:
                    note += " · 평점이 적어 참고만 하세요"
                if pd.notna(v.get("critic_n_reviews")):
                    note += f"<br>평론가 1인 의견 기준 그해 특징: {esc(v.get('critic_aromas_ko')) or '향 정보 없음'}"
                st.markdown(f'<div class="lg-note">{note}</div>', unsafe_allow_html=True)
            else:
                st.caption("빈티지를 고르면 그해 평점을 볼 수 있어요.")

    with right:
        with st.container(border=True):
            st.markdown("#### 점수")
            rsel = rt[rt["vintage"] == pick] if pick else rt
            avg = rsel["rating"].mean() if len(rsel) else w["avg_rating"]
            c1, c2 = st.columns(2)
            c1.markdown(f'<div class="lg-big">{avg:.1f}</div><div class="lg-sub" style="margin-top:6px">'
                        f'<span class="lg-star">★</span> 사용자 평점 {len(rsel)}건{f" ({pick})" if pick else ""}</div>',
                        unsafe_allow_html=True)
            if pd.notna(w.get("critic_points")):
                c2.markdown(f'<div class="lg-critic">{w["critic_points"]:.0f}</div>'
                            f'<div class="lg-sub" style="margin-top:6px">평론가 점수 / 100</div>', unsafe_allow_html=True)
            if len(rsel):
                bins = (rsel["rating"] + 0.5).astype(int).clip(1, 5)
                share = bins.value_counts(normalize=True)
                st.markdown("".join(bar(f"{s}★", share.get(s, 0) * 5, f"{share.get(s, 0):.0%}", STAR) for s in [5, 4, 3, 2, 1]),
                            unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown("#### 리뷰")
            summary = critic_summary(w)
            if summary:
                st.markdown(f'<div class="lg-note">{summary}</div>', unsafe_allow_html=True)
            tab = st.segmented_control("리뷰 보기", ["전체", *LEVELS], default="전체", key=f"tab_{item_id}")
            rows = rt if tab in (None, "전체") else rt[rt["experience_level"] == {LEVELS[0]: "beginner", LEVELS[1]: "expert"}[tab]]
            rows = rows.sort_values("timestamp", ascending=False).head(6)
            if rows.empty:
                st.caption("이 조건의 평점 기록이 아직 없어요.")
            for r in rows.itertuples():
                vint = f"{r.vintage} 빈티지" if str(r.vintage).isdigit() else "빈티지 정보 없음"
                st.markdown(f'<div style="border-top:1px solid #EFE6EA;padding:10px 0;font-size:14px">'
                            f'<b>{esc(r.user_id)}</b> · <span class="lg-sub">{LEVEL_KO.get(r.experience_level, "")}</span> · '
                            f'<span class="lg-star">★ {r.rating:g}</span> · <span class="lg-sub">{vint} · {str(r.timestamp)[:10]}</span></div>',
                            unsafe_allow_html=True)
            st.caption("지금은 X-Wines 평점 기록입니다. 리뷰 글은 서비스를 열면서 모을 예정이에요.")

    st.markdown("### 이 와인과 비슷한 와인")
    st.caption("맛·품종·산지가 가까운 순서")
    render_cards(similar_to(items, item_id), "sim")


# ---------- 내 와인 기록 ----------
def journal_view() -> None:
    user = st.session_state["user"]
    st.button("← 추천으로", on_click=back_home)
    if not user:
        st.info("내 와인 기록은 로그인 후 쓸 수 있어요.")
        if st.button("로그인 / 가입", type="primary"):
            login_dialog()
        return
    top1, top2 = st.columns([3, 1], vertical_alignment="bottom")
    top1.markdown("## 내 와인 기록")
    if top2.button("＋ 새 기록", type="primary", width="stretch"):
        entry_dialog()
    ent = user_entries()
    if ent.empty:
        st.info("아직 기록이 없어요. 마신 와인의 점수와 노트를 남기면, 추천에 내 취향을 반영할 수 있어요.")
        account_section(user)
        return

    known = ent[ent["item_id"].isin(items.index)]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("기록", f"{len(ent)}개")
    m2.metric("평균 점수", f"★ {ent['rating'].mean():.1f}")
    if not known.empty:
        m3.metric("많이 마신 종류", items.loc[known["item_id"], "type_ko"].mode().iat[0])
        m4.metric("많이 마신 국가", items.loc[known["item_id"], "country_ko"].mode().iat[0])

    prof = build_profile(ent, items)
    if prof.targets or prof.aromas:
        mine = {d: prof.targets.get(d) for d in ["body", "acidity", "tannin", "sweetness"]}
        mine["abv"] = abv_score(prof.abv)
        pool = items[items["n_ratings"] >= MIN_RATINGS_FOR_REC]
        ref = {d: float(pool[f"f_{d}"].mean()) for d in ["body", "acidity", "tannin", "sweetness"]}
        ref["abv"] = abv_score(pool["abv"].mean()) if "abv" in pool else None
        with st.container(border=True, key="taste_card"):
            g1, g2 = st.columns([1.1, 1], vertical_alignment="center")
            with g1:
                st.markdown(f"<div style='text-align:center'>{taste_radar(mine, ref)}</div>"
                            "<div class='lg-taste-legend' style='text-align:center'>"
                            "<span style='color:#7B1E3A'>■</span> 내 취향 &nbsp; "
                            "<span style='color:#9a8f8a'>┅</span> 전체 와인 평균</div>", unsafe_allow_html=True)
            with g2:
                n_like = len(prof.liked) + sum(1 for x in ent.itertuples()
                                               if float(x.rating) >= 4 and not (isinstance(x.item_id, str)
                                                                                 and x.item_id in items.index))
                st.markdown(f"**내 취향** <span class='lg-sub'>· 4점 이상 준 와인 {n_like}개 기준</span>",
                            unsafe_allow_html=True)
                taste = " · ".join(f"{lbl} {level_words(d, prof.targets[d])}" for d, lbl in
                                   [("body", "바디"), ("acidity", "산도"), ("tannin", "타닌"), ("sweetness", "당도")]
                                   if d in prof.targets)
                if taste:
                    st.markdown(f"<div class='lg-sub' style='margin:2px 0 10px'>{taste}</div>", unsafe_allow_html=True)
                bars = aroma_bars(prof.aroma_weights)
                if bars:
                    st.markdown("**좋아하는 향**" + bars, unsafe_allow_html=True)

    order = st.segmented_control("정렬", ["최신순", "점수 높은 순"], default="최신순", key="j_sort")
    if order == "점수 높은 순":
        ent = ent.sort_values(["rating", "tasted_on"], ascending=False)
    for e in ent.to_dict("records"):
        with st.container(border=True):
            c_img, c_txt, c_btn = st.columns([1, 5, 1.2])
            known_item = isinstance(e["item_id"], str) and e["item_id"] in items.index
            with c_img:
                if known_item:
                    wine_image(items.loc[e["item_id"]], height=110)
                else:
                    st.markdown(bottle_html("#B9A6AE", 110), unsafe_allow_html=True)
            with c_txt:
                sub = ""
                if known_item:
                    w = items.loc[e["item_id"]]
                    sub = f'{esc(w["winery"])} · {esc(w["region"])} · {esc(w["country_ko"])}'
                vint = f" · {esc(e['vintage'])}" if e["vintage"] else ""
                felt = " · ".join(f"{lbl} {int(e[d])}" for d, lbl in
                                  [("body", "바디"), ("acidity", "산도"), ("tannin", "타닌"), ("sweetness", "당도")]
                                  if e[d] is not None and not pd.isna(e[d]))
                aro = [a for a in str(e["aromas"] or "").split(";") if a]
                st.markdown(
                    f'<div class="lg-name" style="height:auto">{esc(e["wine_name"])}{vint}</div>'
                    f'<div class="lg-sub">{sub}</div>'
                    f'<div style="margin:4px 0;font-size:14px"><span class="lg-star">★ {e["rating"]:g}</span>'
                    f' <span class="lg-sub">· {esc(e["tasted_on"])}</span></div>'
                    + (f'<div style="font-size:14px;margin:6px 0">{esc(e["note"])}</div>' if e["note"] else "")
                    + (f'<div class="lg-sub">내가 느낀 맛: {felt}</div>' if felt else "")
                    + (f'<div class="lg-sub">함께 먹은 음식: {esc(e["food"])}</div>' if e["food"] else "")
                    + (f'<div style="margin-top:6px">{chips(aro)}</div>' if aro else ""),
                    unsafe_allow_html=True)
            with c_btn:
                if known_item:
                    st.button("와인 보기", key=f"jv{e['id']}", on_click=open_wine, args=(e["item_id"],), width="stretch")
                if st.button("수정", key=f"je{e['id']}", width="stretch"):
                    entry_dialog(entry=e)
                with st.popover("삭제", width="stretch"):
                    st.caption("이 기록을 지울까요?")
                    if st.button("지우기", key=f"jd{e['id']}", type="primary"):
                        db.delete_entry(user["id"], int(e["id"]))
                        st.rerun()

    account_section(user)


def account_section(user: dict) -> None:
    st.divider()
    with st.expander("계정 관리"):
        st.caption("계정을 지우면 계정 정보와 모든 와인 기록이 바로 삭제되고 되돌릴 수 없어요.")
        with st.popover("계정 삭제"):
            st.markdown("정말 계정과 모든 기록을 지울까요?")
            if st.button("계정 영구 삭제", key="del_account", type="primary"):
                db.delete_user(user["id"])
                logout()


# ---------- About · 도우미 · 처리방침 ----------
HOWTO_DIR = __import__("pathlib").Path(__file__).resolve().parent / "lingering" / "brand" / "howto"


def back_button(key: str) -> None:
    st.button("← 처음으로", key=key, on_click=back_home)


def howto_view() -> None:
    back_button("hb_top")
    st.markdown(f"## {BRAND} 사용법")
    st.caption("처음 오셨다면 아래 순서대로 따라 해 보세요.")
    for i, (title, img, text) in enumerate(HOWTO, 1):
        st.markdown(f"### {i}. {title}")
        c1, c2 = st.columns([1.35, 1], gap="large", vertical_alignment="center")
        with c1:
            p = HOWTO_DIR / img
            if p.exists():
                from PIL import Image as _Im
                iw, ih = _Im.open(p).size
                st.image(str(p), width=300 if ih > iw else "stretch")   # 세로로 긴 그림은 작게
            else:
                st.info("그림 준비 중")
        with c2:
            st.markdown(text)
        if i < len(HOWTO):
            st.divider()


def guide_view() -> None:
    back_button("gb_top")
    st.markdown("## 와인에 대해")
    st.caption(f"{LEVELS[0]}에게 필요한 기초부터 {LEVELS[1]}를 위한 한 걸음 더까지, 자주 쓰는 와인 용어와 지식을 모았어요.")
    t1, t2 = st.tabs([f"{LEVELS[0]}를 위한 기초", f"{LEVELS[1]}를 위한 한 걸음 더"])
    for tab, sections in ((t1, GUIDE_BASIC), (t2, GUIDE_ADVANCED)):
        with tab:
            for title, rows in sections:
                st.markdown(f"#### {title}")
                cols = st.columns(2, gap="medium")
                for j, (name, desc) in enumerate(rows):
                    with cols[j % 2], st.container(border=True):
                        st.markdown(f"**{name}**")
                        st.markdown(f"<div class='lg-sub' style='font-size:14.5px;line-height:1.65'>{esc(desc)}</div>",
                                    unsafe_allow_html=True)
    st.caption("궁금한 용어는 오른쪽 아래 도우미에게 물어봐도 돼요.")


def policy_view() -> None:
    back_button("pb_top")
    st.markdown("## 개인정보처리방침 · 이용약관")
    st.markdown(POLICY_MD)


SUGGESTIONS = ["가볍고 달콤한 화이트 추천해 줘", "스테이크에 어울리는 레드", "타닌이 뭐야?", "기록은 어떻게 남겨?", "운영자에게 문의할래요"]


def chat_send(text: str) -> None:
    text = (text or "").strip()
    if not text:
        return
    chat = st.session_state.setdefault("chat", [])
    u = st.session_state.get("user")
    hist, exclude, ent = None, set(), None
    if u:
        ent = user_entries()
        hist = build_profile(ent, items) if len(ent) else None
        exclude = set(hist.tasted) if hist is not None else set()
    r = chatbot.reply(text, chat, items, beginner, exclude, hist if (hist is not None and hist.usable) else None,
                      entries=ent)
    chat.append({"role": "user", "text": text})
    chat.append({"role": "assistant", "text": r.text, "wines": r.wine_ids, "contact": r.show_contact})
    if r.show_contact:
        st.session_state["contact_open"] = True


def chat_view() -> None:
    back_button("cb_top")
    from lingering import agent
    st.markdown(f"## {BRAND} 도우미" + (" <span class='lg-ai'>AI 소믈리에</span>" if agent.available() else ""),
                unsafe_allow_html=True)
    st.caption("와인 추천·검색, 와인 지식, 사용법을 물어보세요. 상황을 말해 주면 되물어 가며 골라 드려요. "
               "제안이나 문의도 여기서 운영자에게 보낼 수 있어요." if agent.available() else
               "와인 추천·검색, 와인 지식, 사용법을 물어보세요. 제안이나 문의도 여기서 운영자에게 보낼 수 있어요.")
    chat = st.session_state.setdefault("chat", [])
    with st.chat_message("assistant"):
        st.markdown(HELP_INTRO)
    for i, m in enumerate(chat):
        with st.chat_message(m["role"]):
            st.markdown(m["text"])
            ids = [w for w in m.get("wines") or [] if w in items.index]
            if ids:
                cols = st.columns(min(5, len(ids)))
                for j, wid in enumerate(ids[:5]):
                    w = items.loc[wid]
                    with cols[j], st.container(border=True):
                        st.markdown(f"<div class='lg-name lg-clamp2' style='font-size:14px'>{esc(w['wine_name'])}</div>"
                                    f"<div class='lg-sub lg-clamp1'>{esc(w['type_ko'])} · {esc(w['country_ko'])}</div>"
                                    f"<div class='lg-sub'>★ {w['avg_rating']:.1f} (평점 {int(w['n_ratings'])})</div>",
                                    unsafe_allow_html=True)
                        st.button("자세히", key=f"cw{i}_{j}", on_click=open_wine, args=(wid,), width="stretch")
    if not chat:
        pick = st.pills("예시 질문", SUGGESTIONS, key="chat_suggest", label_visibility="collapsed")
        if pick:
            st.session_state["chat_suggest"] = None
            chat_send(pick)
            st.rerun()
    with st.expander("📷 라벨 사진으로 와인 찾기"):
        label_panel("c_label")
    with st.expander("운영자에게 문의하기", expanded=st.session_state.get("contact_open", False)):
        st.markdown(CONTACT_TEXT)
        u = st.session_state.get("user")
        with st.form("contact_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input("이름 (선택)", value=u["display_name"] if u else "")
            email = c2.text_input("답변 받을 이메일", value=(u or {}).get("email") or "")
            kind = st.segmented_control("종류", ["제안", "문의", "오류 신고", "기타"], default="문의")
            msg = st.text_area("내용", height=120, max_chars=4000)
            agree = st.checkbox("답변을 위해 이름·이메일·내용을 수집하는 데 동의해요 (답변 후 1년 보관 뒤 삭제)")
            if st.form_submit_button("보내기", type="primary"):
                import re as _re
                if not _re.match(r"[^@\s]+@[^@\s]+\.[^@\s]+$", email.strip()):
                    st.error("답변 받을 이메일 주소를 확인해 주세요.")
                elif len(msg.strip()) < 5:
                    st.error("내용을 조금 더 적어 주세요.")
                elif not agree:
                    st.error("개인정보 수집에 동의해야 보낼 수 있어요.")
                else:
                    db.add_inquiry(email, kind or "기타", msg, name=name, user_id=u["id"] if u else None)
                    st.success(f"보냈어요. 운영자가 확인하고 {email}로 답변드릴게요. 급한 일은 {OPERATOR_PHONE}로 연락해 주세요.")
    if chat:
        st.button("대화 새로 시작", key="chat_reset", on_click=lambda: st.session_state.update(chat=[], contact_open=False))
    q = st.chat_input("무엇이든 물어보세요 (예: 이번 주말 집들이에 3만 원대 레드)")
    if q:
        with st.spinner("고르는 중..."):
            chat_send(q)
        st.rerun()


VIEWS = {"journal": lambda: journal_view(), "howto": howto_view, "guide": guide_view,
         "chat": chat_view, "policy": policy_view}
if st.session_state.get("item") in items.index:
    detail_view(st.session_state["item"])
else:
    VIEWS.get(st.session_state.get("view"), main_view)()

if st.session_state.get("view") != "chat" or st.session_state.get("item") in items.index:   # 도우미 화면엔 바닥글 없음
    footer()
if st.session_state.get("view") != "chat":   # 오른쪽 아래 떠 있는 도우미 버튼
    with st.container(key="lg_chatfab"):
        st.button("💬 도우미", key="chatfab_btn", on_click=open_view, args=("chat",))
