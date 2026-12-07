r"""数据库连接：MySQL + SQLAlchemy 异步引擎。

分层和 A:\FastApi1\config\db_conf.py 一样：
    engine          连接池（整个进程共用一个）
    Base            ORM 模型的基类
    AsyncSessionLocal  会话工厂（每个请求开一个会话）
    get_db          FastAPI 依赖：请求开始时开会话，正常结束提交，出错回滚
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from config.settings import get_settings

settings = get_settings()

# 形如 mysql+aiomysql://root:密码@127.0.0.1:3306/nailong?charset=utf8mb4
# +aiomysql 表示用异步驱动；换成 +pymysql 就是同步驱动（脚本里用得到）。
DATABASE_URL = settings.database_url

_engine_options: dict = {
    "echo": settings.db_echo,   # true 时控制台会打印每条 SQL，调 bug 很有用
    "pool_pre_ping": True,      # 借出连接前先 ping 一下，避免用到已断开的连接
}
if settings.app_env == "test":
    # 测试里会反复 asyncio.run() 和 TestClient，每次都换一个事件循环；
    # 连接池里的连接属于上一个循环，复用会报 "Event loop is closed"。
    # 测试环境干脆不池化：用完就关，每个循环拿到的都是新连接。
    _engine_options["poolclass"] = NullPool
else:
    _engine_options.update(
        pool_size=10,           # 常驻连接数
        max_overflow=20,        # 高峰时最多再临时开 20 条
        pool_timeout=30,        # 池满时最多等 30 秒
        pool_recycle=1800,      # 连接用满 30 分钟就换新的（MySQL 默认 8 小时断开）
    )

engine = create_async_engine(DATABASE_URL, **_engine_options)


class Base(DeclarativeBase):
    """所有 ORM 模型都继承它；Base.metadata 里收集了全部表结构。"""


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autocommit=False,           # 手动控制事务（SQLAlchemy 2.0 里这个参数其实已废弃，留着和参考项目一致）
    autoflush=False,            # 查询前不自动 flush，避免意外的 INSERT
    expire_on_commit=False,     # 提交后对象还能读，不用重新查库
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖：每个请求一个会话。

    yield 之前是「请求进来」，之后是「响应完成」：
      - 正常走完 → commit 提交
      - 抛异常   → rollback 回滚，再把异常抛出去交给异常处理器
    所以路由里不用自己写 commit，写一半出错也不会留下半份数据。
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
