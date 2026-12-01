@echo off
chcp 65001 >nul
title SecureWipe 一键启动
cd /d "%~dp0"

echo ============================================
echo   SecureWipe — 安全擦除与销毁验证工具
echo   一键启动（后端 + 前端）
echo ============================================
echo.

REM ---- 1. 检查 Python ----
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到 Python，请先安装 Python 3.10+ 并加入 PATH。
    pause
    exit /b 1
)

REM ---- 2. 检查/安装后端依赖 ----
echo [1/4] 检查后端依赖...
python -c "import fastapi, uvicorn" >nul 2>&1
if errorlevel 1 (
    echo       首次运行，正在安装后端依赖（约 1 分钟）...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [错误] 依赖安装失败，请检查网络后重试。
        pause
        exit /b 1
    )
)

REM ---- 3. 准备演示数据 ----
echo [2/4] 准备演示数据...
if not exist "samples\manifest.json" (
    echo       生成模拟样本（txt/jpg/docx/zip/csv + 5MB 大文件）...
    python main.py init-samples
) else (
    echo       样本已存在，跳过。
)

REM ---- 4. 启动后端 ----
echo [3/4] 启动后端服务  http://127.0.0.1:8000  ^(API 文档 /docs^)
start "SecureWipe Backend" cmd /k "python main.py serve --port 8000"

REM ---- 5. 启动前端 ----
echo [4/4] 启动前端服务  http://localhost:5173
cd frontend
if not exist "node_modules" (
    echo       首次运行，正在安装前端依赖（约 1 分钟）...
    call npm install
    if errorlevel 1 (
        echo [错误] 前端依赖安装失败，请检查网络后重试。
        pause
        exit /b 1
    )
)
start "SecureWipe Frontend" cmd /k "npm run dev"
cd ..

REM ---- 6. 等待并打开浏览器 ----
echo.
echo [等待] 服务启动中（约 5 秒）...
timeout /t 5 /nobreak >nul
start "" "http://localhost:5173"

echo.
echo ============================================
echo   启动完成！
echo     前端界面   http://localhost:5173
echo     后端 API   http://127.0.0.1:8000/docs
echo.
echo   两个服务窗口各自显示运行日志，
echo   关闭对应窗口即停止该服务。
echo ============================================
echo.
pause
