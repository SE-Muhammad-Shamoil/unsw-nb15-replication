"""Minimal Chrome DevTools Protocol client, Python standard library only.

Starts a headless chromium (fixed 1280x720 window, throw-away profile), speaks
websocket by hand (RFC 6455 handshake + framing) and offers the few calls the
demo recorder needs: navigate, evaluate JS, mouse events, screencast frames.

No polling loops: every wait blocks on the socket (select with a deadline).
"""
from __future__ import annotations

import base64
import http.client
import json
import os
import select
import shutil
import socket
import struct
import subprocess
import tempfile
import time

CHROMIUM = "/usr/bin/chromium"
W, H = 1280, 720

# flags keep RAM small (one renderer, no GPU, no extras)
CHROME_FLAGS = [
    "--headless=new",
    "--disable-gpu",
    "--no-sandbox",
    "--disable-dev-shm-usage",
    "--disable-extensions",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-sync",
    "--disable-default-apps",
    "--disable-translate",
    "--no-first-run",
    "--no-default-browser-check",
    "--mute-audio",
    "--hide-scrollbars",
    "--force-device-scale-factor=1",
    "--renderer-process-limit=1",
    "--js-flags=--max-old-space-size=256",
    f"--window-size={W},{H}",
]


class WebSocket:
    def __init__(self, host: str, port: int, path: str):
        self.sock = socket.create_connection((host, port), timeout=20)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("websocket handshake closed")
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise ConnectionError("websocket handshake refused: " + head.decode(errors="replace"))
        self.buf = rest

    # -- framing ---------------------------------------------------------
    def send_text(self, text: str) -> None:
        data = text.encode()
        n = len(data)
        hdr = bytearray([0x81])
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack(">Q", n)
        mask = os.urandom(4)
        hdr += mask
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
        self.sock.sendall(bytes(hdr) + masked)

    def _need(self, n: int, deadline: float | None) -> bytes | None:
        while len(self.buf) < n:
            timeout = None if deadline is None else max(0.0, deadline - time.monotonic())
            if timeout is not None and timeout == 0.0 and not select.select([self.sock], [], [], 0)[0]:
                return None
            r, _, _ = select.select([self.sock], [], [], timeout)
            if not r:
                return None
            chunk = self.sock.recv(1 << 20)
            if not chunk:
                raise ConnectionError("websocket closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv_text(self, deadline: float | None = None) -> str | None:
        """Next complete text message, or None when the deadline passes first."""
        parts: list[bytes] = []
        while True:
            # an incomplete frame is kept in self.buf by peeking, so rebuild on timeout
            saved = self.buf
            h = self._need(2, deadline)
            if h is None:
                self.buf = saved + b"" if False else saved
                return None
            fin = h[0] & 0x80
            op = h[0] & 0x0F
            ln = h[1] & 0x7F
            if ln == 126:
                e = self._need(2, None)
                ln = struct.unpack(">H", e)[0]
            elif ln == 127:
                e = self._need(8, None)
                ln = struct.unpack(">Q", e)[0]
            payload = self._need(ln, None) if ln else b""
            if op == 0x8:
                raise ConnectionError("websocket closed by peer")
            if op == 0x9:  # ping -> pong (masked)
                mask = os.urandom(4)
                self.sock.sendall(bytes([0x8A, 0x80 | len(payload)]) + mask +
                                  bytes(b ^ mask[i & 3] for i, b in enumerate(payload)))
                continue
            if op == 0xA:
                continue
            parts.append(payload)
            if fin:
                return b"".join(parts).decode()

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


class Chrome:
    def __init__(self, port: int = 9333):
        self.port = port
        self.profile = tempfile.mkdtemp(prefix="demo-chrome-")
        cmd = ["nice", "-n", "10", CHROMIUM, *CHROME_FLAGS,
               f"--remote-debugging-port={port}", f"--user-data-dir={self.profile}", "about:blank"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.ws: WebSocket | None = None
        self._id = 0
        self.frame_cb = None
        self.events: list[dict] = []

    # -- connect (blocks on the debug port; retries only while it opens) ---
    def connect(self) -> None:
        last = None
        for _ in range(40):
            try:
                c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
                c.request("GET", "/json/list")
                targets = json.loads(c.getresponse().read())
                pages = [t for t in targets if t.get("type") == "page"]
                if pages:
                    path = "/" + pages[0]["webSocketDebuggerUrl"].split("/", 3)[3]
                    self.ws = WebSocket("127.0.0.1", self.port, path)
                    return
            except (OSError, ValueError) as e:  # port not open yet
                last = e
            select.select([], [], [], 0.25)  # short blocking pause, not a busy loop
        raise RuntimeError(f"cannot reach chromium debug port: {last}")

    # -- protocol --------------------------------------------------------
    def _handle(self, msg: dict) -> None:
        if msg.get("method") == "Page.screencastFrame":
            p = msg["params"]
            self.send_nowait("Page.screencastFrameAck", {"sessionId": p["sessionId"]})
            if self.frame_cb:
                self.frame_cb(base64.b64decode(p["data"]), p["metadata"]["timestamp"])
        else:
            self.events.append(msg)
            if len(self.events) > 200:
                del self.events[:100]

    def send_nowait(self, method: str, params: dict | None = None) -> int:
        self._id += 1
        self.ws.send_text(json.dumps({"id": self._id, "method": method, "params": params or {}}))
        return self._id

    def call(self, method: str, params: dict | None = None, timeout: float = 30.0) -> dict:
        mid = self.send_nowait(method, params)
        deadline = time.monotonic() + timeout
        while True:
            raw = self.ws.recv_text(deadline)
            if raw is None:
                raise TimeoutError(method)
            msg = json.loads(raw)
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})
            self._handle(msg)

    def pump(self, seconds: float) -> None:
        """Wait `seconds` while still receiving (and acknowledging) screencast frames."""
        end = time.monotonic() + seconds
        while True:
            raw = self.ws.recv_text(end)
            if raw is None:
                return
            self._handle(json.loads(raw))

    def pump_until(self, t_end: float) -> None:
        left = t_end - time.monotonic()
        if left > 0:
            self.pump(left)

    # -- conveniences ----------------------------------------------------
    def setup(self) -> None:
        self.call("Page.enable")
        self.call("Runtime.enable")
        self.call("Emulation.setDeviceMetricsOverride",
                  {"width": W, "height": H, "deviceScaleFactor": 1, "mobile": False})

    def navigate(self, url: str, settle: float = 1.2) -> None:
        self.call("Page.navigate", {"url": url})
        self.pump(settle)

    def js(self, expr: str):
        r = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("text", "js error") + " :: " + expr[:120])
        return r["result"].get("value")

    def mouse(self, kind: str, x: float, y: float, button: str = "none", clicks: int = 0) -> None:
        self.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": button,
                                               "buttons": 1 if button == "left" else 0, "clickCount": clicks})

    def start_screencast(self, cb, quality: int = 80) -> None:
        self.frame_cb = cb
        self.call("Page.startScreencast", {"format": "jpeg", "quality": quality,
                                           "maxWidth": W, "maxHeight": H, "everyNthFrame": 1})

    def stop_screencast(self) -> None:
        self.frame_cb = None
        try:
            self.call("Page.stopScreencast")
        except Exception:
            pass

    def quit(self) -> None:
        if self.ws:
            self.ws.close()
        self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.profile, ignore_errors=True)
