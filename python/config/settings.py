"""应用配置：读取 .env，解析工程内所有路径。

这是整个工程最底层的一块：db、crud、routers 都从这里取配置，
不要在别处硬编码路径、端口或数据库口令。
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

# config/settings.py -> parents[0]=config, [1]=工程根（python/）
BASE_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """全部配置项。字段名小写，对应 .env 里的大写变量（不区分大小写）。"""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",  # .env 里多写的变量不会报错
    )

    # ---------- 服务 ----------
    app_env: str = "dev"
    host: str = "127.0.0.1"
    port: int = 8787
    cors_origins: str = "http://localhost:8787"
    log_level: str = "info"

    # ---------- 数据库 ----------
    # 整条连接串。+aiomysql 是异步驱动（接口里用），+pymysql 是同步驱动（脚本里用）。
    database_url: str = (
        "mysql+aiomysql://root:CHANGE_ME@127.0.0.1:3306/nailong?charset=utf8mb4"
    )
    # 打印每条 SQL（和 FastApi1 的 echo=True 一个作用），调试时在 .env 里改成 true。
    db_echo: bool = False
    # 建库/灌数据的 SQL 文件（MySQL 版；SQLite 版 schema.sql / seed.sql 留作对照）。
    schema_sql: str = "../database/schema.mysql.sql"
    seed_sql: str = "../database/seed.mysql.sql"

    # ---------- 鉴权 / JWT ----------
    # JWT 签名密钥：生产环境务必在 .env 里用强随机串覆盖它。
    jwt_secret_key: str = "nailong-dev-secret-change-me-in-env-please"
    # 签名算法
    jwt_algorithm: str = "HS256"
    # token 有效期（分钟），默认 2 小时
    jwt_expire_minutes: int = 60 * 2

    # ---------- 静态页面 ----------
    # 页面之间用相对路径互相引用（比如 '../shared/nailong-data.js'），
    # 所以这些目录要挂在同一个根下并保留层级；逐个列出，
    # 不把整个项目目录挂上去，免得数据库文件和源码也被访问到。
    site_student_dir: str = "../html5up-hyperspace"
    site_login_dir: str = "../login"
    site_teacher_dir: str = "../teacher"
    site_shared_dir: str = "../shared"
    site_next_dir: str = "../next"

    # 是否把页面挂到本服务上，默认关。开着时一个端口同时提供接口和页面；
    # 关着时用编辑器自带的静态服务器打开页面也正常。
    serve_pages: bool = False

    # 访问根路径 "/" 时跳到哪个页面。默认是入场动画页，播完会自动跳到学生页。
    # 想直接进登录页就改成 /login/login.html，想直接进教师端就改成 /teacher/teacher.html。
    home_page: str = "/next/next.html"

    # ---------- 计算属性 ----------
    def resolve(self, raw: str) -> Path:
        """相对路径按工程根解析，绝对路径原样返回（用工程根而不是启动目录，结果才稳定）。"""
        path = Path(raw)
        return path if path.is_absolute() else (BASE_DIR / path).resolve()

    @property
    def database_name(self) -> str:
        """从连接串里取出库名，健康检查和脚本打印用。"""
        return make_url(self.database_url).database or ""

    @property
    def sync_database_url(self) -> str:
        """把异步驱动换成同步驱动（mysql+pymysql://...），给脚本和测试用。"""
        return make_url(self.database_url).set(drivername="mysql+pymysql").render_as_string(
            hide_password=False
        )

    @property
    def site_dirs(self) -> dict[str, Path]:
        """页面目录：网址前缀 -> 磁盘路径。/grades 先命中同名接口，所以学生页要用 /grades.html 访问。"""
        return {
            "/html5up-hyperspace": self.resolve(self.site_student_dir),
            "/login": self.resolve(self.site_login_dir),
            "/teacher": self.resolve(self.site_teacher_dir),
            "/shared": self.resolve(self.site_shared_dir),
            "/next": self.resolve(self.site_next_dir),
        }

    @property
    def cors_origin_list(self) -> list[str]:
        # 用逗号分隔的字符串而不是列表类型：.env 里写 a,b 这种格式解析更省事。
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def is_dev(self) -> bool:
        return self.app_env.lower() in {"dev", "development", "local"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """全局唯一的配置实例；整个程序只读一次 .env，测试里要换配置就先调 get_settings.cache_clear()。"""
    return Settings()
