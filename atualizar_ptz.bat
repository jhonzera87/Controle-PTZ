@echo off
chcp 65001 >nul
cd /d "%~dp0"

:: =====================================================================
:: OPCIONAL: Para extrair e atualizar automaticamente uma pasta na rede
:: (ex: \\PC-TRANSMISSAO\ptz-gyro) ou pasta sincronizada do Google Drive,
:: preencha o caminho entre as aspas abaixo:
set "DESTINO_EXTRA="
:: =====================================================================

echo [1/3] Empacotando arquivos essenciais em ptz-gyro.zip...
if exist "ptz-gyro.zip" del /f /q "ptz-gyro.zip"

powershell -NoProfile -Command ^
  "$arquivos = @('server.py','index.html','config.json','go2rtc.exe','go2rtc.yaml','iniciar_ptz.bat','preparar_portatil.bat') | Where-Object { Test-Path $_ };" ^
  "Compress-Archive -Path $arquivos -DestinationPath 'ptz-gyro.zip' -Force"

if exist "ptz-gyro.zip" (
    echo       OK: ptz-gyro.zip gerado com preparar_portatil.bat incluso.
) else (
    echo       ERRO: Nao foi possivel criar o ptz-gyro.zip.
    pause
    exit /b 1
)

if not "%DESTINO_EXTRA%"=="" (
    echo [2/3] Atualizando pasta remota: "%DESTINO_EXTRA%"...
    if not exist "%DESTINO_EXTRA%" mkdir "%DESTINO_EXTRA%"
    powershell -NoProfile -Command ^
      "Expand-Archive -Path 'ptz-gyro.zip' -DestinationPath '%DESTINO_EXTRA%' -Force"
    echo       OK: Arquivos atualizados no destino remoto.
) else (
    echo [2/3] Destino extra vazio ^(apenas pacote local gerado^).
)

echo [3/3] Reiniciando servidor PTZ local para aplicar as edicoes...
taskkill /F /IM go2rtc.exe >nul 2>&1
powershell -NoProfile -Command ^
  "Get-CimInstance Win32_Process -Filter \"Name LIKE 'python%%.exe'\" | Where-Object { $_.CommandLine -like '*server.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1

timeout /t 1 /nobreak >nul
start "" "%~dp0iniciar_ptz.bat"

echo.
echo Concluido! Servidor reiniciado e ptz-gyro.zip pronto para envio.
timeout /t 3 >nul
