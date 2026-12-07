"""导出成绩表：把成绩总表导成 CSV 文件，Excel 能直接打开。

用法（在 A:\\Student\\python 下执行）：
    .\\.venv\\Scripts\\python.exe -m scripts.export_report

默认导出到 data/grade-report.csv，可用 --course、--cls、--student 等参数筛选范围。
数据库连接信息来自 .env 的 DATABASE_URL，--database 可以临时换成别的库（比如测试库）。
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

from config.settings import get_settings  # noqa: E402
from crud import grades as grades_crud  # noqa: E402
from db import mysql_utils  # noqa: E402

# 默认输出到工程根的 data/（.gitignore 已忽略该目录下的 *.csv）
DEFAULT_OUT = "data/grade-report.csv"


async def export(database: str, out_file: Path, **filters) -> None:
    """用一个临时引擎连指定库导出；导出完就把引擎关掉，不影响接口那边的连接池。"""
    settings = get_settings()
    url = make_url(settings.database_url).set(database=database)
    engine = create_async_engine(url, pool_pre_ping=True)
    try:
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        async with session_factory() as session:
            await grades_crud.export_report_csv(session, out_file, **filters)
    finally:
        await engine.dispose()


def main() -> int:
    settings = get_settings()

    parser = argparse.ArgumentParser(
        description="导出全校成绩总表为 CSV（Excel 可直接打开，中文不乱码）"
    )
    parser.add_argument(
        "--database",
        default=settings.database_name,
        help="数据库名（默认取 .env 的 DATABASE_URL 里的库名）",
    )
    parser.add_argument(
        "--out",
        default=DEFAULT_OUT,
        help=f"输出文件（相对工程根，默认 {DEFAULT_OUT}）",
    )
    parser.add_argument("--course", help="只导出课程名含此关键词的（如「抱抱」）")
    parser.add_argument("--cls", help="只导出班级名含此关键词的（如「萌系」）")
    parser.add_argument("--student", help="只导出该学生（姓名或学号，可部分匹配）")
    parser.add_argument(
        "--only-unscored",
        action="store_true",
        help="只导出未出分的（催交成绩时用）",
    )
    args = parser.parse_args()

    database = args.database
    # --out 是相对路径时按工程根解析（和 .env 里其他路径的规则一致）
    out_file = settings.resolve(args.out)

    print("=" * 68)
    print("奶國奶龍大學 · 导出成绩表（Python + MySQL 版）")
    print("=" * 68)
    print(f"  数据库 : {database}")
    print(f"  输出   : {out_file}")

    filters = {
        "课程": args.course,
        "班级": args.cls,
        "学生": args.student,
        "只含未出分": args.only_unscored or None,
    }
    active = {k: v for k, v in filters.items() if v}
    print(f"  筛选   : {active if active else '（无，导出全部）'}")

    if not mysql_utils.database_exists(database):
        print(f"\n  找不到数据库：{database}")
        print("  请先确认 .env 里的 DATABASE_URL，或运行：")
        print("    .\\.venv\\Scripts\\python.exe -m scripts.init_db")
        return 1

    try:
        asyncio.run(
            export(
                database,
                out_file,
                course=args.course,
                cls=args.cls,
                student=args.student,
                only_unscored=args.only_unscored,
            )
        )
    except Exception as exc:  # noqa: BLE001
        print(f"\n  导出失败：{type(exc).__name__}: {exc}")
        return 1

    # ---------- 报告结果 ----------
    if not out_file.exists():
        print("\n  导出失败：文件没有生成")
        return 1

    size = out_file.stat().st_size
    # 用 csv 模块读回来统计（课程名里可能有逗号，不能自己按逗号切）
    with out_file.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))

    header, data = rows[0], rows[1:]
    print(f"\n  已导出 {len(data)} 行（+1 行表头），{size} 字节")
    print(f"  列：{', '.join(header)}")

    # 简单统计，让人一眼看出导出的是不是想要的东西
    if data:
        scored = [r for r in data if r[6] != ""]
        unscored = [r for r in data if r[6] == ""]
        students = len({r[0] for r in data})
        courses = len({r[3] for r in data})
        print(f"  学生 {students} 人 · 课程 {courses} 门")
        print(f"  已出分 {len(scored)} 条 · 未出分 {len(unscored)} 条")

        ratings: dict[str, int] = {}
        for r in data:
            ratings[r[7]] = ratings.get(r[7], 0) + 1
        print("  评级分布：" + "  ".join(
            f"{k}={v}" for k, v in sorted(ratings.items(), key=lambda x: -x[1])
        ))

        # 抽样前两行，确认内容不是空的
        print("\n  前两行样例：")
        for r in data[:2]:
            print(f"    {r[0]} | {r[1]} | {r[3]} | {r[6] or '（未出分）'} | {r[7]}")
    else:
        print("  **没有任何数据** —— 筛选条件可能太严，或库里没数据")

    # 检查 BOM（文件开头的小标记，有它 Excel 打开中文才不乱码）
    with out_file.open("rb") as fh:
        has_bom = fh.read(3) == b"\xef\xbb\xbf"
    print(f"\n  带 BOM（Excel 不乱码）: {has_bom}")

    print("\n" + "=" * 68)
    print(f"  完成：{out_file}")
    print("  （双击就能用 Excel 打开）")
    print("=" * 68)
    return 0


if __name__ == "__main__":
    sys.exit(main())
