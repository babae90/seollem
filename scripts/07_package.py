"""7단계: 모델팀 전달 묶음 만들기 → spike_delivery/ 와 spike_delivery.zip

보내는 것: raw/ 5개, meta/, config.yaml, src/common.py, requirements.txt
보내지 않는 것: .env(API 키), data/source/, data/interim/
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.common import RAW_FILES, ROOT, get_logger, get_paths, load_config  # noqa: E402

log = get_logger("07_package")


def main() -> None:
    cfg = load_config()
    P = get_paths(cfg)
    report = P["meta"] / "build_report.txt"
    if not report.exists() or "필수 검증 통과" not in report.read_text(encoding="utf-8"):
        sys.exit("build_report.txt에 '필수 검증 통과'가 없습니다. python build_dataset.py 를 먼저 실행하세요.")

    out = ROOT / cfg["delivery"]["dir"]
    if out.exists():
        shutil.rmtree(out)
    (out / "raw").mkdir(parents=True)
    for f in RAW_FILES:
        shutil.copy2(P["raw"] / f, out / "raw" / f)
    shutil.copytree(P["meta"], out / "meta")
    (out / "src").mkdir()
    shutil.copy2(ROOT / "src" / "common.py", out / "src" / "common.py")
    for f in ["config.yaml", "requirements.txt"]:
        shutil.copy2(ROOT / f, out / f)

    leaked = [p for p in out.rglob("*") if p.name == ".env" or "api_key" in p.name.lower()]
    if leaked:
        sys.exit(f"API 키로 보이는 파일이 들어 있습니다: {leaked}")

    zip_path = shutil.make_archive(str(out), "zip", root_dir=out)
    log.info("전달 묶음: %s", zip_path)


if __name__ == "__main__":
    main()
