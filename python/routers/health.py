"""健康检查路由：GET /api/health 返回服务状态和数据量统计，启动服务后先访问它确认服务正常。"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from config.db_conf import get_db
from config.settings import get_settings
from crud import grades as grades_crud
from schemas.grades import HealthOut

router = APIRouter()


@router.get(
    "/api/health",
    summary="健康检查（含数据量统计）",
    response_model=HealthOut,
    tags=["health"],
)
async def health(db: AsyncSession = Depends(get_db)) -> HealthOut:
    """报告服务状态与数据量。database 字段只返回库名（如 nailong），不是完整连接串。"""
    return await grades_crud.health(db, get_settings().database_name)
