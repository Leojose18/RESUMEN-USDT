@echo off
chcp 65001 >nul
title RECONCILIADOR USDT BINANCE
echo ==========================================================
echo   RECONCILIADOR USDT BINANCE (FastAPI + Binance API)
echo ==========================================================

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python no esta instalado o no esta en el PATH de Windows.
    echo Descargalo desde https://www.python.org/downloads/ marcando "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creando entorno virtual .venv...
    python -m venv .venv
)

echo [2/3] Verificando e instalando dependencias...
".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt

echo [3/3] Iniciando RECONCILIADOR USDT BINANCE y abriendo navegador...
start "" cmd /c "timeout /t 2 >nul & start http://127.0.0.1:8000"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
