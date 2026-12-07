"""成绩接口路由：这一层只做「接参数、调 crud、把结果变成响应」，业务逻辑都在 app/crud/grades.py。
    GET  /grades               整份数据 { updatedAt, courses, students, messages, notes }
    PUT  /grades               整份覆盖落库（事务，失败整体回滚）
    GET  /api/students         名单 + 平均分；GET /api/students/{sid} 单个学生 + 逐门课成绩
    GET  /api/courses          课程 + 班级平均；GET /api/messages 留言列表；GET /api/export/report 导出 CSV
/grades 故意不带 /api 前缀：前端代码里写死了这个路径，改了就得连前端一起改。
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from config.db_conf import get_db
from crud import grades as grades_crud
from schemas.grades import (
    ApiError,
    CourseAverageOut,
    GradesPayload,
    MessageItem,
    StudentAverageOut,
    StudentDetailOut,
)

router = APIRouter()


# ============================================================
# 整份数据：前端读写的主通道
# ============================================================


@router.get(
    "/grades",
    summary="读整份成绩数据",
    response_model=GradesPayload,
    responses={200: {"description": "前端认识的完整数据"}},
)
async def read_grades(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """GET /grades —— 返回整份数据。返回值会再被 response_model=GradesPayload 校验一次。
    要用 to_api_dict() 转一道：留言的 createdAt、reply 为空时不能输出 null，而是整个键不出现。
    """
    payload = await grades_crud.read_all(db)
    return grades_crud.to_api_dict(payload)


@router.put(
    "/grades",
    summary="整份覆盖写回",
    response_model=GradesPayload,
    responses={
        200: {"description": "写入成功，返回写入后的最新数据"},
        422: {"description": "数据不合法（分数超范围、学号格式错等）"},
    },
)
async def write_grades(
    payload: GradesPayload,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """PUT /grades —— 整份覆盖写入。关键点：失败必须整体回滚（先删后插，不回滚库就空了）。

    事务边界在 get_db 依赖里：路由正常返回 → commit；抛异常 → rollback。
    所以这里不需要写 commit，也不能自己 catch 掉异常（吃掉异常就变成「删了一半也提交」）。
    数据合法性由 FastAPI 按参数类型自动校验，不合法直接返回 422，进不了函数体。
    """
    result = await grades_crud.write_all(db, payload)
    return grades_crud.to_api_dict(result)


# ============================================================
# 查询类接口
# ============================================================


@router.get(
    "/api/students",
    summary="学生名单 + 平均分",
    response_model=list[StudentAverageOut],
)
async def list_students(db: AsyncSession = Depends(get_db)) -> list[StudentAverageOut]:
    """GET /api/students —— 直接来自视图 v_student_average。"""
    return await grades_crud.list_students(db)


@router.get(
    "/api/students/{sid}",
    summary="单个学生 + 逐门课成绩",
    response_model=StudentDetailOut,
    responses={404: {"model": ApiError, "description": "没有这个学号"}},
)
async def get_student(
    sid: str,
    db: AsyncSession = Depends(get_db),
) -> StudentDetailOut:
    """GET /api/students/{sid}。{sid} 是路径参数，FastAPI 会从 URL 里取出来传进来，不需要手动解析。
    查不到就返回 404（FastAPI 会把 detail 变成 {"detail": "..."}）。
    """
    student = await grades_crud.get_student(db, sid)
    if student is None:
        raise HTTPException(status_code=404, detail="没有这个学号")
    return student


@router.get(
    "/api/courses",
    summary="课程 + 班级平均",
    response_model=list[CourseAverageOut],
)
async def list_courses(db: AsyncSession = Depends(get_db)) -> list[CourseAverageOut]:
    """GET /api/courses —— 直接来自视图 v_course_average。"""
    return await grades_crud.list_courses(db)


@router.get(
    "/api/messages",
    summary="留言列表",
    response_model=list[MessageItem],
)
async def list_messages(db: AsyncSession = Depends(get_db)) -> list[MessageItem]:
    """GET /api/messages —— 形状和 /grades 里的 messages 完全相同。"""
    return await grades_crud.list_messages(db)


# ============================================================
# 导出
# ============================================================


@router.get(
    "/api/export/report",
    summary="导出全校成绩总表 CSV",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}, "description": "CSV 文件"}},
)
async def export_report(db: AsyncSession = Depends(get_db)) -> Response:
    """导出 v_grade_report 为 CSV，作为附件下载。
    先写临时文件再读出发走，最后在 finally 里删掉临时文件（Windows 上被占用的文件删不掉，所以不用 delete=True）。
    下载文件名用英文：中文文件名在 HTTP 头里需要特殊编码，各浏览器处理不一致。
    """
    tmp_path: Path | None = None
    try:
        # delete=False：先关掉文件句柄再写，Windows 上更稳
        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        await grades_crud.export_report_csv(db, tmp_path)
        content = tmp_path.read_bytes()
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="nailong-grade-report.csv"',
        },
    )
