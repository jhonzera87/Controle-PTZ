import asyncio
import datetime
import ipaddress
import json
import socket
import struct
import urllib.error
import urllib.request
from pathlib import Path

import uvicorn
import websockets
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, Response

GO2RTC_HTTP = "http://127.0.0.1:1984"
GO2RTC_WS = "ws://127.0.0.1:1984"
BASE_DIR = Path(__file__).parent

CONFIG_FILE = BASE_DIR / "config.json"
CONFIG = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
CAMERAS = {
    cam_id: {"name": cfg["name"], "ip": cfg["ip"], "port": cfg["visca_port"]}
    for cam_id, cfg in CONFIG["cameras"].items()
}


def sync_go2rtc_config() -> None:
    lines = ["api:", '  listen: "127.0.0.1:1984"', "", "streams:"]
    for cam_id, cfg in CONFIG["cameras"].items():
        lines.append(f'  {cam_id}: {cfg["rtsp"]}')
    (BASE_DIR / "go2rtc.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


sync_go2rtc_config()


def ensure_self_signed_cert(cert_path: Path, key_path: Path) -> None:
    if cert_path.exists() and key_path.exists():
        return

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "PTZ-Gyro-Local"),
    ])

    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=3650))
        .add_extension(
            x509.SubjectAlternativeName([
                x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")),
            ]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )

    key_path.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


class SonyViscaController:
    """Controlador VISCA over IP (UDP porta 52381) para Sony SRG-X120."""

    def __init__(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.seq = {cam_id: 1 for cam_id in CAMERAS}
        self.last_state = {cam_id: None for cam_id in CAMERAS}

    def _send_packet(self, cam_id: str, payload_type: int, payload: bytes) -> None:
        cam = CAMERAS.get(cam_id)
        if not cam:
            return
        seq_num = self.seq[cam_id]
        header = struct.pack(">HHI", payload_type, len(payload), seq_num)
        self.sock.sendto(header + payload, (cam["ip"], cam["port"]))
        self.seq[cam_id] = (seq_num + 1) & 0xFFFFFFFF

    def reset_sequence(self, cam_id: str) -> None:
        self.seq[cam_id] = 1
        self._send_packet(cam_id, 0x0200, bytes([0x01]))
        self.last_state[cam_id] = None

    def pan_tilt(self, cam_id: str, pan_speed: int, tilt_speed: int, pan_dir: int, tilt_dir: int) -> None:
        state = ("move", pan_speed, tilt_speed, pan_dir, tilt_dir)
        if self.last_state.get(cam_id) == state:
            return
        self.last_state[cam_id] = state

        vv = max(1, min(0x18, pan_speed))
        ww = max(1, min(0x14, tilt_speed))
        cmd = bytes([0x81, 0x01, 0x06, 0x01, vv, ww, pan_dir, tilt_dir, 0xFF])
        self._send_packet(cam_id, 0x0100, cmd)

    def stop(self, cam_id: str) -> None:
        self.pan_tilt(cam_id, 1, 1, 3, 3)

    def home(self, cam_id: str) -> None:
        self.last_state[cam_id] = None
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x06, 0x04, 0xFF]))

    def zoom(self, cam_id: str, direction: str, speed: int = 3) -> None:
        spd = max(0, min(7, speed))
        state = ("zoom", direction, spd)
        if self.last_state.get(cam_id) == state:
            return
        self.last_state[cam_id] = state

        if direction == "in":
            cmd = bytes([0x81, 0x01, 0x04, 0x07, 0x20 | spd, 0xFF])
        elif direction == "out":
            cmd = bytes([0x81, 0x01, 0x04, 0x07, 0x30 | spd, 0xFF])
        else:
            cmd = bytes([0x81, 0x01, 0x04, 0x07, 0x00, 0xFF])
        self._send_packet(cam_id, 0x0100, cmd)

    def focus_mode(self, cam_id: str, mode: str) -> None:
        if mode == "auto":
            cmd = bytes([0x81, 0x01, 0x04, 0x38, 0x02, 0xFF])
        elif mode == "manual":
            cmd = bytes([0x81, 0x01, 0x04, 0x38, 0x03, 0xFF])
        elif mode == "one_push":
            cmd = bytes([0x81, 0x01, 0x04, 0x18, 0x01, 0xFF])
        else:
            return
        self._send_packet(cam_id, 0x0100, cmd)

    def focus_drive(self, cam_id: str, direction: str, speed: int = 2) -> None:
        spd = max(0, min(7, speed))
        if direction == "far":
            cmd = bytes([0x81, 0x01, 0x04, 0x08, 0x20 | spd, 0xFF])
        elif direction == "near":
            cmd = bytes([0x81, 0x01, 0x04, 0x08, 0x30 | spd, 0xFF])
        else:
            cmd = bytes([0x81, 0x01, 0x04, 0x08, 0x00, 0xFF])
        self._send_packet(cam_id, 0x0100, cmd)

    def exposure_mode(self, cam_id: str, mode: str) -> None:
        if mode == "auto":
            self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x39, 0x00, 0xFF]))
        elif mode == "manual":
            self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x39, 0x03, 0xFF]))

    def set_iris(self, cam_id: str, code: int) -> None:
        val = max(0x00, min(0x11, code))
        p = (val >> 4) & 0x0F
        q = val & 0x0F
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x39, 0x03, 0xFF]))
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x4B, 0x00, 0x00, p, q, 0xFF]))

    def set_gain(self, cam_id: str, level: int) -> None:
        lvl = max(0x01, min(0x0C, level))
        p = (lvl >> 4) & 0x0F
        q = lvl & 0x0F
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x39, 0x03, 0xFF]))
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x4C, 0x00, 0x00, p, q, 0xFF]))

    def reset_exposure(self, cam_id: str) -> None:
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x0B, 0x00, 0xFF]))
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x0C, 0x00, 0xFF]))

    def wb_mode(self, cam_id: str, mode: str) -> None:
        if mode == "auto":
            self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x35, 0x00, 0xFF]))
        elif mode == "manual":
            self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x35, 0x05, 0xFF]))
        elif mode == "one_push":
            self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x35, 0x03, 0xFF]))
            self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x10, 0x05, 0xFF]))

    def set_rgb_gain(self, cam_id: str, channel: str, value: int) -> None:
        val = max(0, min(255, value))
        p = (val >> 4) & 0x0F
        q = val & 0x0F
        code = 0x43 if channel == "r" else 0x44
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x35, 0x05, 0xFF]))
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, code, 0x00, 0x00, p, q, 0xFF]))

    def reset_rgb_gain(self, cam_id: str) -> None:
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x03, 0x00, 0xFF]))
        self._send_packet(cam_id, 0x0100, bytes([0x81, 0x01, 0x04, 0x04, 0x00, 0xFF]))


