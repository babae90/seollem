"""2단계 (선택): WineEnthusiast 리뷰 13만 건 받기 (Kaggle: zynicide/wine-reviews).

config의 winemag.enabled가 true일 때만 필요하다. 생산자(와이너리)별 맛 키워드를 뽑아
리뷰에 한 문장으로 덧붙이는 데 쓴다. 라이선스가 CC BY-NC-SA 4.0(비상업)이라 기본은 꺼 둔다.

준비: Kaggle 계정 → Settings → API → Create New Token → kaggle.json을
      Windows는 C:\\Users\\<이름>\\.kaggle\\, macOS/Linux는 ~/.kaggle/ 에 둔다.
실행: python scripts/02_fetch_winemag.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common import ROOT, get_logger, load_config  # noqa: E402

log = get_logger("02_winemag")


def main() -> None:
    cfg = load_config()
    wm = cfg["winemag"]
    if not wm["enabled"]:
        log.info("winemag.enabled: false 이므로 건너뜁니다.")
        return
    out = ROOT / wm["dir"]
    out.mkdir(parents=True, exist_ok=True)
    if (out / wm["file"]).exists():
        log.info("이미 있음: %s", out / wm["file"])
        return
    cmd = [sys.executable, "-m", "kaggle", "datasets", "download", "-d", "zynicide/wine-reviews",
           "-p", str(out), "--unzip"]
    log.info("실행: %s", " ".join(cmd))
    if subprocess.run(cmd).returncode != 0 or not (out / wm["file"]).exists():
        log.error("다운로드 실패. kaggle.json 위치를 확인하거나, Kaggle 웹에서 받아 %s 에 %s 를 넣어 주세요.",
                  out, wm["file"])
        sys.exit(1)
    log.info("완료: %s", out / wm["file"])


if __name__ == "__main__":
    main()
