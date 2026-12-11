@echo off
rem ============================================================
rem chaoxing-fanya Windows 部署脚本
rem 用法:
rem   deploy.bat            部署并启动服务（前台运行，Ctrl+C 停止）
rem   deploy.bat --build    强制重新构建前端后再启动
rem   deploy.bat --skip-deps 跳过依赖安装，直接启动
rem ============================================================
setlocal enabledelayedexpansion
set "ROOT=%~dp0.."
pushd "%ROOT%"

set "FORCE_BUILD="
set "SKIP_DEPS="
:parse_args
if "%1"=="--build" ( set "FORCE_BUILD=1" & shift & goto parse_args )
if "%1"=="--skip-deps" ( set "SKIP_DEPS=1" & shift & goto parse_args )
if "%1"=="" goto args_done
echo [错误] 未知参数: %1
goto :fail
:args_done

rem ---------- 1. 定位 Python >= 3.13 ----------
set "PY="
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; exit(0 if sys.version_info >= (3,13) else 1)" >nul 2>&1 && set "PY=.venv\Scripts\python.exe"
)
if not defined PY (
    py -3 -c "import sys; exit(0 if sys.version_info >= (3,13) else 1)" >nul 2>&1 && set "PY=py -3"
)
if not defined PY (
    python -c "import sys; exit(0 if sys.version_info >= (3,13) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo [错误] 未找到 Python 3.13+，请先安装: https://www.python.org/downloads/
    goto :fail
)
for /f "tokens=*" %%v in ('%PY% -c "import sys; print(sys.executable)"') do set "PYEXE=%%v"
echo [1/4] 使用 Python: %PYEXE%

rem ---------- 2. 虚拟环境与依赖 ----------
if not exist ".venv\Scripts\python.exe" (
    echo [2/4] 创建虚拟环境 .venv ...
    %PY% -m venv .venv || goto :fail
) else (
    echo [2/4] 复用已有虚拟环境 .venv
)
set "VPY=.venv\Scripts\python.exe"
if not defined SKIP_DEPS (
    echo [2/4] 安装后端依赖 ...
    "%VPY%" -m pip install --upgrade pip -q || goto :fail
    "%VPY%" -m pip install -r requirements.txt -q || goto :fail
) else (
    echo [2/4] 跳过依赖安装
)

rem ---------- 3. 前端构建 ----------
if exist "web\dist\index.html" if not defined FORCE_BUILD (
    echo [3/4] 使用已有前端产物 web\dist（加 --build 可强制重建）
    goto frontend_done
)
where npm >nul 2>&1 || (
    if exist "web\dist\index.html" (
        echo [警告] 未找到 npm，但 web\dist 已存在，继续使用旧产物
        goto frontend_done
    )
    echo [错误] 未找到 npm 且 web\dist 不存在，无法提供前端页面
    echo        请先安装 Node.js: https://nodejs.org/
    goto :fail
)
echo [3/4] 构建前端 ...
pushd web
if not exist "node_modules" (
    call npm ci || call npm install || goto :fail_restore
) 
call npm run build || goto :fail_restore
popd
:frontend_done

rem ---------- 4. 启动服务 ----------
echo [4/4] 启动服务: http://localhost:5000 （Ctrl+C 停止）
"%VPY%" app.py
popd
exit /b 0

:fail_restore
popd
:fail
popd
echo 部署失败，请查看上方错误信息。
exit /b 1
