@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================================
echo   PREPARANDO AMBIENTE PYTHON PORTATIL (PTZ-GYRO)
echo ========================================================
echo.

if exist "python\python.exe" (
    echo [OK] Ambiente Python portatil ja existe na pasta python\.
    echo      Atualizando pacotes necessarios...
    "python\python.exe" -m pip install --upgrade fastapi uvicorn websockets cryptography
    echo.
    echo Concluido! Voce ja pode executar o iniciar_ptz.bat.
    pause
    exit /b 0
)

set "PY_URL=https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip"
set "PIP_URL=https://bootstrap.pypa.io/get-pip.py"

echo [1/4] Baixando Python 3.12 Embeddable (64-bit)...
powershell -NoProfile -Command "Invoke-WebRequest -Uri '%PY_URL%' -OutFile 'python_embed.zip'"
if not exist "python_embed.zip" (
    echo [ERRO] Falha ao baixar o Python. Verifique a conexao com a internet.
    pause
    exit /b 1
)

echo [2/4] Extraindo para a pasta python\...
mkdir python
powershell -NoProfile -Command "Expand-Archive -Path 'python_embed.zip' -DestinationPath 'python' -Force"
del /f /q "python_embed.zip"

echo [3/4] Habilitando site-packages e instalando pip...
powershell -NoProfile -Command "(Get-Content 'python\python312._pth') -replace '#import site', 'import site' | Set-Content 'python\python312._pth'"
powershell -NoProfile -Command "Invoke-WebRequest -Uri '%PIP_URL%' -OutFile 'python\get-pip.py'"
"python\python.exe" "python\get-pip.py" --no-warn-script-location
del /f /q "python\get-pip.py"

echo [4/4] Instalando FastAPI, Uvicorn, WebSockets e Cryptography...
"python\python.exe" -m pip install --no-warn-script-location fastapi uvicorn websockets cryptography

echo.
echo ========================================================
echo   AMBIENTE PORTATIL PRONTO!
echo   Agora basta abrir o iniciar_ptz.bat
echo ========================================================
pause
