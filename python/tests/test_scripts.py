"""命令行脚本测试：init_db / seed_db / export_report / check_db。

每个测试用独立的临时库（nailong_script_test_<随机>），跑完就删，
所以可以放心测「删库重建」「强制覆盖」这类破坏性操作。
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from db import mysql_utils

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def _env_for(database: str) -> dict[str, str]:
    env = os.environ.copy()
    url = make_url(env["DATABASE_URL"]).set(database=database)
    env["DATABASE_URL"] = url.render_as_string(hide_password=False)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def run_script(module: str, *args: str, database: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [PYTHON, "-X", "utf8", "-m", module, *args],
        cwd=PROJECT_ROOT,
        env=_env_for(database),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


@pytest.fixture
def script_db():
    name = f"nailong_script_test_{uuid.uuid4().hex[:8]}"
    yield name
    mysql_utils.drop_database(name)


def counts(database: str) -> dict[str, int]:
    with mysql_utils.connect(database) as conn:
        return mysql_utils.table_counts(conn)


# ---------------------------------------------------------------- init_db


def test_init_db_creates_empty_database(script_db):
    result = run_script("scripts.init_db", "--database", script_db, database=script_db)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "建库完成" in result.stdout
    assert mysql_utils.database_exists(script_db)
    assert counts(script_db) == {
        "teachers": 0,
        "classes": 0,
        "courses": 0,
        "students": 0,
        "scores": 0,
        "messages": 0,
    }
    with mysql_utils.connect(script_db) as conn:
        objects = mysql_utils.existing_objects(conn)
    assert len(objects["view"]) == 3
    assert "trg_scores_touch" not in objects["trigger"]  # MySQL 版不再需要触发器


def test_init_db_check_missing_database(script_db):
    result = run_script("scripts.init_db", "--database", script_db, "--check", database=script_db)
    assert result.returncode == 1
    assert "不存在" in result.stdout


def test_init_db_check_is_readonly(script_db):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    before = counts(script_db)
    result = run_script("scripts.init_db", "--database", script_db, "--check", database=script_db)
    assert result.returncode == 0
    assert "只读检查完成" in result.stdout
    assert counts(script_db) == before


def test_init_db_recreate_requires_confirmation(script_db):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    result = run_script(
        "scripts.init_db", "--database", script_db, "--recreate", database=script_db
    )
    assert result.returncode == 1
    assert "已取消" in result.stdout


def test_init_db_recreate_with_yes(script_db):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    run_script("scripts.seed_db", "--database", script_db, database=script_db)
    assert counts(script_db)["students"] == 5

    result = run_script(
        "scripts.init_db", "--database", script_db, "--recreate", "--yes", database=script_db
    )
    assert result.returncode == 0
    assert "已删除数据库" in result.stdout
    assert counts(script_db)["students"] == 0


# ---------------------------------------------------------------- seed_db


def test_seed_requires_database(script_db):
    result = run_script("scripts.seed_db", "--database", script_db, database=script_db)
    assert result.returncode == 1
    assert "请先建库" in result.stdout


def test_seed_inserts_demo_data(script_db):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    result = run_script("scripts.seed_db", "--database", script_db, database=script_db)
    assert result.returncode == 0, result.stdout + result.stderr
    assert counts(script_db) == {
        "teachers": 3,
        "classes": 3,
        "courses": 6,
        "students": 5,
        "scores": 30,
        "messages": 4,
    }
    assert "平均分与前端一致：5/5 通过" in result.stdout


def test_seed_refuses_to_overwrite_without_force(script_db):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    run_script("scripts.seed_db", "--database", script_db, database=script_db)
    result = run_script("scripts.seed_db", "--database", script_db, database=script_db)
    assert result.returncode == 1
    assert "没有写入" in result.stdout
    assert counts(script_db)["students"] == 5


def test_seed_check_is_readonly(script_db):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    run_script("scripts.seed_db", "--database", script_db, database=script_db)
    before = counts(script_db)
    result = run_script(
        "scripts.seed_db", "--database", script_db, "--check", database=script_db
    )
    assert result.returncode == 0
    assert counts(script_db) == before


def test_seed_force_overwrites(script_db):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    run_script("scripts.seed_db", "--database", script_db, database=script_db)
    result = run_script(
        "scripts.seed_db", "--database", script_db, "--force", database=script_db
    )
    assert result.returncode == 0
    assert "已清空" in result.stdout
    assert counts(script_db)["students"] == 5


# ---------------------------------------------------------------- export_report


def test_export_report_default(script_db, tmp_path):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    run_script("scripts.seed_db", "--database", script_db, database=script_db)
    out_file = tmp_path / "report.csv"

    result = run_script(
        "scripts.export_report",
        "--database",
        script_db,
        "--out",
        str(out_file),
        database=script_db,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "已导出 30 行" in result.stdout
    assert "学生 5 人 · 课程 6 门" in result.stdout
    assert "已出分 19 条 · 未出分 11 条" in result.stdout
    assert "True" in result.stdout  # BOM
    assert out_file.read_bytes().startswith(b"\xef\xbb\xbf")
    assert len(out_file.read_text(encoding="utf-8-sig").splitlines()) == 31


def test_export_report_only_unscored(script_db, tmp_path):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    run_script("scripts.seed_db", "--database", script_db, database=script_db)
    out_file = tmp_path / "unscored.csv"
    result = run_script(
        "scripts.export_report",
        "--database",
        script_db,
        "--out",
        str(out_file),
        "--only-unscored",
        database=script_db,
    )
    assert result.returncode == 0
    assert "已导出 11 行" in result.stdout
    assert len(out_file.read_text(encoding="utf-8-sig").splitlines()) == 12


def test_export_report_missing_database(script_db, tmp_path):
    result = run_script(
        "scripts.export_report",
        "--database",
        script_db,
        "--out",
        str(tmp_path / "x.csv"),
        database=script_db,
    )
    assert result.returncode == 1
    assert "找不到数据库" in result.stdout
    assert "init_db" in result.stdout


def test_export_report_no_match(script_db, tmp_path):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    run_script("scripts.seed_db", "--database", script_db, database=script_db)
    result = run_script(
        "scripts.export_report",
        "--database",
        script_db,
        "--out",
        str(tmp_path / "none.csv"),
        "--student",
        "不存在的人",
        database=script_db,
    )
    assert result.returncode == 0
    assert "没有任何数据" in result.stdout


# ---------------------------------------------------------------- check_db


def test_check_db_all_green(script_db):
    run_script("scripts.init_db", "--database", script_db, database=script_db)
    run_script("scripts.seed_db", "--database", script_db, database=script_db)
    before = counts(script_db)
    result = run_script("scripts.check_db", "--database", script_db, database=script_db)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "失败 0 项" in result.stdout
    assert "真库数据量未变: True" in result.stdout
    assert counts(script_db) == before