app = FastAPI()
visca = SonyViscaController()


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return (BASE_DIR / "index.html").read_text(encoding="utf-8")


@app.post("/api/webrtc")
async def webrtc_proxy(src: str, request: Request) -> Response:
    sdp_offer = await request.body()
    req = urllib.request.Request(
        f"{GO2RTC_HTTP}/api/webrtc?src={src}",
        data=sdp_offer,
        headers={"Content-Type": "application/sdp"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            answer_sdp = resp.read()
            return Response(content=answer_sdp, status_code=resp.status, media_type="application/sdp")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        return Response(content=detail, status_code=exc.code)
    except Exception as exc:
        return Response(content=str(exc), status_code=502)


@app.websocket("/ws/video")
async def video_mse_proxy(websocket: WebSocket, src: str = "cam1") -> None:
    """Proxy WebSocket bidirecional para streaming MSE (MP4 fragmentado) via go2rtc."""
    await websocket.accept()
    target_url = f"{GO2RTC_WS}/api/ws?src={src}"
    try:
        async with websockets.connect(target_url, max_size=None) as upstream:
            async def client_to_go2rtc() -> None:
                try:
                    while True:
                        msg = await websocket.receive()
                        if msg["type"] == "websocket.disconnect":
                            break
                        if msg.get("text") is not None:
                            await upstream.send(msg["text"])
                        elif msg.get("bytes") is not None:
                            await upstream.send(msg["bytes"])
                except Exception:
                    pass

            async def go2rtc_to_client() -> None:
                try:
                    async for data in upstream:
                        if isinstance(data, bytes):
                            await websocket.send_bytes(data)
                        else:
                            await websocket.send_text(data)
                except Exception:
                    pass

            done, pending = await asyncio.wait(
                [asyncio.create_task(client_to_go2rtc()), asyncio.create_task(go2rtc_to_client())],
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
    except Exception as exc:
        print(f"[MSE {src}] Falha ao conectar no go2rtc: {exc}")
    finally:
        try:
            await websocket.close()
        except Exception:
            pass


@app.websocket("/ws")
async def ptz_websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    active_cam = "cam1"
    visca.reset_sequence(active_cam)

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            if msg_type == "select_cam":
                visca.stop(active_cam)
                active_cam = data.get("cam", "cam1")
                visca.reset_sequence(active_cam)

            elif msg_type == "move":
                visca.pan_tilt(
                    active_cam,
                    int(data.get("pan_speed", 1)),
                    int(data.get("tilt_speed", 1)),
                    int(data.get("pan_dir", 3)),
                    int(data.get("tilt_dir", 3)),
                )

            elif msg_type == "stop":
                visca.stop(active_cam)

            elif msg_type == "home":
                visca.home(active_cam)

            elif msg_type == "zoom":
                visca.zoom(active_cam, data.get("dir", "stop"), int(data.get("speed", 3)))

            elif msg_type == "focus_mode":
                visca.focus_mode(active_cam, data.get("mode", "auto"))

            elif msg_type == "focus_drive":
                visca.focus_drive(active_cam, data.get("dir", "stop"), int(data.get("speed", 2)))

            elif msg_type == "exposure_mode":
                visca.exposure_mode(active_cam, data.get("mode", "auto"))

            elif msg_type == "iris":
                visca.set_iris(active_cam, int(data.get("code", 0x0D)))

            elif msg_type == "gain":
                visca.set_gain(active_cam, int(data.get("level", 1)))

            elif msg_type == "exposure_reset":
                visca.reset_exposure(active_cam)

            elif msg_type == "wb_mode":
                visca.wb_mode(active_cam, data.get("mode", "auto"))

            elif msg_type == "rgb_gain":
                visca.set_rgb_gain(active_cam, data.get("channel", "r"), int(data.get("value", 128)))

            elif msg_type == "rgb_reset":
                visca.reset_rgb_gain(active_cam)

    except WebSocketDisconnect:
        visca.stop(active_cam)


if __name__ == "__main__":
    cert_file = BASE_DIR / "cert.pem"
    key_file = BASE_DIR / "key.pem"
    ensure_self_signed_cert(cert_file, key_file)

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(CONFIG.get("server_port", 8443)),
        ssl_certfile=str(cert_file),
        ssl_keyfile=str(key_file),
    )
