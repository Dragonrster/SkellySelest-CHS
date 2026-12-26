@echo off
chcp 65001 >nul
title 《骷髅圣徒》Skelly Selest 简体中文补丁 - 安装汉化
cd /d "%~dp0"

set "PY_CMD="
where python >nul 2>nul && set "PY_CMD=python"
if "%PY_CMD%"=="" (
    where py >nul 2>nul && set "PY_CMD=py -3"
)
if "%PY_CMD%"=="" (
    echo [错误] 未检测到 Python 3，请先安装 Python 3.10+ ^(https://www.python.org/downloads/^)
    echo 安装时请勾选 "Add python.exe to PATH"。
    pause
    exit /b 1
)

%PY_CMD% -c "import PIL" >nul 2>nul
if errorlevel 1 (
    echo 正在安装依赖 Pillow ...
    %PY_CMD% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [错误] 依赖安装失败，请手动运行：pip install -r requirements.txt
        pause
        exit /b 1
    )
)

if "%~1"=="" (
    %PY_CMD% apply_patch.py
) else (
    %PY_CMD% apply_patch.py "%~1"
)
pause
