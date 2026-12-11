"""로고. 기본은 서비스 이름 '설렘과 기다림' 워드마크(WORDMARK). 아래는 예전 Lingering 로고 설명:

Lingering 로고: 굵은 느낌의 부드러운 필기체 글자 + 글자 뒤에 옅게 깔린 와인잔.

잔은 입구가 넓은 버건디형으로, 볼과 스템 윗부분 1/3만 그리고 스템 끝은 흐려지며 사라진다.
잔에 담긴 와인이 'ing' 아래쪽을 받치듯 글자 뒤에 반투명하게 놓인다.

직접 찍은 잔 사진을 그림처럼 바꾼 이미지(tools/glass_to_illustration.py 결과)가
assets/glass.png 에 있으면 그림 대신 그 이미지를 쓴다.
"""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

ASSET = Path(__file__).resolve().parents[1] / "assets" / "glass.png"
WINE_LEVEL = 74   # 와인 표면 높이(잔 그림 좌표). 클수록 와인이 적어진다

# 로고 글꼴 후보: 필기체 느낌이지만 과하지 않고 굵은 것 위주
# 각 후보 = (Google Fonts 요청 목록, [(글자, font-family, 굵기, 기울임, 추가 CSS), …])
BRAND_NAME = "설렘과 기다림"
BRAND_EN = "SEOLLEM &amp; GIDARIM"
# 로고에 실제로 쓰는 글자 (서비스 이름은 그대로 두고 로고에는 '설렘'만)
LOGO_EN = "SEOLLEM"
LOGO_KR = "설렘"
WORDMARK = "G · 설렘과 기다림 (Cinzel + Noto Serif KR)"

LOGO_STYLES: dict[str, tuple[list[str], list[tuple[str, str, int, str, str]]]] = {
    "A · Great Vibes L + Fraunces 이탤릭": (
        ["Great+Vibes", "Fraunces:ital,wght@1,700"],
        [("L", "'Great Vibes', cursive", 400, "normal", "font-size:1.32em;margin-right:-0.04em;"),
         ("ingering", "'Fraunces', serif", 700, "italic", "")]),
    "B · Fraunces 굵은 이탤릭": (
        ["Fraunces:ital,wght@1,800"],
        [("Lingering", "'Fraunces', serif", 800, "italic", "")]),
    "C · Playfair Display 굵은 이탤릭": (
        ["Playfair+Display:ital,wght@1,700"],
        [("Lingering", "'Playfair Display', serif", 700, "italic", "")]),
    "D · Dancing Script 굵게": (
        ["Dancing+Script:wght@700"],
        [("Lingering", "'Dancing Script', cursive", 700, "normal", "font-size:1.12em;")]),
    "E · Lobster Two 굵은 이탤릭": (
        ["Lobster+Two:ital,wght@1,700"],
        [("Lingering", "'Lobster Two', cursive", 700, "italic", "")]),
    "F · Courgette": (
        ["Courgette"],
        [("Lingering", "'Courgette', cursive", 400, "normal", "")]),
    # 서비스 이름 '설렘과 기다림' 로고: 영문 대문자 + 얇은 나눔 줄 + 한글, 잔 없이 글자만 (와인 라벨 구성)
    WORDMARK: (
        ["Cinzel:wght@500", "Noto+Serif+KR:wght@400"],
        []),
}
DEFAULT_STYLE = WORDMARK


def fonts_import_url(style: str | None = None) -> str:
    """style이 없으면 후보 전체 글꼴을 한 번에 불러온다."""
    fams: list[str] = []
    for name, (g, _) in LOGO_STYLES.items():
        if style is None or name == style:
            fams += [f for f in g if f not in fams]
    return "https://fonts.googleapis.com/css2?" + "&".join(f"family={f}" for f in fams) + "&display=swap"


def glass_svg(color: str = "#7B1E3A", uid: str = "g") -> str:
    """조금 슬림한 버건디형 잔(볼이 길고 입구가 살짝 좁음)의 볼 + 스템 윗부분 1/3.
    시계 방향 34° 기울임, 스템 끝은 흐려짐, 와인 표면은 수평. viewBox 160×170, 볼 중심 (80, 60)."""
    bowl = "M50 4 C42 24 36 48 38 72 C41 100 60 114 80 114 C100 114 119 100 122 72 C124 48 118 24 110 4"
    return f"""<svg class="lg-glass" viewBox="0 0 160 170" aria-hidden="true">
<defs>
  <clipPath id="{uid}-bowl"><path d="{bowl} Z"/></clipPath>
  <linearGradient id="{uid}-stem" gradientUnits="userSpaceOnUse" x1="80" y1="114" x2="80" y2="150">
    <stop offset="0" stop-color="{color}" stop-opacity="1"/>
    <stop offset="1" stop-color="{color}" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="{uid}-wine" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{color}" stop-opacity="0.85"/>
    <stop offset="1" stop-color="{color}" stop-opacity="1"/>
  </linearGradient>
</defs>
<g transform="rotate(34 80 60)">
  <g clip-path="url(#{uid}-bowl)">
    <g transform="rotate(-34 80 60)">
      <rect x="-40" y="{WINE_LEVEL}" width="240" height="120" fill="url(#{uid}-wine)"/>
      <path d="M0 {WINE_LEVEL} Q80 {WINE_LEVEL - 4} 160 {WINE_LEVEL}" stroke="#FFFFFF" stroke-width="2" fill="none" opacity="0.5"/>
    </g>
  </g>
  <path d="{bowl}" stroke="{color}" stroke-width="2.6" fill="none" stroke-linecap="round"/>
  <ellipse cx="80" cy="4" rx="30" ry="3.6" stroke="{color}" stroke-width="2.2" fill="none"/>
  <path d="M112 30 C120 46 121 62 117 80" stroke="#FFFFFF" stroke-width="3.4" fill="none" opacity="0.6" stroke-linecap="round"/>
  <path d="M80 114 L80 150" stroke="url(#{uid}-stem)" stroke-width="3" stroke-linecap="round"/>
</g>
</svg>"""


