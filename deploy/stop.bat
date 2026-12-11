@echo off
rem ============================================================
rem chaoxing-fanya 服务终止脚本（Windows）
rem 用法:
rem   stop.bat            终止本项目占用 5000 端口的服务进程
rem   stop.bat 8080       终止占用指定端口的服务进程
rem 只终止命令行中含 app.py 的进程，避免误杀其他程序。
rem ============================================================
setlocal enabledelayedexpansion
set "PORT=5000"
if not "%~1"=="" set "PORT=%~1"

set "FOUND=0"
set "FAILED=0"
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":%PORT% " ^| findstr /i "LISTENING"') do (
    for /f "tokens=*" %%c in ('powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter 'ProcessId=%%p').CommandLine" 2^>nul') do set "CMDLINE=%%c"
    echo !CMDLINE! | findstr /i "app.py" >nul
    if errorlevel 1 (
        echo [跳过] PID %%p 的命令行不含 app.py，疑似其他程序: !CMDLINE!
        set "FAILED=1"
    ) else (
        taskkill /PID %%p /F >nul 2>&1
        if errorlevel 1 (
            echo [失败] PID %%p 无法终止
            set "FAILED=1"
        ) else (
            echo [已终止] PID %%p
        )
    )
    set "FOUND=1"
)
if "%FOUND%"=="0" (
    echo 端口 %PORT% 上没有监听中的服务，无需终止。
    exit /b 0
)
exit /b %FAILED%
