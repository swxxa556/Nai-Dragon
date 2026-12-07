"""FastAPI 应用组装：把配置、中间件、路由拼成一个能跑的应用。

启动方式：
    .\\.venv\\Scripts\\python.exe run.py
    .\\.venv\\Scripts\\python.exe -m uvicorn main:app --reload --port 8787
启动后：http://127.0.0.1:8787/docs 交互式接口文档（能点着试）；
        http://127.0.0.1:8787/api/health 健康检查（先看这个）；/grades 是前端用的整份数据。
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy import text


from version import __version__
from config.db_conf import engine
from config.settings import get_settings
from routers import grades, health, pages, users
from utils.exception import register_exception_handlers


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """应用启动和关闭时自动执行的函数。

    启动时连一下数据库（SELECT 1），口令、库名、服务没开之类的问题能第一时间发现；
    关闭时把连接池里的连接都关掉，进程才能干净退出。
    """
    settings = get_settings()

    print("=" * 60)
    print(f"  {settings.app_env} 环境 · v{__version__}")
    print(f"  数据库 : {settings.database_name}（连接串里的库名）")
    print(f"  监听   : http://{settings.host}:{settings.port}")
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        print("  状态   : 连接成功")
    except Exception as exc:  # noqa: BLE001
        # 不在这里崩溃，这样接口文档还能打开；真正查库时会报清楚的错误。
        print(f"  状态   : **连接失败** —— {type(exc).__name__}: {exc}")
        print("           请检查 MySQL 服务是否启动、.env 里的 DATABASE_URL 是否正确")
    print(f"  接口文档: http://{settings.host}:{settings.port}/docs")
    print("=" * 60)

    yield  # 应用在这里运行

    await engine.dispose()


def create_app() -> FastAPI:
    """建一个 FastAPI 应用实例；写成函数是为了测试时能建多个互不干扰的实例。"""
    settings = get_settings()

    app = FastAPI(
        title="奶國奶龍大學 · 成绩接口",
        description=(
            "和 database/server.mjs 接口形状完全一致的 Python + MySQL 实现。\n\n"
            "前端把 shared/nailong-data.js 里的 CONFIG.mode 改成 'api'，"
            "apiBase 填本服务地址，两个页面一行都不用改。"
        ),
        version=__version__,
        lifespan=lifespan,
    )

    # ---------- 跨域设置 ----------
    # 前端页面可能开在别的端口（比如 Live Server 的 8080），
    # 不放行的话浏览器会拦掉请求。允许的来源在 .env 的 CORS_ORIGINS 里配置。
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        # 前端请求带了凭据（cookies），浏览器规定这时不能写 "*"，必须写具体来源。
        allow_credentials=True,
        allow_methods=["GET", "PUT", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    # ---------- 路由 ----------
    # 接口路径要和 Node 版完全一致（/grades 没有 /api 前缀），所以不加统一前缀。
    app.include_router(health.router, tags=["health"])
    app.include_router(grades.router, tags=["grades"])
    app.include_router(users.router)

    # ---------- 异常处理（写法对齐 FastApi1：统一在 utils/exception.py 注册）----------
    register_exception_handlers(app)

    # ---------- 首页 ----------
    # 同一个路径只能有一个路由：开了页面服务时 "/" 让给登录页，
    # 没开时才注册接口清单（纯接口模式，给调试用）。
    if not settings.serve_pages:

        @app.get("/", summary="接口索引", tags=["health"])
        def index() -> dict:
            """根路径显示的接口清单。"""
            return {
                "name": "奶國奶龍大學 · 成绩数据库接口（Python + MySQL 版）",
                "version": __version__,
                "routes": [
                    "GET  /grades",
                    "PUT  /grades",
                    "GET  /api/students",
                    "GET  /api/students/{sid}",
                    "GET  /api/courses",
                    "GET  /api/messages",
                    "GET  /api/health",
                    "GET  /api/export/report",
                    "POST /api/user/register",
                    "POST /api/user/login",
                    "GET  /api/user/info",
                    "PUT  /api/user/update",
                    "GET  /docs",
                ],
            }

    # ---------- 静态页面（SERVE_PAGES=true 时启用）----------
    # 要放在接口路由之后挂载，否则页面会抢走 /shared/ 等接口路径。
    if settings.serve_pages:
        mounted = pages.mount_pages(app)
        if mounted:
            print(f"  页面已挂载（{len(mounted)} 个）：")
            for line in mounted:
                print(f"    {line}")
        else:
            print("  [警告] SERVE_PAGES=true 但没有任何页面目录存在")

    return app


# uvicorn 找的就是这个名字：main:app
app = create_app()
