"""MySQL 同步小工具：建库、执行 .sql 文件、看表结构。

接口本身走异步（aiomysql），但脚本（init_db / seed_db / check_db / export_report）
和测试都是「跑一次就退出」的短命令，用同步驱动 pymysql 更简单，不用到处写 asyncio.run。

连接信息全部从 .env 的 DATABASE_URL 来，不要在脚本里再写一遍口令。
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pymysql
from pymysql.cursors import DictCursor
from sqlalchemy.engine import make_url

from config.settings import get_settings

# 表之间的依赖顺序：被引用的在前，删除/清空时反过来
TRACKED_TABLES = ("teachers", "classes", "courses", "students", "scores", "messages")


def _conn_params() -> dict[str, Any]:
    url = make_url(get_settings().sync_database_url)
    if not url.host or not url.username:
        raise RuntimeError("DATABASE_URL 里缺少主机或用户名，请检查 .env")
    return {
        "host": url.host,
        "port": url.port or 3306,
        "user": url.username,
        "password": url.password or "",
        "charset": "utf8mb4",
    }


def connect(database: str | None = None, *, autocommit: bool = True) -> pymysql.connections.Connection:
    """连 MySQL。database=None 时不选库（用于 CREATE DATABASE）。"""
    params = _conn_params()
    return pymysql.connect(
        **params,
        database=database,
        autocommit=autocommit,
        cursorclass=DictCursor,
    )


def server_version(conn: pymysql.connections.Connection) -> str:
    """返回 MySQL 版本号，脚本启动时打印一下，排查环境问题用。"""
    with conn.cursor() as cur:
        cur.execute("SELECT VERSION() AS v")
        row = cur.fetchone()
    return str(row["v"]) if row else ""


def database_exists(name: str) -> bool:
    """库是否存在（不连库，只查 information_schema）。"""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS n FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s",
            (name,),
        )
        return bool(cur.fetchone()["n"])


def _check_database_name(name: str) -> None:
    """库名会拼进 SQL（标识符不能用 %s 占位），拼之前必须白名单校验，防止注入。"""
    if not name.replace("_", "").isalnum():
        raise ValueError(f"库名不合法：{name}")


def create_database(name: str) -> None:
    """创建空库（utf8mb4，中文和 emoji 都能存）。已存在时不报错。"""
    _check_database_name(name)
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{name}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )


def drop_database(name: str) -> None:
    """删除整个库（init_db --recreate、测试收尾用）。"""
    _check_database_name(name)
    with connect() as conn, conn.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS `{name}`")


def read_sql(path: Path | str) -> str:
    """读 .sql 文件（统一 UTF-8）。"""
    return Path(path).read_text(encoding="utf-8")


def split_sql(script: str) -> list[str]:
    """把一整段 .sql 拆成一条条语句。

    MySQL 驱动一次只能执行一条语句（除非开 multi_statements，不安全），
    所以按分号拆；引号里的分号、注释里的分号都不能当分隔符。

    做法是逐字符扫描，用一个 quote 记住「当前在不在引号里」：
      - 在引号里：原样收集，只有配对的引号能结束（\\ 转义的下一个字符也原样收）；
      - 不在引号里：遇到 -- 或 /* 就整段跳过注释；遇到分号就切出一条语句。
    故意不支持 DELIMITER / 存储过程 —— 本工程的 SQL 里没有。
    """
    statements: list[str] = []
    buffer: list[str] = []
    quote: str | None = None  # 当前所处的引号：' " `，None 表示不在引号里
    i = 0
    length = len(script)

    while i < length:
        char = script[i]

        # ---------- 引号里：只管找配对的结束引号 ----------
        if quote is not None:
            buffer.append(char)
            if char == "\\" and i + 1 < length:  # 转义字符：把下一个字符也收进来
                buffer.append(script[i + 1])
                i += 2
                continue
            if char == quote:
                quote = None
            i += 1
            continue

        # ---------- 引号外 ----------
        if char in ("'", '"', "`"):
            quote = char
            buffer.append(char)
            i += 1
            continue

        # -- 行注释：跳到本行末尾
        if char == "-" and script.startswith("--", i):
            end = script.find("\n", i)
            if end == -1:
                break
            i = end + 1
            continue

        # /* 块注释 */：整段丢掉
        if char == "/" and script.startswith("/*", i):
            end = script.find("*/", i + 2)
            i = length if end == -1 else end + 2
            continue

        # 分号：前面收集到的内容就是一条完整语句
        if char == ";":
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []
            i += 1
            continue

        buffer.append(char)
        i += 1

    # 文件末尾没有分号时，剩下的也是一条语句
    tail = "".join(buffer).strip()
    if tail:
        statements.append(tail)
    return statements


def run_sql_file(conn: pymysql.connections.Connection, path: Path | str) -> int:
    """执行 .sql 文件，返回执行了多少条语句。"""
    statements = split_sql(read_sql(path))
    with conn.cursor() as cur:
        for statement in statements:
            cur.execute(statement)
    return len(statements)


def run_statements(conn: pymysql.connections.Connection, statements: Iterable[str]) -> None:
    """逐条执行 SQL（调用方负责事务：要么全部成功，要么 rollback）。"""
    with conn.cursor() as cur:
        for statement in statements:
            cur.execute(statement)


def table_counts(
    conn: pymysql.connections.Connection, tables: Iterable[str] = TRACKED_TABLES
) -> dict[str, int]:
    """各表行数，脚本打印状态和测试断言用。"""
    counts: dict[str, int] = {}
    with conn.cursor() as cur:
        for table in tables:
            cur.execute(f"SELECT COUNT(*) AS n FROM `{table}`")
            counts[table] = int(cur.fetchone()["n"])
    return counts


def existing_objects(conn: pymysql.connections.Connection) -> dict[str, list[str]]:
    """列出当前库里有哪些表、视图、索引（MySQL 的触发器单独查）。"""
    objects: dict[str, list[str]] = {"table": [], "view": [], "index": [], "trigger": []}
    with conn.cursor() as cur:
        cur.execute(
            "SELECT TABLE_NAME AS name, TABLE_TYPE AS kind "
            "FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() "
            "ORDER BY TABLE_TYPE, TABLE_NAME"
        )
        for row in cur.fetchall():
            kind = "view" if row["kind"] == "VIEW" else "table"
            objects[kind].append(row["name"])

        cur.execute(
            "SELECT DISTINCT INDEX_NAME AS name FROM information_schema.STATISTICS "
            "WHERE TABLE_SCHEMA = DATABASE() AND INDEX_NAME <> 'PRIMARY' ORDER BY INDEX_NAME"
        )
        objects["index"] = [row["name"] for row in cur.fetchall()]

        cur.execute(
            "SELECT TRIGGER_NAME AS name FROM information_schema.TRIGGERS "
            "WHERE TRIGGER_SCHEMA = DATABASE() ORDER BY TRIGGER_NAME"
        )
        objects["trigger"] = [row["name"] for row in cur.fetchall()]
    return objects


def clear_tables(conn: pymysql.connections.Connection) -> None:
    """按外键依赖倒序清空业务表（先删引用方，再删被引用方，顺序错了会撞外键）。"""
    run_statements(conn, (f"DELETE FROM `{table}`" for table in reversed(TRACKED_TABLES)))