def glass_html(color: str = "#7B1E3A", uid: str = "g") -> str:
    if ASSET.exists():
        data = base64.b64encode(ASSET.read_bytes()).decode()
        return f'<img class="lg-glass" src="data:image/png;base64,{data}" alt="" aria-hidden="true">'
    return glass_svg(color, uid)


# 배치: 잔(150 px)이 'ing' 뒤에 반투명하게 놓이고, 잔에 담긴 와인의 윗면이 'in' 바로 아래(기준선)에 온다.
# 글꼴마다 폭이 달라도 글자 끝을 기준으로 붙으므로 위치가 유지된다.
LOGO_CSS = """
.lg-mark { position: relative; display: inline-flex; flex-direction: column; align-items: center; padding: 26px 6px 22px; }
.lg-mark-en, .lg-mark-rule, .lg-mark-kr { position: relative; z-index: 1; }
.lg-backdrop { position: absolute; z-index: 0; left: 50%; top: 50%; transform: translate(-50%, -50%);
               width: 680px !important; max-width: none !important; height: 210px !important; object-fit: cover !important;
               object-position: 50% 42%; pointer-events: none;
               -webkit-mask-image: radial-gradient(ellipse 50% 50% at 50% 50%, #000 45%, transparent 100%);
               mask-image: radial-gradient(ellipse 50% 50% at 50% 50%, #000 45%, transparent 100%); }
.lg-mark-en { font-family: 'Cinzel', serif; font-weight: 500; font-size: 46px; line-height: 1.05;
              letter-spacing: 0.2em; margin-right: -0.2em; white-space: nowrap; }
.lg-mark-rule { width: 120px; height: 1px; background: currentColor; opacity: 0.45; margin: 13px 0 12px; }
.lg-mark-kr { font-family: 'Noto Serif KR', serif; font-weight: 400; font-size: 19px; letter-spacing: 0.45em;
              margin-right: -0.45em; white-space: nowrap; }
.lg-brand { position: relative; display: inline-block; padding: 34px 26px 58px 4px; }
.lg-logo { position: relative; z-index: 1; font-size: 64px; line-height: 1; letter-spacing: 0.3px; white-space: nowrap; }
.lg-glass { position: absolute; z-index: 0; right: 22px; top: 26px; width: 150px; height: 160px;
            opacity: 0.32; pointer-events: none; overflow: visible; }
"""


INK = "#2A2124"   # 먹색


# 워드마크 뒤에 아주 옅게 깔리는 흑백 와인 셀러 그림 (벽돌 아치 터널, 오크통, 벽 와인 랙). 직접 그린 선화이며 외부 그림을 쓰지 않는다.
# 깊이는 안쪽으로 갈수록 어두워지는 그러데이션과 소실점으로 모이는 바닥 선으로 내고, 좌우 끝은 마스크로 자연스럽게 사라지게 했다.
BACKDROP_IMG = Path(__file__).resolve().parent / "brand" / "cellar.jpg"


@lru_cache(maxsize=1)
def _backdrop_data() -> str:
    """흑백 셀러 사진(brand/cellar.jpg)을 data URI 로. 파일이 없으면 빈 문자열(배경 없음)."""
    if not BACKDROP_IMG.exists():
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(BACKDROP_IMG.read_bytes()).decode()


def backdrop_html(opacity: float) -> str:
    src = _backdrop_data()
    if not src or opacity <= 0:
        return ""
    return f'<img class="lg-backdrop" src="{src}" alt="" aria-hidden="true" style="opacity:{opacity}">'


def logo_html(style: str = DEFAULT_STYLE, color: str = "#7B1E3A", uid: str = "g") -> str:
    if style == WORDMARK or style not in LOGO_STYLES:
        from lingering.settings import BACKDROP_OPACITY
        backdrop = backdrop_html(BACKDROP_OPACITY)
        return (f'<span class="lg-mark" style="color:{color}" aria-label="{BRAND_NAME}">{backdrop}'
                f'<span class="lg-mark-en">{LOGO_EN}</span><span class="lg-mark-rule"></span>'
                f'<span class="lg-mark-kr">{LOGO_KR}</span></span>')
    _, segs = LOGO_STYLES.get(style, LOGO_STYLES[DEFAULT_STYLE])
    text = "".join(f'<span style="font-family:{fam};font-weight:{w};font-style:{sty};{extra}">{t}</span>'
                   for t, fam, w, sty, extra in segs)
    return (f'<span class="lg-brand">{glass_html(color, uid)}'
            f'<span class="lg-logo" style="color:{color}" aria-label="Lingering">{text}</span></span>')
