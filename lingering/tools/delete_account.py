"""계정 하나를 지운다 (그 계정의 와인 기록도 함께. 되돌릴 수 없음).

    python lingering\\tools\\delete_account.py chris

지우기 전에 계정 정보와 기록 수를 보여 주고, 아이디를 한 번 더 입력해야 지운다.
대상 DB 는 앱과 같다: DATABASE_URL(또는 secrets) 이 있으면 PostgreSQL, 없으면 SQLite(LINGERING_DB 또는 data/app/lingering.db).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lingering import db  # noqa: E402
from lingering.settings import DB_PATH  # noqa: E402


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    name = sys.argv[1].strip()
    db.init()
    where = "PostgreSQL" if db.backend() == "postgres" else f"SQLite {DB_PATH}"
    with db.connect() as con:
        u = con.one("SELECT id, username, display_name, provider, created_at FROM users WHERE lower(username) = lower(?)",
                    (name,))
        if not u:
            sys.exit(f"'{name}' 계정이 없어요. ({where})")
        n = con.one("SELECT count(*) AS n FROM entries WHERE user_id = ?", (u["id"],))["n"]
    print(f"DB: {where}")
    print(f"계정: {u['username']} (이름 {u['display_name']}, {u['provider']}, 가입 {str(u['created_at'])[:10]}) · 와인 기록 {n}개")
    if input("정말 지우려면 아이디를 다시 입력하세요: ").strip().lower() != u["username"].lower():
        sys.exit("취소했어요. 아무것도 지우지 않았어요.")
    db.delete_user(int(u["id"]))
    print(f"지웠어요: {u['username']} 계정과 기록 {n}개")


if __name__ == "__main__":
    main()
