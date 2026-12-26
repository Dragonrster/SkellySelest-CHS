@echo off
chcp 65001 >nul
title 《骷髅圣徒》Skelly Selest 简体中文补丁 - 还原原版
cd /d "%~dp0"

set "PY_CMD="
where python >nul 2>nul && set "PY_CMD=python"
if "%PY_CMD%"=="" (
    where py >nul 2>nul && set "PY_CMD=py -3"
)
if "%PY_CMD%"=="" (
    echo [错误] 未检测到 Python 3，也可在 Steam 中验证游戏文件完整性以还原原版。
    pause
    exit /b 1
)

if "%~1"=="" (
    %PY_CMD% apply_patch.py --restore
) else (
    %PY_CMD% apply_patch.py --restore "%~1"
)
pause
