@echo off
chcp 65001 >nul
title Atualizador CICLO Sirius 3.2.1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0atualizar.ps1"
echo.
pause
