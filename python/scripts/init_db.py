"""建库脚本：创建 MySQL 库，再按 schema.mysql.sql 建表、索引、视图。

用法（在 A:\\Student\\python 下执行）：
    .\\.venv\\Scripts\\python.exe -m scripts.init_db

重复执行是安全的（IF NOT EXISTS / OR REPLACE，已有的不动）；
--check 只看不动；--recreate 先删库再重建（**会清空全部数据**）。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import get_settings  # noqa: E402
from db import mysql_utils  # noqa: E402


def show_state(conn, title: str = "当前库内容") -> None:
    """打印库里现有的对象和行数。"""
    objects = mysql_utils.existing_objects(conn)
    print(f"\n  {title}：")
    for kind, label in (
        ("table", "表"),
        ("view", "视图"),
        ("trigger", "触发器"),
        ("index", "索引"),
    ):
        names = objects.get(kind, [])
        print(f"    {label}（{len(names)}）：{', '.join(names) if names else '（无）'}")

    counts = mysql_utils.table_counts(conn)
    if any(counts.values()):
        print("    行数：" + "  ".join(f"{k}={v}" for k, v in counts.items()))


def confirm(prompt: str, assume_yes: bool) -> bool:
    """危险操作前要求手动输入完整的 yes 再继续，防止手滑清空数据。"""
    if assume_yes:
        print(f"  {prompt} → 已用 --yes 跳过确认")
        return True
    try:
        answer = input(f"  {prompt}（输入 yes 继续）: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n  已取消")
        return False
    return answer == "yes"


def main() -> int:
    settings = get_settings()

    parser = argparse.ArgumentParser(description="创建 MySQL 库并建表（幂等，可重复执行）")
    parser.add_argument(
        "--database",
        default=settings.database_name,
        help="目标库名（默认取 .env 的 DATABASE_URL 里的库名）",
    )
    parser.add_argument(
        "--schema",
        default=str(settings.resolve(settings.schema_sql)),
        help="建表 SQL（默认取 .env 的 SCHEMA_SQL）",
    )
    parser.add_argument("--check", action="store_true", help="只查看当前库结构，不执行任何改动")
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="先删库再重建（**会清空全部数据**）",
    )
    parser.add_argument("--yes", action="store_true", help="跳过危险操作的确认（自动化用）")
    args = parser.parse_args()

    database = args.database
    schema_file = Path(args.schema)

    print("=" * 68)
    print("奶國奶龍大學 · 建库（Python + MySQL 版）")
    print("=" * 68)
    print(f"  数据库 : {database}")
    print(f"  结构   : {schema_file}")

    exists = mysql_utils.database_exists(database)

    # ---------- --check：只看现状，不做任何改动 ----------
    if args.check:
        if not exists:
            print(f"\n  库 {database} 不存在，无法检查。请先运行：")
            print("    .\\.venv\\Scripts\\python.exe -m scripts.init_db")
            return 1
        with mysql_utils.connect(database) as conn:
            print(f"  服务   : MySQL {mysql_utils.server_version(conn)}")
            show_state(conn, "当前库内容")
        print("\n" + "=" * 68)
        print("  只读检查完成，未做任何改动")
        print("=" * 68)
        return 0

    # ---------- --recreate：删库重建 ----------
    if args.recreate and exists:
        with mysql_utils.connect(database) as conn:
            show_state(conn, "即将被删除的内容")

        print()
        if not confirm(f"将删除数据库 {database} 及里面的全部成绩数据，重建为空库", args.yes):
            print("  已取消，未做任何改动")
            return 1

        mysql_utils.drop_database(database)
        print(f"\n  已删除数据库 {database}")
        exists = False

    # ---------- 建库 ----------
    if not exists:
        mysql_utils.create_database(database)
        print(f"\n  已创建数据库 {database}（utf8mb4）")

    # ---------- 建表 ----------
    with mysql_utils.connect(database) as conn:
        print(f"  服务   : MySQL {mysql_utils.server_version(conn)}")
        print(f"\n  → 执行 {schema_file.name}")
        try:
            statement_count = mysql_utils.run_sql_file(conn, schema_file)
        except Exception as exc:  # noqa: BLE001
            print(f"\n  建表失败：{type(exc).__name__}: {exc}")
            return 1
        print(f"     已执行 {statement_count} 条语句")

        show_state(conn, "建表后的结构")

        counts = mysql_utils.table_counts(conn)
        if not any(counts.values()):
            print("\n  提示：表已建好但还没有数据。接着运行：")
            print("    .\\.venv\\Scripts\\python.exe -m scripts.seed_db")

    print("\n" + "=" * 68)
    print("  建库完成")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    sys.exit(main())
