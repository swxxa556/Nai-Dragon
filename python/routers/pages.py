"""页面路由：把现有静态页面挂到同一个端口下（默认关闭，.env 里 SERVE_PAGES=true 才开启）。

挂载方式是「每个顶层目录挂到同名的 URL 前缀」（/html5up-hyperspace/、/login/、/teacher/、/shared/、/next/），
因为页面之间用 ../ 相对路径互相引用，必须保持原有目录层级才能找得到文件。
不能把项目根目录整个挂上去：那样数据库文件和源码就能被任何人直接下载。
注意 /grades 是接口不是页面（接口先注册所以优先命中），学生成绩页要用 /html5up-hyperspace/grades.html 访问。
"""

from __future__ import annotations

from fastapi import APIRouter, FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from config.settings import get_settings

router = APIRouter()


def mount_pages(app: FastAPI) -> list[str]:
    """把各页面目录挂到应用上，返回实际挂载成功的列表。
    目录不存在时打印警告跳过，不让整个服务起不来。
    """
    settings = get_settings()
    mounted: list[str] = []

    for url_prefix, disk_path in settings.site_dirs.items():
        if not disk_path.exists():
            print(f"  [跳过] {url_prefix:24s} 目录不存在：{disk_path}")
            continue

        # html=True：目录请求自动找 index.html（比如 /teacher/ 显示 teacher.html）
        app.mount(
            url_prefix,
            StaticFiles(directory=disk_path, html=True),
            name=f"pages{url_prefix.replace('/', '_')}",
        )
        mounted.append(f"{url_prefix:24s} -> {disk_path}")

    # 根路径跳转到入口页（默认 next.html，可在 .env 里用 HOME_PAGE 改）。
    # 只在实际挂了页面时才注册；没挂页面时根路径留给 main.py 的接口索引，免得跳到 404。
    if mounted:
        home_page = settings.home_page

        @app.get("/", include_in_schema=False)
        def go_home() -> RedirectResponse:
            """访问根路径时跳到入口页。用 307 临时重定向，不用会被浏览器永久缓存的 301。"""
            return RedirectResponse(url=home_page, status_code=307)

    return mounted
