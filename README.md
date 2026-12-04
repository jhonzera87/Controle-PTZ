# Controle-PTZ
controles das câmeras PTZ Sony SGR X120
============================================================
  CONTROLE PTZ SONY SRG-X120 (MSE VIDEO + GAMEPAD BLUETOOTH)
============================================================

Arquivos inclusos neste pacote:
- server.py            -> Servidor FastAPI (VISCA over IP + Proxy MSE WebSocket)
- index.html           -> Interface HUD Blackmagic (Gamepad Bluetooth + Joystick Tela + Foco/Cor/Iris)
- config.json          -> IPs e URLs RTSP (/media/video2) das 3 cameras Sony SRG-X120
- go2rtc.yaml          -> Configuracao automatica de streams do go2rtc
- iniciar_ptz.bat      -> Inicia o go2rtc.exe e o server.py
- preparar_portatil.bat-> Baixa e configura o Python 3.12 portatil com todas as bibliotecas
- atualizar_ptz.bat    -> Empacota os arquivos e reinicia o servidor local apos edicoes

COMO USAR NO PC DA TRANSMISSAO:
1. Extraia todos os arquivos dentro da pasta C:\ptz-gyro (mantenha o arquivo go2rtc.exe que voce ja baixou dentro dessa mesma pasta).
2. Se ainda nao tiver a subpasta python\ criada, de dois cliques em preparar_portatil.bat (precisa de internet apenas nessa primeira vez).
3. De dois cliques em iniciar_ptz.bat.
4. No celular conectado ao Wi-Fi da igreja (com ZeroTier desligado), abra no Hermit:
   https://192.168.0.53:8443