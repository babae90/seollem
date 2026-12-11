"""내 PC의 SQLite 기록(lingering.db)을 PostgreSQL 로 옮긴다. 처음 배포할 때 한 번만 쓴다.

계정(아이디·Google)과 와인 기록을 번호(id)까지 그대로 옮긴다. 비밀번호는 해시 그대로 옮기므로
기존 아이디·비밀번호로 그대로 로그인할 수 있다.
대상 DB에 이미 계정이 있으면 겹칠 수 있어 멈춘다 (--force 로 강제 가능하지만 권장하지 않음).

실행 (wine_spike 폴더에서):
    $env:DATABASE_URL = "postgresql://..."        # PowerShell
    python lingering\\tools\\migrate_to_postgres.py
    또는  python lingering\\tools\\migrate_to_postgres.py --url "postgresql://..." --sqlite data\\app\\lingering.db
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))

USER_COLS = ["id", "username", "display_name", "pw_hash", "salt", "created_at", "provider", "google_sub", "email"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=None, help="PostgreSQL 주소 (없으면 환경 변수 DATABASE_URL)")
    ap.add_argument("--sqlite", default=None, help="옮길 SQLite 파일 (기본 settings.DB_PATH)")
    ap.add_argument("--force", action="store_true", help="대상 DB에 계정이 있어도 진행")
    a = ap.parse_args()

    if a.url:
        os.environ["DATABASE_URL"] = a.url
    if not os.getenv("DATABASE_URL"):
        sys.exit("PostgreSQL 주소가 없습니다. --url 또는 환경 변수 DATABASE_URL 을 지정하세요.")

    from lingering import db
    from lingering.settings import DB_PATH

    src = Path(a.sqlite) if a.sqlite else DB_PATH
    if not src.exists():
        sys.exit(f"SQLite 파일이 없습니다: {src}")

    s = sqlite3.connect(src)
    s.row_factory = sqlite3.Row
    ucols = {r["name"] for r in s.execute("PRAGMA table_info(users)")}
    users = [{c: (r[c] if c in ucols else None) for c in USER_COLS} for r in s.execute("SELECT * FROM users ORDER BY id")]
    for u in users:
        u["provider"] = u["provider"] or "local"
    ecols = ["id", "user_id", *db.ENTRY_FIELDS, "created_at", "updated_at"]
    entries = [{c: r[c] for c in ecols} for r in s.execute("SELECT * FROM entries ORDER BY id")]
    s.close()

    db.init()
    with db.connect() as con:
        n_exist = con.one("SELECT count(*) AS n FROM users")["n"]
        if n_exist and not a.force:
            sys.exit(f"대상 DB에 이미 계정 {n_exist}개가 있습니다. 비어 있는 DB에만 옮기세요 (--force 로 강제).")
        for u in users:
            con.execute(f"INSERT INTO users ({', '.join(USER_COLS)}) VALUES ({', '.join('?' * len(USER_COLS))})",
                        [u[c] for c in USER_COLS])
        for e in entries:
            con.execute(f"INSERT INTO entries ({', '.join(ecols)}) VALUES ({', '.join('?' * len(ecols))})",
                        [e[c] for c in ecols])
        # 번호를 직접 넣었으므로 다음 번호가 겹치지 않게 맞춘다
        for t in ("users", "entries"):
            con.execute(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), "
                        f"GREATEST((SELECT COALESCE(MAX(id), 0) FROM {t}), 1), "
                        f"(SELECT COUNT(*) > 0 FROM {t}))")
    print(f"옮김: 계정 {len(users)}개, 와인 기록 {len(entries)}개  ({src} → PostgreSQL)")


if __name__ == "__main__":
    main()
