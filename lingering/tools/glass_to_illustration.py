"""직접 찍은 와인잔 사진 → 그림 같은 로고용 이미지 (assets/glass.png)

사용:
    python tools/glass_to_illustration.py 내사진.jpg
    python tools/glass_to_illustration.py 내사진.jpg --angle 18 --keep 0.72 --color "#7B1E3A"

찍는 요령
- 배경은 흰 벽·흰 종이처럼 밝고 단색이면 가장 깔끔하게 나옵니다.
- 와인이 조금 담긴 사진이면 와인 부분이 짙은 색으로 채워집니다.
- 똑바로 세운 잔을 프로그램으로 기울이면 와인 표면도 같이 기울어 보입니다. 자연스럽게 하려면
  잔을 손으로 기울인 채(스템이 왼쪽 아래로) 찍고 --angle 0 으로 돌리세요. 와인 표면이 수평으로 남습니다.

처리 순서
1) 밝은 배경을 투명하게 지움   2) 윤곽선을 뽑아 펜 선처럼 굵게
3) 와인처럼 어두운 부분은 와인색으로 평평하게 칠함(포스터 효과)
4) 볼과 스템 윗부분만 남기고 끝을 흐리게   5) 시계 방향으로 살짝 기울임   6) 여백을 잘라 저장
로고에서는 글자 뒤에 반투명하게 깔립니다(투명도는 logo.py 의 .lg-glass opacity).

결과가 생기면 앱 로고가 자동으로 그림 대신 이 이미지를 씁니다. 지우면 다시 그림으로 돌아갑니다.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

OUT = Path(__file__).resolve().parents[1] / "assets" / "glass.png"


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def illustrate(src: Path, color: str, angle: float, size: int, bg_cut: int, line: int,
               keep: float = 0.72, fade: float = 0.12) -> Image.Image:
    img = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    img.thumbnail((900, 900))
    gray = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)

    # 1) 배경: 아주 밝은 부분 = 투명
    fg = gray.point(lambda v: 255 if v < bg_cut else 0).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))

    # 2) 윤곽선: 잔 실루엣의 테두리(끊기지 않는 바깥선) + 안쪽의 진한 가장자리(선 굵기 단계만큼 굵게)
    k = 2 * line + 1
    outline = ImageChops.subtract(fg.filter(ImageFilter.MaxFilter(k)), fg.filter(ImageFilter.MinFilter(3)))
    inner = gray.filter(ImageFilter.GaussianBlur(1.5)).filter(ImageFilter.FIND_EDGES)
    inner = ImageOps.autocontrast(inner).point(lambda v: 255 if v > 90 else 0).filter(ImageFilter.MaxFilter(3))
    edges = ImageChops.lighter(outline, inner)

    r, g, b = hex_rgb(color)
    # 3) 와인(어두운 부분)을 평평한 색면으로
    wine = gray.point(lambda v: 255 if v < 90 else 0).filter(ImageFilter.ModeFilter(7))

    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    glass_tint = Image.new("RGBA", img.size, (r, g, b, 28))              # 유리 면: 아주 옅은 와인색
    out.paste(glass_tint, mask=fg)
    out.paste(Image.new("RGBA", img.size, (r, g, b, 235)), mask=ImageChops.multiply(wine, fg))
    out.paste(Image.new("RGBA", img.size, (r, g, b, 255)), mask=ImageChops.multiply(edges, fg))

    # 3-1) 볼과 스템 윗부분만 남기고 끝을 흐리게: 위에서 keep 비율까지 남기고, 마지막 fade 구간은 점점 투명
    if keep < 1:
        bbox = out.getbbox() or (0, 0, out.width, out.height)
        top, bottom = bbox[1], bbox[3]
        cut = top + (bottom - top) * keep
        fade_start = cut - (bottom - top) * fade
        alpha = out.getchannel("A")
        ramp = Image.new("L", out.size, 255)
        px = ramp.load()
        for y in range(out.height):
            v = 255 if y <= fade_start else 0 if y >= cut else int(255 * (cut - y) / max(1, cut - fade_start))
            for x in range(out.width):
                px[x, y] = v
        out.putalpha(ImageChops.multiply(alpha, ramp))

    # 4) 기울이기: PIL은 반시계가 +, 시계 방향으로 angle도 기울임
    out = out.rotate(-angle, resample=Image.BICUBIC, expand=True)

    # 5) 여백 자르고 크기 맞추기
    box = out.getbbox()
    if box:
        out = out.crop(box)
    out.thumbnail((size, size), Image.LANCZOS)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("photo", type=Path, help="직접 찍은 와인잔 사진")
    ap.add_argument("--angle", type=float, default=18, help="시계 방향 기울기(도). 기본 18 = 스템이 글자 쪽으로 살짝")
    ap.add_argument("--color", default="#7B1E3A", help="선과 와인 색")
    ap.add_argument("--size", type=int, default=400, help="결과 최대 크기(px)")
    ap.add_argument("--bg-cut", type=int, default=235, help="이 밝기 이상은 배경으로 지움 (배경이 덜 지워지면 낮추기)")
    ap.add_argument("--line", type=int, default=2, help="선 굵기 단계 (1~4)")
    ap.add_argument("--keep", type=float, default=0.72,
                    help="위에서부터 남길 높이 비율. 0.72 ≈ 볼 + 스템 윗부분 1/3 (1이면 잔 전체)")
    ap.add_argument("--fade", type=float, default=0.12, help="남긴 부분 끝에서 흐려지는 구간 비율")
    args = ap.parse_args()
    if not args.photo.exists():
        raise SystemExit(f"사진이 없습니다: {args.photo}")
    img = illustrate(args.photo, args.color, args.angle, args.size, args.bg_cut, args.line, args.keep, args.fade)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT)
    print(f"저장: {OUT} ({img.width}×{img.height}). 앱을 새로고침하면 로고에 반영됩니다.")
    print("위치나 크기가 어색하면 lingering/logo.py 의 LOGO_CSS(.lg-glass)에서 right·bottom·width를 조정하세요.")


if __name__ == "__main__":
    main()
