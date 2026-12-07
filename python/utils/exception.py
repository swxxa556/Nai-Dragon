"""全局异常处理：统一注册入口，写法对齐 A:/Python/FastApi1 的 utils/exception.py。

- HTTPException / 参数校验错误：保持 FastAPI 默认 {"detail": ...} 形状与状态码，
  以免破坏 /api/students/{sid} 404 等既有接口契约（tests/test_grades.py 断言 detail）。
- 数据库错误（外键、唯一约束等）：返回 400 + {"error": ...}，
  保持 /grades 接口原有契约（tests/test_grades.py 断言外键失败 400 且整份回滚）。
- 其他未捕获异常：返回 500 + {"error": ...}。
"""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

DEBUG = os.getenv("APP_DEBUG", "1")


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """HTTPException（如 404）：保留原始状态码与 {"detail": ...} 响应体。"""
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """参数校验失败：仍返回 422 与 {"detail": [...]}。"""
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors())})


async def database_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """数据库错误（外键/唯一约束等）：返回 400 和具体原因，保持原接口契约。"""
    return JSONResponse(status_code=400, content={"error": str(exc)})


async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """其他未处理异常：返回 500。"""
    message = str(exc) if DEBUG == "1" else "服务器内部错误"
    return JSONResponse(status_code=500, content={"error": message})


def register_exception_handlers(app: FastAPI) -> None:
    """注册全部异常处理器（FastApi1 同名入口）。"""
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(SQLAlchemyError, database_error_handler)
    app.add_exception_handler(Exception, global_exception_handler)
