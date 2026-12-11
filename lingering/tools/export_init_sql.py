"""SQLite 기록(계정·와인 기록)을 Docker PostgreSQL 의 초기 데이터 db/init.sql 로 덤프한다.

docker compose 의 db(postgres) 컨테이너는 처음 뜰 때(데이터 볼륨이 비어 있을 때) db/init.sql 을 실행해
표를 만들고 이 데이터를 넣는다. 그래서 팀원은 docker compose up 만 하면 같은 계정(설렘_1 등)으로 로그인한다.

권장: 실제 회원 기록이 섞이지 않게 데모 전용 SQLite 를 만들어 덤프한다 (wine_spike 폴더, PowerShell).
    $env:LINGERING_DB="D:\\wine_spike\\demo_seollem.db"
    python lingering\\tools\\replay_user.py export_wine_v1.zip --user USR_1355729 --create-account --login 설렘_1 --password wine1234
    Remove-Item Env:LINGERING_DB
    python lingering\\tools\\export_init_sql.py --sqlite demo_seollem.db

옵션
    --only 설렘_1,설렘_2   이 아이디만 넣는다 (그 계정의 기록만)
    --inquiries            문의 내역도 넣는다 (기본은 넣지 않음: 개인정보)
    --out                  기본 lingering/db/init.sql
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_ROOT))

from lingering.db import ENTRY_FIELDS, ID_PG, INDEXES, SCHEMA  # noqa: E402
from lingering.settings import DB_PATH  # noqa: E402

USER_COLS = ["id", "username", "display_name", "pw_hash", "salt", "created_at", "provider", "google_sub", "email"]
ENTRY_COLS = ["id", "user_id", *ENTRY_FIELDS, "created_at", "updated_at"]
INQ_COLS = ["id", "user_id", "name", "email", "kind", "message", "status", "created_at"]


def lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def inserts(table: str, cols: list[str], rows: list[dict]) -> list[str]:
    out = []
    for r in rows:
        out.append(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(lit(r.get(c)) for c in cols)});")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sqlite", default=str(DB_PATH))
    ap.add_argument("--only", default=None)
    ap.add_argument("--inquiries", action="store_true")
    ap.add_argument("--out", default=str(APP_ROOT / "db" / "init.sql"))
    a = ap.parse_args()

    src = Path(a.sqlite)
    if not src.exists():
        sys.exit(f"SQLite 파일이 없어요: {src}")
    s = sqlite3.connect(src)
    s.row_factory = sqlite3.Row
    ucols = {r["name"] for r in s.execute("PRAGMA table_info(users)")}
    users = [{c: (r[c] if c in ucols else None) for c in USER_COLS} for r in s.execute("SELECT * FROM users ORDER BY id")]
    for u in users:
        u["provider"] = u["provider"] or "local"
    if a.only:
        keep = {x.strip().lower() for x in a.only.split(",") if x.strip()}
        users = [u for u in users if u["username"].lower() in keep]
        missing = keep - {u["username"].lower() for u in users}
        if missing:
            sys.exit(f"이 아이디가 {src} 에 없어요: {', '.join(sorted(missing))}")
    ids = {u["id"] for u in users}
    ecols = {r["name"] for r in s.execute("PRAGMA table_info(entries)")}   # 옛 DB 에는 is_public 칸이 없을 수 있다
    entries = [{c: (r[c] if c in ecols else (0 if c == "is_public" else None)) for c in ENTRY_COLS}
               for r in s.execute("SELECT * FROM entries ORDER BY id") if r["user_id"] in ids]
    inq = []
    if a.inquiries:
        inq = [{c: r[c] for c in INQ_COLS} for r in s.execute("SELECT * FROM inquiries ORDER BY id")
               if r["user_id"] is None or r["user_id"] in ids]
    s.close()

    ddl = SCHEMA.format(ID=ID_PG)
    lines = [
        "-- 설렘(SEOLLEM) 초기 DB: docker compose 의 postgres 컨테이너가 처음 뜰 때 실행된다.",
        f"-- 만든 때: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · 원본: {src.name}",
        f"-- 계정 {len(users)}개 ({', '.join(u['username'] for u in users)}), 와인 기록 {len(entries)}개, 문의 {len(inq)}개",
        "-- 다시 만들기: python lingering/tools/export_init_sql.py --sqlite <SQLite 파일>",
        "-- 다시 적용: docker compose down -v  →  docker compose up  (-v 는 DB 데이터를 지우고 이 파일로 새로 시작)",
        "",
        "SET client_encoding = 'UTF8';",
        "BEGIN;",
        ddl.strip(),
        *[i + ";" for i in INDEXES],
        "",
        *inserts("users", USER_COLS, users),
        "",
        *inserts("entries", ENTRY_COLS, entries),
        *([""] + inserts("inquiries", INQ_COLS, inq) if inq else []),
        "",
        "-- 번호를 직접 넣었으므로 다음 번호가 겹치지 않게 맞춘다",
    ]
    for t in ("users", "entries", "inquiries"):
        lines.append(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), "
                     f"GREATEST((SELECT COALESCE(MAX(id), 0) FROM {t}), 1), (SELECT COUNT(*) > 0 FROM {t}));")
    lines.append("COMMIT;")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"저장: {out}  (계정 {len(users)}개, 기록 {len(entries)}개, 문의 {len(inq)}개)")
    if not a.only and len(users) > 3:
        print("확인: 데모가 아닌 실제 회원 계정이 섞여 있지 않은지 보세요. 필요하면 --only 로 골라 넣으세요.")


if __name__ == "__main__":
    main()
