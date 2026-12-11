"""1단계: X-Wines 원천 데이터 받기.

- test 버전: GitHub에서 바로 받는다 (코드 동작 확인용, 평점 1천 건).
- slim / full 버전: 공식 Google Drive 폴더에서 받는다.
  gdown이 설치돼 있으면 자동으로 받고, 안 되면 수동으로 받는 방법을 안내한다.

실행:  python scripts/01_fetch_xwines.py            (config의 dataset_version)
       python scripts/01_fetch_xwines.py --version test
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common import ROOT, find_xwines_files, get_logger, load_config  # noqa: E402

log = get_logger("01_fetch")


def fetch_test(cfg: dict, out: Path) -> None:
    base = cfg["source"]["test_base_url"]
    for name in cfg["source"]["test_files"]:
        dest = out / name
        if dest.exists():
            log.info("이미 있음: %s", dest.name)
            continue
        log.info("다운로드: %s", name)
        r = requests.get(f"{base}/{name}", timeout=60)
        r.raise_for_status()
        dest.write_bytes(r.content)


def unzip_all(folder: Path, out: Path) -> None:
    for z in folder.rglob("*.zip"):
        with zipfile.ZipFile(z) as zf:
            for m in zf.namelist():
                if m.lower().endswith(".csv"):
                    target = out / Path(m).name
                    if not target.exists():
                        with zf.open(m) as src, open(target, "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        log.info("압축 해제: %s", target.name)


def fetch_drive(cfg: dict, version: str, out: Path) -> None:
    drive_tmp = out / "_drive"
    if shutil.which("gdown") or _has_module("gdown"):
        log.info("gdown으로 Google Drive 폴더를 받습니다 (용량이 커서 오래 걸릴 수 있음)")
        cmd = [sys.executable, "-m", "gdown", "--folder", cfg["source"]["drive_folder"],
               "-O", str(drive_tmp)]
        res = subprocess.run(cmd)
        if res.returncode == 0:
            # 버전 이름이 들어간 파일만 골라 둔다 (예: XWines_Slim_...)
            key = version.lower()
            for f in drive_tmp.rglob("*"):
                if f.is_file() and key in f.name.lower():
                    if f.suffix.lower() == ".zip":
                        unzip_all(f.parent, out)
                    elif f.suffix.lower() == ".csv":
                        shutil.copy2(f, out / f.name)
    _check_or_explain(cfg, version, out)


def _has_module(name: str) -> bool:
    try:
        __import__(name)
        return True
    except ImportError:
        return False


def _check_or_explain(cfg: dict, version: str, out: Path) -> None:
    wines, ratings = find_xwines_files(out)
    if len(wines) == 1 and len(ratings) == 1:
        log.info("준비 완료: %s, %s", wines[0].name, ratings[0].name)
        return
    log.warning("찾은 와인 파일 %s, 평점 파일 %s", [p.name for p in wines], [p.name for p in ratings])
    log.warning(
        "\n%s 버전 파일을 자동으로 찾지 못했습니다. 아래처럼 수동으로 넣어 주세요.\n"
        "  1) 브라우저에서 %s 를 열고 'last' 폴더로 들어갑니다.\n"
        "  2) 이름에 '%s'가 들어간 파일을 받습니다 (zip 그대로 넣어도 자동으로 풉니다).\n"
        "  3) %s 폴더에 넣습니다. 와인 파일은 '..._wines.csv', 평점 파일은 '..._ratings.csv' 형태여야 합니다.\n"
        "     같은 폴더에 다른 버전의 CSV가 섞여 있으면 지워 주세요.\n"
        "  4) 다시 실행해 '준비 완료'가 나오는지 확인합니다.",
        version, cfg["source"]["drive_folder"], version.capitalize(), out)
    sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", choices=["test", "slim", "full"])
    args = ap.parse_args()
    cfg = load_config()
    version = args.version or cfg["dataset_version"]
    out = ROOT / cfg["source"]["xwines_dir"] / version
    out.mkdir(parents=True, exist_ok=True)

    if version == "test":
        fetch_test(cfg, out)
        _check_or_explain(cfg, version, out)
    else:
        unzip_all(out, out)  # 수동으로 zip을 넣어 둔 경우
        w_, r_ = find_xwines_files(out)
        if w_ and r_:
            _check_or_explain(cfg, version, out)
        else:
            fetch_drive(cfg, version, out)


if __name__ == "__main__":
    main()
