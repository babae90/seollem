"""전처리부터 검증까지 한 번에 실행 (3 → 4 → 5 → 6단계).

수집(1·2단계)은 처음 한 번만 따로 실행한다.
    python scripts/01_fetch_xwines.py
    python scripts/02_fetch_winemag.py     (winemag.enabled: true일 때만)
    python build_dataset.py
    python scripts/07_package.py
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = ["03_preprocess.py", "04_build_interactions.py", "05_build_kg.py", "06_validate.py"]

for step in STEPS:
    print(f"\n===== {step} =====", flush=True)
    if subprocess.run([sys.executable, str(ROOT / "scripts" / step)], cwd=ROOT).returncode != 0:
        sys.exit(f"{step} 단계에서 멈췄습니다. 위 메시지를 확인하세요.")
print("\n빌드 완료. 다음: python scripts/07_package.py")
