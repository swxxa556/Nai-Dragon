"""pytest 公共夹具：把测试固定在一个临时 MySQL 库上，永远不碰真库 nailong。

关键顺序：
1. 先把 DATABASE_URL 指到 nailong_test（环境变量优先于 .env）
2. 再 import app —— 因为 app.config.db_conf 在 import 时就会按 URL 建引擎
3. 建库、灌 schema + seed
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest
from dotenv import dotenv_values
from sqlalchemy.engine import make_url

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# ---------- 1. 在 import app 之前改掉数据库地址 ----------
_env_file = dotenv_values(PROJECT_ROOT / ".env")
_base_url = _env_file.get("DATABASE_URL") or os.environ["DATABASE_URL"]
TEST_DATABASE = os.environ.get("TEST_DATABASE", "nailong_test")
os.environ["DATABASE_URL"] = (
    make_url(_base_url).set(database=TEST_DATABASE).render_as_string(hide_password=False)
)
os.environ["APP_ENV"] = "test"
os.environ["SERVE_PAGES"] = "false"

# ---------- 2. 现在才 import app ----------
from fastapi.testclient import TestClient  # noqa: E402

from config.db_conf import AsyncSessionLocal, engine  # noqa: E402
from config.settings import get_settings  # noqa: E402
from crud import grades as grades_crud  # noqa: E402
from db import mysql_utils  # noqa: E402
from main import create_app  # noqa: E402
from schemas.grades import GradesPayload  # noqa: E402

CLEAR_ORDER = ("scores", "messages", "courses", "students", "classes", "teachers")

# 和前端演示数据一致的期望值，测试里多处要用
STUDENT_AVERAGES = {
    "2024591827": 85.5,
    "2024591828": 89.7,
    "2024591829": 59.3,
    "2024591830": 79.0,
    "2024591831": 69.5,
}
COURSE_AVERAGES = {
    "hug": 73.6,
    "stare": 73.0,
    "phone": 77.0,
    "guitar": 80.5,
    "spa": 79.5,
    "cake": 69.0,
}


def _load_seed() -> None:
    settings = get_settings()
    with mysql_utils.connect(TEST_DATABASE) as conn:
        conn.begin()
        mysql_utils.run_statements(conn, (f"DELETE FROM `{t}`" for t in CLEAR_ORDER))
        mysql_utils.run_sql_file(conn, settings.resolve(settings.seed_sql))
        conn.commit()


@pytest.fixture(scope="session", autouse=True)
def test_database():
    """整个测试会话只建一次库、灌一次数据；结束时删库。"""
    settings = get_settings()
    mysql_utils.drop_database(TEST_DATABASE)
    mysql_utils.create_database(TEST_DATABASE)
    with mysql_utils.connect(TEST_DATABASE) as conn:
        mysql_utils.run_sql_file(conn, settings.resolve(settings.schema_sql))
    _load_seed()

    yield TEST_DATABASE

    # 连接池里可能还留着到 nailong_test 的连接，先关掉再删库
    asyncio.run(engine.dispose())
    mysql_utils.drop_database(TEST_DATABASE)


@pytest.fixture(autouse=True)
def reset_data(test_database):
    """每个测试开始前把数据恢复成 seed 状态，测试之间互不影响。"""
    _load_seed()
    yield


@pytest.fixture
def conn():
    """同步 pymysql 连接（DictCursor），用来直接查库断言。"""
    connection = mysql_utils.connect(TEST_DATABASE)
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def client():
    """FastAPI 测试客户端；with 会触发生命周期（连库、关引擎）。"""
    with TestClient(create_app()) as test_client:
        yield test_client


def run_async(coro):
    """在同步测试里跑一小段异步代码（测试不需要 pytest-asyncio 也能用）。"""
    return asyncio.run(coro)


async def read_payload_async() -> GradesPayload:
    async with AsyncSessionLocal() as session:
        return await grades_crud.read_all(session)


@pytest.fixture
def sample_payload(client) -> dict:
    """API 当前返回的整份数据，PUT 测试直接拿它改。"""
    response = client.get("/grades")
    assert response.status_code == 200
    return response.json()


@pytest.fixture
def payload_model() -> GradesPayload:
    return run_async(read_payload_async())


def minimal_payload() -> dict:
    """最小合法数据：1 个学生、1 门课、1 条备注、0 条留言。"""
    return {
        "updatedAt": "2026-10-12 09:00",
        "courses": [
            {"id": "hug", "name": "抱抱工程学", "teacher": "奶萌导师", "credit": 3}
        ],
        "students": [
            {
                "sid": "2024591827",
                "name": "奶小萌",
                "cls": "萌系 2401",
                "status": "ok",
                "last": "今天 09:12",
                "scores": {"hug": 88.0},
            }
        ],
        "messages": [],
        "notes": {"2024591827:hug": "表现很好"},
    }
