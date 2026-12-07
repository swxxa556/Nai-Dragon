"""统一响应格式：成功/失败都返回 {code, message, data}，和 FastApi1 对齐。"""

from __future__ import annotations

from typing import Any

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse


def success_response(message: str = "success", data: Any = None) -> JSONResponse:
    """成功响应：HTTP 200，body 为 {code:200, message, data}。"""
    return JSONResponse(
        status_code=200,
        content=jsonable_encoder({"code": 200, "message": message, "data": data}),
    )


def error_response(message: str, code: int = 400, data: Any = None) -> JSONResponse:
    """失败响应：HTTP 状态码 = code，body 仍为 {code, message, data}。"""
    return JSONResponse(
        status_code=code,
        content=jsonable_encoder({"code": code, "message": message, "data": data}),
    )
