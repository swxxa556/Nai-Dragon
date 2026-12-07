"""往 MySQL 里灌入演示数据（执行 seed.mysql.sql）。

用法（在 A:\\Student\\python 下执行）：
    .\\.venv\\Scripts\\python.exe -m scripts.seed_db

默认只在业务数据为空时写入，防止盖掉已录入的成绩；加 --force 才覆盖，--check 只看不动。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import get_settings  # noqa: E402
from db import mysql_utils  # noqa: E402

# seed.mysql.sql 会写这些表
SEEDED_TABLES = ("teachers", "classes", "courses", "students", "scores", "messages")

# 判断「库里是否已有数据」只看这四张业务表。
# 老师和班级是基础资料：清空成绩后它们仍会留着，不算「已有数据」，
# 不然数据清空后就永远灌不进演示数据了。
BUSINESS_TABLES = ("courses", "students", "scores", "messages")

# 清空数据的删除顺序：先删成绩、留言这些引用别人的表，最后删基础表；
# 顺序反了数据库会报外键错误
CLEAR_ORDER = ("scores", "messages", "courses", "students", "classes", "teachers")

# 和前端演示数据一致的期望值（用于灌完后自检）
EXPECTED_AVERAGES = {
    "2024591827": 85.5,
    "2024591828": 89.7,
    "2024591829": 59.3,
    "2024591830": 79.0,
    "2024591831": 69.5,
}


def clear_sql() -> list[str]:
    """生成清空所有表的 SQL 列表。

    --force 时必须先清空：旧老师还被课程引用着，不清空直接灌会被外键拦下。
    """
    return [f"DELETE FROM `{table}`" for table in CLEAR_ORDER]


def main() -> int:
    settings = get_settings()

    parser = argparse.ArgumentParser(description="灌入 seed.mysql.sql 的演示数据（默认只在表为空时写入）")
    parser.add_argument(
        "--database",
        default=settings.database_name,
        help="目标库名（默认取 .env 的 DATABASE_URL 里的库名）",
    )
    parser.add_argument(
        "--seed",
        default=str(settings.resolve(settings.seed_sql)),
        help="演示数据 SQL（默认取 .env 的 SEED_SQL）",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="表里已有数据也强制覆盖（**会覆盖已录的成绩**）",
    )
    parser.add_argument("--check", action="store_true", help="只查看当前数据量，不写入")
    args = parser.parse_args()

    database = args.database
    seed_file = Path(args.seed)

    print("=" * 68)
    print("奶國奶龍大學 · 灌入演示数据（Python + MySQL 版）")
    print("=" * 68)
    print(f"  数据库 : {database}")
    print(f"  数据   : {seed_file}")

    if not mysql_utils.database_exists(database):
        print(f"\n  库 {database} 不存在。请先建库：")
        print("    .\\.venv\\Scripts\\python.exe -m scripts.init_db")
        return 1

    with mysql_utils.connect(database) as conn:
        before = mysql_utils.table_counts(conn, SEEDED_TABLES)
        print(f"\n  写入前：{before}")

        # 只看业务数据判断库里有没有内容（原因见 BUSINESS_TABLES 上面的注释）
        business = {t: before.get(t, 0) for t in BUSINESS_TABLES}
        any_business_data = any(business.values())
        leftovers = {
            t: before.get(t, 0) for t in ("teachers", "classes") if before.get(t, 0)
        }

        if args.check:
            print("\n  只读检查完成，未写入任何数据")
            print("=" * 68)
            return 0

        # 关键判断：库里已有数据且没加 --force，就停下不写
        if any_business_data and not args.force:
            print(f"\n  库里有成绩数据（{business}），为避免覆盖已录的成绩，**没有写入**。")
            print("  如果确实要用演示数据覆盖它们，请加 --force：")
            print("    .\\.venv\\Scripts\\python.exe -m scripts.seed_db --force")
            print("\n  或者先删库重建：")
            print("    .\\.venv\\Scripts\\python.exe -m scripts.init_db --recreate")
            return 1

        # 只剩老师、班级这类基础资料时，说明业务数据是空的，可以直接灌
        if leftovers and not any_business_data:
            print(f"  注意到基础资料残留：{leftovers}")
            print("  但业务数据是空的，可以直接灌入演示数据")

        if any_business_data and args.force:
            print("  已指定 --force：将覆盖已有数据")

        # ---------- 写入：清空（如有）和灌入包在一个事务里 ----------
        # 中途失败就整体撤销，不会留下删了一半的空库。
        print("\n  → 写入数据")
        statements: list[str] = []
        if any_business_data and args.force:
            statements += clear_sql()
        seed_statements = mysql_utils.split_sql(mysql_utils.read_sql(seed_file))
        statements += seed_statements

        try:
            conn.begin()
            mysql_utils.run_statements(conn, statements)
            conn.commit()
        except Exception as exc:  # noqa: BLE001
            try:
                conn.rollback()
                rolled_back = True
            except Exception:  # noqa: BLE001
                rolled_back = False
            print(f"\n  写入失败：{type(exc).__name__}: {exc}")
            if rolled_back:
                print("  已回滚，库里的数据保持原样")
            else:
                print("  **回滚失败**，库可能处于中间状态，建议用 init_db --recreate 重建")
            return 1

        if any_business_data and args.force:
            print(f"     已清空 {len(CLEAR_ORDER)} 张表并重新灌入")
        print(f"     已执行 seed.mysql.sql（{len(seed_statements)} 条语句）")

        after = mysql_utils.table_counts(conn, SEEDED_TABLES)
        print(f"\n  写入后：{after}")

        # ---------- 用数据库自己的视图再验一遍 ----------
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM v_student_average")
            student_count = int(cur.fetchone()["n"])
            cur.execute("SELECT COUNT(*) AS n FROM v_course_average")
            course_count = int(cur.fetchone()["n"])
            cur.execute("SELECT COUNT(*) AS n FROM messages")
            message_count = int(cur.fetchone()["n"])
            cur.execute("SELECT COUNT(*) AS n FROM scores WHERE score IS NOT NULL")
            scored = int(cur.fetchone()["n"])
            cur.execute("SELECT COUNT(*) AS n FROM scores WHERE score IS NULL")
            unscored = int(cur.fetchone()["n"])

            cur.execute("SELECT sid, average FROM v_student_average")
            averages = {row["sid"]: None if row["average"] is None else float(row["average"]) for row in cur.fetchall()}

        print(
            f"\n  视图读回：学生 {student_count} / 课程 {course_count} / 留言 {message_count}"
        )
        print(f"  成绩：已出分 {scored} / 未出分 {unscored}")

        if student_count != 5 or course_count != 6:
            print("  **读回的数量不对**，seed.mysql.sql 可能和 schema 不匹配")
            return 1

        if averages != EXPECTED_AVERAGES:
            print(f"  **平均分对不上**：{averages}")
            print(f"     期望：{EXPECTED_AVERAGES}")
            return 1
        print("  平均分与前端一致：5/5 通过")

    print("\n" + "=" * 68)
    print("  完成")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    sys.exit(main())
