@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PY_EXE=python"
if exist "python\python.exe" (
    set "PY_EXE=python\python.exe"
)

if exist "go2rtc.exe" (
    echo Iniciando servidor de video go2rtc...
    start "go2rtc Stream" /min cmd /c "go2rtc.exe -config go2rtc.yaml"
    timeout /t 2 /nobreak >nul
) else (
    echo [AVISO] go2rtc.exe nao encontrado nesta pasta. Coloque o go2rtc.exe aqui para o video funcionar.
)

echo Iniciando servidor de controle PTZ (HTTPS / WebSocket)...
start "Controle PTZ - Servidor" cmd /k "%PY_EXE% server.py"
