"""CSV 导出的过滤、编码和与视图的一致性。

直接调用 crud.export_report_csv（和接口、脚本共用同一段代码），
在同步测试里用 asyncio.run 跑异步会话。
"""

from __future__ import annotations

import asyncio
import csv
import inspect

from config.db_conf import AsyncSessionLocal
from crud import grades as grades_crud


def export(tmp_path, **filters):
    dest = tmp_path / "report.csv"
    asyncio.run(_export(dest, filters))
    return dest


async def _export(dest, filters):
    async with AsyncSessionLocal() as session:
        await grades_crud.export_report_csv(session, dest, **filters)


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.reader(fh))


def test_export_all(tmp_path):
    rows = read_rows(export(tmp_path))
    assert rows[0] == ["sid", "student", "cls", "course", "teacher", "credit", "score", "rating"]
    assert len(rows) == 31  # 表头 + 5 学生 × 6 课程
    assert len({r[0] for r in rows[1:]}) == 5
    assert len({r[3] for r in rows[1:]}) == 6


def test_filter_by_class(tmp_path):
    rows = read_rows(export(tmp_path, cls="萌系"))
    assert len(rows) == 13  # 2 个学生 × 6 门课 + 表头
    assert {r[1] for r in rows[1:]} == {"奶小萌", "奶小皇"}


def test_filter_by_course(tmp_path):
    rows = read_rows(export(tmp_path, course="抱抱"))
    assert len(rows) == 6  # 5 个学生 + 表头
    assert all("抱抱" in r[3] for r in rows[1:])


def test_filter_by_course_keyword(tmp_path):
    rows = read_rows(export(tmp_path, course="导论"))
    assert len({r[3] for r in rows[1:]}) == 3
    assert len(rows) == 1 + 5 * 3


def test_filter_by_student_name(tmp_path):
    rows = read_rows(export(tmp_path, student="奶小萌"))
    assert len(rows) == 7
    assert {r[0] for r in rows[1:]} == {"2024591827"}


def test_filter_by_sid(tmp_path):
    rows = read_rows(export(tmp_path, student="2024591829"))
    assert {r[1] for r in rows[1:]} == {"奶小蛋"}


def test_filter_unscored(tmp_path):
    rows = read_rows(export(tmp_path, only_unscored=True))
    assert len(rows) == 12
    assert all(r[6] == "" for r in rows[1:])


def test_filter_combination(tmp_path):
    rows = read_rows(export(tmp_path, cls="萌系", course="抱抱"))
    assert len(rows) == 3


def test_no_match_only_header(tmp_path):
    rows = read_rows(export(tmp_path, student="不存在的人"))
    assert rows == [["sid", "student", "cls", "course", "teacher", "credit", "score", "rating"]]


def test_parent_directory_created(tmp_path):
    dest = tmp_path / "deep" / "nested" / "report.csv"
    asyncio.run(_export(dest, {}))
    assert dest.exists()


def test_bom(tmp_path):
    path = export(tmp_path)
    assert path.read_bytes()[:3] == b"\xef\xbb\xbf"


def test_matches_view_rows(tmp_path, conn):
    rows = read_rows(export(tmp_path))
    with conn.cursor() as cur:
        cur.execute(
            "SELECT sid, student, cls, course, teacher, credit, score, rating "
            "FROM v_grade_report ORDER BY sid, course"
        )
        view = cur.fetchall()

    assert len(rows) - 1 == len(view)
    for csv_row, db_row in zip(rows[1:], view, strict=True):
        assert csv_row[0] == str(db_row["sid"])
        assert csv_row[1] == db_row["student"]
        assert csv_row[3] == db_row["course"]
        # 未出分的 score 是空字符串，数据库里是 NULL
        assert csv_row[6] == ("" if db_row["score"] is None else str(float(db_row["score"])))
        assert csv_row[7] == db_row["rating"]


def test_signature_keyword_only():
    params = inspect.signature(grades_crud.export_report_csv).parameters
    names = list(params)
    assert names[0] == "db"
    assert names[1] == "dest"
    for name in names[2:]:
        assert params[name].kind is inspect.Parameter.KEYWORD_ONLY
