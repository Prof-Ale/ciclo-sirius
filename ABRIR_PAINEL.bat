@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
title Painel CICLO Sirius 3.2.1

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

if not defined CICLO_PYTHON (
    echo ERRO: Python 3.10+ nao encontrado. Execute INSTALAR.bat primeiro.
    pause
    exit /b 1
)

echo Iniciando Painel Local do CICLO Sirius 3.2.1 em http://127.0.0.1:8765 ...
"%CICLO_PYTHON%" -m engines.ui_server
pause
