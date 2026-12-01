#!/usr/bin/env python3
"""SecureWipe 一键启动脚本（由 start.bat 调用，也可直接 python start.py）。

负责：依赖检查 → 演示样本准备 → 启动后端/前端（各自独立窗口）→ 打开浏览器。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND_PORT = 8000
FRONTEND_PORT = 5173

CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)


def line(msg: str = "") -> None:
    print(msg, flush=True)


def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> int:
    """前台运行命令并透传输出。"""
    proc = subprocess.run(cmd, cwd=str(cwd or ROOT))
    return proc.returncode


def spawn_window(title: str, argv: list[str], cwd: Path) -> None:
    """在新的控制台窗口中启动长驻服务（argv 列表形式，转义交给系统）。"""
    subprocess.Popen(
        argv,
        cwd=str(cwd),
        creationflags=CREATE_NEW_CONSOLE,
    )


def which(name: str) -> str | None:
    return shutil.which(name)


def main() -> int:
    line("=" * 52)
    line("  SecureWipe 一键启动")
    line("  安全擦除与销毁验证工具")
    line("=" * 52)
    line()

    # ---- 1. Python / 后端依赖 ----
    line("[1/4] 检查后端依赖 ...")
    missing = []
    for mod in ("fastapi", "uvicorn", "pydantic"):
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if missing:
        line(f"      缺少 {', '.join(missing)}，正在安装 requirements.txt（首次约 1 分钟）...")
        if run([sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")]) != 0:
            line("[错误] 后端依赖安装失败，请检查网络后重试。")
            return 1
    else:
        line("      依赖齐全。")

    # ---- 2. 演示样本 ----
    line("[2/4] 准备演示数据 ...")
    if not (ROOT / "samples" / "manifest.json").exists():
        line("      生成模拟样本（txt/jpg/docx/zip/csv + 5MB 大文件）...")
        if run([sys.executable, "main.py", "init-samples"]) != 0:
            line("[错误] 样本生成失败。")
            return 1
    else:
        line("      样本已存在，跳过。")

    # ---- 3. 后端 ----
    line(f"[3/4] 启动后端服务  http://127.0.0.1:{BACKEND_PORT}  (API 文档 /docs)")
    spawn_window(
        "SecureWipe Backend",
        [sys.executable, "main.py", "serve", "--port", str(BACKEND_PORT)],
        ROOT,
    )

    # ---- 4. 前端 ----
    line(f"[4/4] 启动前端服务  http://localhost:{FRONTEND_PORT}")
    if not which("npm"):
        line("[错误] 未找到 npm，请先安装 Node.js（https://nodejs.org）后重试。")
        line("      后端已启动，可单独访问 API 文档。")
        return 1
    fe = ROOT / "frontend"
    if not (fe / "node_modules").exists():
        line("      首次运行，安装前端依赖（约 1 分钟）...")
        if run(["npm", "install"], cwd=fe) != 0:
            line("[错误] 前端依赖安装失败，请检查网络后重试。")
            return 1
    spawn_window("SecureWipe Frontend", [which("npm") or "npm", "run", "dev"], fe)

    # ---- 5. 等待并打开浏览器 ----
    line()
    line("[等待] 服务启动中（约 5 秒）...")
    time.sleep(5)
    url = f"http://localhost:{FRONTEND_PORT}"
    try:
        webbrowser.open(url)
    except Exception:
        pass

    line()
    line("=" * 52)
    line("  启动完成！")
    line(f"    前端界面   {url}")
    line(f"    后端 API   http://127.0.0.1:{BACKEND_PORT}/docs")
    line()
    line("  两个服务窗口各自显示运行日志，")
    line("  关闭对应窗口即停止该服务。")
    line("=" * 52)
    return 0


if __name__ == "__main__":
    # Windows 控制台中文输出
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    sys.exit(main())
