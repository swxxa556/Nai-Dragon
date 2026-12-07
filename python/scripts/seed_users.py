"""初始化演示账号（幂等）：给 user 表插入演示用的学生/教师账号。

用法（在 python 工程目录下执行）：
    ./.venv/Scripts/python.exe -m scripts.seed_users

已存在的用户名会跳过、不覆盖；密码用 bcrypt 哈希后存入，绝不存明文。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import get_settings  # noqa: E402
from db import mysql_utils  # noqa: E402
from utils.security import get_hashed_password  # noqa: E402

# (username, 明文密码, 角色, 昵称) —— 与前端演示账号保持一致
DEMO_USERS = [
    ("2024591827", "123456", "student", "奶小萌"),
    ("admin", "admin", "teacher", "奶萌导师"),
]


def main() -> int:
    settings = get_settings()
    database = settings.database_name
    if not mysql_utils.database_exists(database):
        print(f"库 {database} 不存在，请先运行： python -m scripts.init_db")
        return 1

    with mysql_utils.connect(database) as conn:
        with conn.cursor() as cur:
            for username, password, role, nickname in DEMO_USERS:
                cur.execute("SELECT id FROM `user` WHERE username = %s LIMIT 1", (username,))
                if cur.fetchone():
                    print(f"  已存在，跳过：{username}")
                    continue
                cur.execute(
                    "INSERT INTO `user` (username, password, nickname, role) "
                    "VALUES (%s, %s, %s, %s)",
                    (username, get_hashed_password(password), nickname, role),
                )
                print(f"  已创建：{username}（{role}）")
        conn.commit()
    print("演示账号初始化完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
