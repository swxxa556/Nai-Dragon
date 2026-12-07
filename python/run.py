from __future__ import annotations

import argparse
import socket
import subprocess
import sys

import uvicorn

from config.settings import get_settings


def port_is_free(host: str, port: int) -> tuple[bool, str]:
    # 0.0.0.0 要换成空串交给 socket（表示"所有网卡"）
    bind_host = "" if host in ("0.0.0.0", "::") else host

    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        sock.bind((bind_host, port))
        return True, ""
    except OSError as exc:
        return False, str(exc)
    finally:
        sock.close()


def find_port_owner(port: int) -> tuple[int, str] | None:
    """尽力找出占用这个端口的进程，返回 (PID, 进程名)；查不到就返回 None，不能因此让启动失败。"""
    if sys.platform != "win32":
        return None

    try:
        # netstat -ano 输出形如：
        #   TCP    127.0.0.1:8787    0.0.0.0:0    LISTENING    24068
        result = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        pid = None
        for line in (result.stdout or "").splitlines():
            parts = line.split()
            if len(parts) < 5 or parts[0].upper() != "TCP":
                continue
            local = parts[1]
            state = parts[3].upper()
            if state != "LISTENING":
                continue
            # local 形如 127.0.0.1:8787 或 [::]:8787
            if local.rsplit(":", 1)[-1] == str(port):
                pid = parts[4]
                break

        if pid is None:
            return None

        # 用 tasklist 把 PID 换成进程名
        info = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        name = ""
        for line in (info.stdout or "").splitlines():
            line = line.strip()
            if line.startswith('"'):
                # "python.exe","12345","Console","1","123,456 K"
                name = line.split('","')[0].strip('"')
                break
        return (int(pid), name or "未知进程")
    except Exception:  # noqa: BLE001 —— 查不到就查不到，不能因此影响启动
        return None


def report_port_busy(host: str, port: int, error: str) -> None:
    """端口被占用时，打印一段能直接照做的提示（只用 ASCII 符号：Windows 控制台默认 GBK 编码，✔/✗ 这类字符会直接报错）。"""
    print()
    print("=" * 68)
    print(f"  [X] 无法启动：端口 {port} 已被占用")
    print("=" * 68)
    print(f"  监听地址 : {host}:{port}")
    print(f"  系统报错 : {error}")

    owner = find_port_owner(port)
    if owner:
        pid, name = owner
        print()
        print(f"  占用该端口的进程：{name}（PID {pid}）")
        # 8787 是 Node 版 server.mjs 的默认端口，单独提示一下
        if port == 8787:
            print("    提示：8787 也是 Node 版 database/server.mjs 的默认端口，")
            print("          可能是它，或另一个本服务的实例在跑。")

    print()
    print("  三种解决办法（任选一种）：")
    print()
    if owner:
        pid, _ = owner
        print(f"    1) 结束占用进程    Stop-Process -Id {pid} -Force")
        print("                       （或到它的终端窗口按 Ctrl+C）")
    else:
        print(f"    1) 结束占用进程    在任务管理器里找监听 {port} 的进程")
    print()
    print("    2) 换个端口启动    .\\.venv\\Scripts\\python.exe run.py --port 9000")
    print(f"                       （或改 .env 里的 PORT={port + 1}）")
    print()
    print("    3) 确实想再试一次  .\\.venv\\Scripts\\python.exe run.py --force")
    print("                       （跳过这项检查，让 uvicorn 自己报错）")
    print()
    print("=" * 68)


def parse_args() -> argparse.Namespace:
    """命令行参数；默认值全部取自 .env，命令行只是临时覆盖。"""
    settings = get_settings()

    parser = argparse.ArgumentParser(
        description="启动奶國奶龍大學成绩接口服务",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--host", default=settings.host, help="监听地址")
    parser.add_argument("--port", type=int, default=settings.port, help="监听端口")
    parser.add_argument(
        "--reload",
        action="store_true",
        help="改代码自动重启（开发用；会自动监视文件变化，略慢）",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="跳过端口占用检查，直接交给 uvicorn 启动",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    settings = get_settings()

    # ---------- 启动前先确认端口可用 ----------
    # 提前查一下：等 uvicorn 自己报错时输出又乱又难懂，看不出问题在哪。
    if not args.force:
        free, error = port_is_free(args.host, args.port)
        if not free:
            report_port_busy(args.host, args.port, error)
            return 1

    print(f"启动中…… http://{args.host}:{args.port}")
    if args.port == 8787:
        print("提示：8787 也是 Node 版 database/server.mjs 的默认端口，")
        print("      两个服务不要同时启动；想并存请改 .env 里的 PORT。")

    # 传字符串而不是对象：--reload 模式下改代码后才能生效。
    uvicorn.run(
        "main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        # 日志级别取自 .env，默认 info；debug 能看到每个 SQL 请求的细节
        log_level=settings.log_level.lower(),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
