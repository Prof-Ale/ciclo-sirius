@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
title Instalador CICLO Sirius 3.2.1

set "CICLO_PYTHON="
for %%P in (
    "%LOCALAPPDATA%\Python\bin\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
) do (
    if not defined CICLO_PYTHON if exist %%~P set "CICLO_PYTHON=%%~P"
)
if not defined CICLO_PYTHON (
    for /f "delims=" %%I in ('where python.exe 2^>nul') do (
        echo %%I | findstr /I /C:"\WindowsApps\" >nul
        if errorlevel 1 if not defined CICLO_PYTHON set "CICLO_PYTHON=%%I"
    )
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
echo.
pause
