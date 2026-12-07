"""数据库自检：检查表结构、数据量、约束和完整性，并核对平均分和前端页面一致。

用法（在 A:\\Student\\python 下执行）：
    .\\.venv\\Scripts\\python.exe -m scripts.check_db

不会动真库：先建一个临时库（nailong_check_tmp_*），把结构和演示数据灌进去，
所有「故意写坏数据」的检查都在临时库上做，跑完自动删掉。
全部通过退出码 0，有失败项退出码 1。
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

# 把工程根目录加进 Python 的模块搜索路径，下面才能 import 到 app 包
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import get_settings  # noqa: E402
from db import mysql_utils  # noqa: E402

# ------------------------------------------------------------------
# 记账：数一数通过几项、失败几项
# ------------------------------------------------------------------

_passed = 0
_failed = 0
_failures: list[str] = []


def check(label: str, actual: object, expected: object) -> None:
    """检查 actual 是否等于 expected：相等记通过，不相等记失败。"""
    global _passed, _failed
    if actual == expected:
        _passed += 1
        print(f"  [OK] {label} = {actual!r}")
    else:
        _failed += 1
        _failures.append(label)
        print(f"  [!!] {label} 期望 {expected!r}，实际 {actual!r}")


def check_true(label: str, actual: object) -> None:
    """只要求「为真」，不需要具体的期望值。"""
    global _passed, _failed
    if actual:
        _passed += 1
        print(f"  [OK] {label} = {actual!r}")
    else:
        _failed += 1
        _failures.append(label)
        print(f"  [!!] {label} 期望为真，实际 {actual!r}")


def expect_raise(label: str, fn, fragment: str = "") -> None:
    """断言 fn() 会抛异常且报错信息里含 fragment：确认数据库约束真的拦住了非法数据。"""
    global _passed, _failed
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 故意捕获所有异常：约束报错的类型不止一种
        message = str(exc)
        if fragment and fragment not in message.upper() and fragment not in message:
            _failed += 1
            _failures.append(label)
            print(f"  [!!] {label}：报错信息里没有「{fragment}」→ {message}")
        else:
            _passed += 1
            first = message.splitlines()[0][:60]
            print(f"  [OK] {label}（数据库拒绝：{first}）")
        return

    _failed += 1
    _failures.append(label)
    print(f"  [!!] {label}：本该被数据库拒绝，却写进去了")


def scalar(conn, sql: str, params: tuple = ()) -> object:
    """执行一条只返回一个值的 SQL，直接返回那个值。"""
    with conn.cursor() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
    return next(iter(row.values())) if row else None


def execute(conn, sql: str, params: tuple = ()) -> None:
    with conn.cursor() as cur:
        cur.execute(sql, params)


# ------------------------------------------------------------------
# 自检主体：真正的检查都在下面
# ------------------------------------------------------------------

# 前端页面算好的每个学生平均分，拿来核对数据库算的是否一致
JS_STUDENT_AVERAGE = {
    "2024591827": 85.5,
    "2024591828": 89.7,
    "2024591829": 59.3,
    "2024591830": 79.0,
    "2024591831": 69.5,
}

# 前端页面算好的每门课的班级平均分
JS_CLASS_AVERAGE = {
    "hug": 73.6,
    "stare": 73.0,
    "phone": 77.0,
    "guitar": 80.5,
    "spa": 79.5,
    "cake": 69.0,
}


def run_checks(conn) -> None:
    """在给定的连接上跑全部检查。"""

    # ============================================================
    print("\n【1】结构与数据量")
    # ============================================================
    for table, expected in (
        ("teachers", 3),
        ("classes", 3),
        ("courses", 6),
        ("students", 5),
        ("scores", 30),
        ("messages", 4),
    ):
        check(f"{table} 行数", scalar(conn, f"SELECT COUNT(*) AS n FROM `{table}`"), expected)

    check(
        "已出分数",
        scalar(conn, "SELECT COUNT(*) AS n FROM scores WHERE score IS NOT NULL"),
        19,
    )
    check(
        "未回复留言",
        scalar(conn, "SELECT COUNT(*) AS n FROM messages WHERE replied = 0"),
        3,
    )

    for view, expected in (
        ("v_student_average", 5),
        ("v_course_average", 6),
        ("v_grade_report", 30),
    ):
        check(f"视图 {view} 行数", scalar(conn, f"SELECT COUNT(*) AS n FROM `{view}`"), expected)

    # schema.mysql.sql 里该有的索引和视图，确认建了
    objects = mysql_utils.existing_objects(conn)
    names = set(objects["table"] + objects["view"] + objects["index"] + objects["trigger"])
    for name in (
        "idx_scores_course",
        "idx_students_class",
        "idx_courses_teacher",
        "idx_messages_replied",
        "uk_teachers_name",
        "uk_teachers_account",
        "uk_classes_name",
        "v_student_average",
        "v_course_average",
        "v_grade_report",
    ):
        check_true(f"存在 {name}", name in names)

    # ============================================================
    print("\n【2】SQL 与前端算法对拍（shared/nailong-data.js）")
    # ============================================================
    # 数据库算出的每个平均分都必须和前端页面显示的一模一样，差一点就算失败
    with conn.cursor() as cur:
        cur.execute("SELECT sid, average FROM v_student_average ORDER BY sid")
        for row in cur.fetchall():
            expected = JS_STUDENT_AVERAGE[row["sid"]]
            actual = float(row["average"]) if row["average"] is not None else None
            check(f"平均分 {row['sid']}", actual, expected)

        cur.execute("SELECT course_id, class_average FROM v_course_average ORDER BY course_id")
        for row in cur.fetchall():
            expected = JS_CLASS_AVERAGE[row["course_id"]]
            actual = (
                float(row["class_average"]) if row["class_average"] is not None else None
            )
            check(f"班级平均 {row['course_id']}", actual, expected)

    # 前端的出分进度：这个学生已经出分的科目数
    check(
        "奶小萌已出分科目数",
        scalar(
            conn,
            "SELECT COUNT(*) AS n FROM scores WHERE sid='2024591827' AND score IS NOT NULL",
        ),
        3,
    )
    check("总学分", scalar(conn, "SELECT SUM(credit) AS n FROM courses"), 14)

    # ============================================================
    print("\n【3】约束与级联是否真的生效")
    # ============================================================
    # 下面故意写非法数据、真删一个学生，试试约束灵不灵；跑在临时库上，不影响真库
    expect_raise(
        "分数写 120 分",
        lambda: execute(
            conn,
            "UPDATE scores SET score = 120 WHERE sid='2024591827' AND course_id='hug'",
        ),
        "CHECK",
    )
    expect_raise(
        "分数写 -5 分",
        lambda: execute(
            conn,
            "UPDATE scores SET score = -5 WHERE sid='2024591827' AND course_id='hug'",
        ),
        "CHECK",
    )
    expect_raise(
        "重复插入同一个学号",
        lambda: execute(
            conn,
            "INSERT INTO students (sid, name) VALUES ('2024591827','重复')",
        ),
        "DUPLICATE",
    )
    expect_raise(
        "学号长度不合法（3 位）",
        lambda: execute(
            conn, "INSERT INTO students (sid, name) VALUES ('123','太短')"
        ),
        "CHECK",
    )
    expect_raise(
        "分数挂到不存在的学号",
        lambda: execute(
            conn,
            "INSERT INTO scores (sid, course_id, score) VALUES ('99999999','hug',90)",
        ),
        "FOREIGN KEY",
    )
    expect_raise(
        "成绩挂到不存在的课程",
        lambda: execute(
            conn,
            "INSERT INTO scores (sid, course_id, score) VALUES ('2024591827','不存在',90)",
        ),
        "FOREIGN KEY",
    )
    expect_raise(
        "导师被课程引用时不能删",
        lambda: execute(conn, "DELETE FROM teachers WHERE id='t-meng'"),
        "FOREIGN KEY",
    )
    expect_raise(
        "状态只能是 ok/warn",
        lambda: execute(
            conn,
            "INSERT INTO students (sid, name, status) VALUES ('2024591999','x','bad')",
        ),
        "CHECK",
    )

    # 级联删除：删掉学生后，他的成绩也应该一起被删掉
    before = scalar(conn, "SELECT COUNT(*) AS n FROM scores WHERE sid='2024591831'")
    check("删学生前他的成绩行数", before, 6)
    execute(conn, "DELETE FROM students WHERE sid='2024591831'")
    after = scalar(conn, "SELECT COUNT(*) AS n FROM scores WHERE sid='2024591831'")
    check("删学生后成绩被级联清掉", after, 0)

    # updated_at：改分后应自动刷新（ON UPDATE CURRENT_TIMESTAMP 代替了原来的触发器）
    # 先等 1.1 秒再改，不然新旧时间落在同一秒内，看不出变化
    stamp_before = scalar(
        conn,
        "SELECT updated_at FROM scores WHERE sid='2024591829' AND course_id='phone'",
    )
    time.sleep(1.1)
    execute(
        conn,
        "UPDATE scores SET score = 77 WHERE sid='2024591829' AND course_id='phone'",
    )
    touched = scalar(
        conn,
        "SELECT updated_at FROM scores WHERE sid='2024591829' AND course_id='phone'",
    )
    check_true(
        "ON UPDATE 把 updated_at 刷成了新时间",
        bool(touched) and touched != stamp_before,
    )
    check(
        "改分后分数确实落库",
        scalar(
            conn,
            "SELECT score FROM scores WHERE sid='2024591829' AND course_id='phone'",
        ),
        77.0,
    )

    # 备注列（前端页面上的「学号:课程」备注就是它）
    execute(
        conn,
        "UPDATE scores SET note = %s WHERE sid='2024591827' AND course_id='hug'",
        ("抱抱手法很稳，继续保持",),
    )
    note = scalar(
        conn,
        "SELECT note FROM scores WHERE sid='2024591827' AND course_id='hug'",
    )
    check("备注可写入并读回", note, "抱抱手法很稳，继续保持")

    # 空备注在接口输出里不该出现（read_all 里只收非空 note）
    execute(
        conn,
        "UPDATE scores SET note = '' WHERE sid='2024591827' AND course_id='hug'",
    )
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS n FROM scores "
            "WHERE sid='2024591827' AND course_id='hug' AND note <> ''"
        )
        non_empty = cur.fetchone()["n"]
    check("空备注不算有备注", non_empty, 0)

    # ============================================================
    print("\n【4】完整性")
    # ============================================================
    # MySQL 用 CHECK TABLE 检查表文件（InnoDB）是否正常
    for table in ("students", "courses", "scores"):
        with conn.cursor() as cur:
            cur.execute(f"CHECK TABLE `{table}`")
            row = cur.fetchone()
        ok = any(str(value).lower() == "ok" for value in row.values())
        check_true(f"CHECK TABLE {table}", ok)

    # 外键在 MySQL 里始终生效，这里确认开关没被关掉
    check("foreign_key_checks 开关", scalar(conn, "SELECT @@foreign_key_checks AS n"), 1)


def main() -> int:
    settings = get_settings()

    parser = argparse.ArgumentParser(
        description="数据库自检（在临时库上运行，不动真实数据库）"
    )
    parser.add_argument(
        "--database",
        default=settings.database_name,
        help="要检查的数据库名（默认取 .env 的 DATABASE_URL 里的库名）",
    )
    parser.add_argument(
        "--schema",
        default=str(settings.resolve(settings.schema_sql)),
        help="建表 SQL（默认取 .env 的 SCHEMA_SQL）",
    )
    parser.add_argument(
        "--seed",
        default=str(settings.resolve(settings.seed_sql)),
        help="演示数据 SQL（默认取 .env 的 SEED_SQL）",
    )
    parser.add_argument(
        "--keep-copy",
        action="store_true",
        help="保留临时库以便排查（默认跑完就删）",
    )
    args = parser.parse_args()

    source = args.database
    if not mysql_utils.database_exists(source):
        print(f"找不到数据库：{source}")
        print("请先确认 .env 里的 DATABASE_URL，或运行：")
        print("    .\\.venv\\Scripts\\python.exe -m scripts.init_db")
        return 1

    print("=" * 68)
    print("奶國奶龍大學 · 数据库自检（Python + MySQL 版）")
    print("=" * 68)
    print(f"  源数据库 : {source}")

    # 记下真库的数据量，跑完再比一次，确认真库没被动过
    with mysql_utils.connect(source) as source_conn:
        source_counts_before = mysql_utils.table_counts(source_conn)
    print(f"  真库行数 : {source_counts_before}")

    # 临时库名带进程号和纳秒，避免两次自检撞名
    tmp_db = f"nailong_check_tmp_{int(time.time() * 1000) % 10**9}"
    print(f"  检查副本 : {tmp_db}")

    exit_code = 0
    try:
        mysql_utils.create_database(tmp_db)
        with mysql_utils.connect(tmp_db) as conn:
            mysql_utils.run_sql_file(conn, args.schema)
            mysql_utils.run_sql_file(conn, args.seed)
            run_checks(conn)
    except Exception as exc:  # noqa: BLE001
        # 脚本自己出错时，打一句清楚的提示，不甩一大堆报错让人猜
        print(f"\n自检中断：{type(exc).__name__}: {exc}")
        exit_code = 1
    finally:
        if args.keep_copy:
            print(f"\n  临时库已保留：{tmp_db}")
        else:
            mysql_utils.drop_database(tmp_db)

        # 确认真库没被动过
        with mysql_utils.connect(source) as source_conn:
            source_counts_after = mysql_utils.table_counts(source_conn)
        unchanged = source_counts_after == source_counts_before
        print("\n" + "=" * 68)
        print(f"  真库数据量未变: {unchanged}")
        print(f"  通过 {_passed} 项 / 失败 {_failed} 项")
        if _failures:
            print("  失败项：")
            for name in _failures:
                print(f"    - {name}")
        if unchanged:
            print("  （自检在临时库上运行）")
        else:
            print("  **警告：真库数据量发生了变化！**")
            exit_code = 1
        print("=" * 68)

    if _failed:
        return 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
