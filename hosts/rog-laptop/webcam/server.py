#!/usr/bin/env python3
"""Loopback-only webcam backend. Access control belongs to Tailscale Serve."""

import argparse
import ipaddress
import json
import math
import os
import re
import signal
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


class State:
    def __init__(self, args, duration=600):
        self.args, self.duration = args, duration
        self.lock = threading.RLock()
        self.deadline = 0
        self.mic = False
        self.processes = {"video": None, "audio": None}
        self.stopping = set()
        self.timer = None

    def _kill(self, kind):
        process = self.processes[kind]
        if process is not None:
            self.stopping.add(process)
            if process.poll() is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass

    def _stop(self):
        self.deadline = 0
        self.mic = False
        if self.timer:
            self.timer.cancel()
            self.timer = None
        self._kill("video")
        self._kill("audio")

    def _expire(self):
        with self.lock:
            if self.deadline and time.monotonic() >= self.deadline:
                self._stop()

    def _deadline_fired(self, deadline):
        with self.lock:
            if self.deadline != deadline:
                return
            self._expire()
            if self.deadline:
                self.timer = threading.Timer(self.deadline - time.monotonic(), self._deadline_fired, args=(deadline,))
                self.timer.daemon = True
                self.timer.start()

    def status(self):
        with self.lock:
            self._expire()
            return {"active": bool(self.deadline), "mic": self.mic,
                    "remaining": max(0, math.ceil(self.deadline - time.monotonic())) if self.deadline else 0}

    def transition(self, action):
        with self.lock:
            self._expire()
            active = bool(self.deadline)
            if action == "start" and not active:
                self.deadline = time.monotonic() + self.duration
                self.timer = threading.Timer(self.duration, self._deadline_fired, args=(self.deadline,))
                self.timer.daemon = True
                self.timer.start()
            elif action == "stop" and active:
                self._stop()
            elif action == "mic/on" and active and not self.mic:
                self.mic = True
            elif action == "mic/off" and active and self.mic:
                self.mic = False
                self._kill("audio")
            else:
                return False, self.status()
            return True, self.status()

    def start_stream(self, kind):
        with self.lock:
            self._expire()
            if not self.deadline or (kind == "audio" and not self.mic) or self.processes[kind]:
                return None
            common = [self.args.ffmpeg, "-nostdin", "-loglevel", "error"]
            if kind == "video":
                command = common + ["-f", "v4l2", "-i", self.args.video_device,
                                    "-an", "-c:v", "mjpeg", "-f", "mpjpeg",
                                    "-boundary_tag", "rogwebcam", "-flush_packets", "1", "pipe:1"]
            else:
                command = common + ["-f", "alsa", "-i", self.args.audio_device,
                                    "-vn", "-c:a", "libmp3lame", "-f", "mp3",
                                    "-flush_packets", "1", "pipe:1"]
            try:
                process = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.PIPE, stderr=None,
                                           env={k: v for k, v in os.environ.items() if k != "FFREPORT"})
            except OSError:
                if kind == "video":
                    self._stop()
                else:
                    self.mic = False
                return None
            self.processes[kind] = process
            threading.Thread(target=self._watch, args=(kind, process), daemon=True).start()
            return process

    def _watch(self, kind, process):
        process.wait()
        with self.lock:
            intentional = process in self.stopping
            self.stopping.discard(process)
            if self.processes[kind] is process:
                self.processes[kind] = None
                if not intentional and kind == "video":
                    self._stop()
                elif not intentional:
                    self.mic = False

    def end_stream(self, kind, process, failed=False):
        with self.lock:
            if self.processes[kind] is process:
                self._kill(kind)
                if failed:
                    if kind == "video":
                        self._stop()
                    else:
                        self.mic = False
        process.wait()
        process.stdout.close()


def valid_host(value):
    if not value or any(c in value for c in "/@\\?# \t\r\n"):
        return False
    try:
        url = urlsplit("//" + value)
        host = url.hostname
        port = url.port
        if not host or (port is not None and not 1 <= port <= 65535):
            return False
        if value.endswith(":"):
            return False
        if host == "localhost":
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return bool(re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+ts\.net", host))
    except ValueError:
        return False


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, state):
        super().__init__(address, Handler)
        self.state = state
        self.slots = threading.BoundedSemaphore(16)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(3)
        return sock, address


class Handler(BaseHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def log_request(self, code="-", size="-"):
        if self.path != "/api/status" or str(code) != "200":
            super().log_request(code, size)

    def permitted(self):
        return (len(self.headers.get_all("Host", [])) == 1
                and valid_host(self.headers.get("Host"))
                and len(self.headers.get_all("Sec-Fetch-Site", [])) <= 1
                and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin"))

    def reply(self, code, content, mime):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def json_reply(self, code, value):
        self.reply(code, json.dumps(value).encode(), "application/json")

    def do_POST(self):
        if not self.permitted() or self.headers.get_all("X-Rog-Webcam", []) != ["1"]:
            self.send_error(403)
            return
        actions = {"/api/start": "start", "/api/stop": "stop",
                   "/api/mic/on": "mic/on", "/api/mic/off": "mic/off"}
        if self.path not in actions:
            self.send_error(404)
            return
        ok, status = self.server.state.transition(actions[self.path])
        self.json_reply(200 if ok else 409, status)

    def do_GET(self):
        if not self.permitted():
            self.send_error(403)
            return
        if self.path == "/":
            try:
                with open(self.server.state.args.page, "rb") as page:
                    self.reply(200, page.read(), "text/html; charset=utf-8")
            except OSError:
                self.send_error(500)
        elif self.path == "/api/status":
            self.json_reply(200, self.server.state.status())
        elif self.path in ("/stream/video", "/stream/audio"):
            kind = self.path.rsplit("/", 1)[-1]
            process = self.server.state.start_stream(kind)
            if process is None:
                self.send_error(409)
                return
            failed = False
            try:
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=rogwebcam" if kind == "video" else "audio/mpeg")
                self.end_headers()
                while True:
                    data = process.stdout.read1(16384)
                    if not data:
                        failed = True
                        break
                    self.wfile.write(data)
            except (OSError, ValueError):
                pass
            finally:
                self.server.state.end_stream(kind, process, failed)
        else:
            self.send_error(404)


def main():
    parser = argparse.ArgumentParser()
    for option in ("listen", "port", "ffmpeg", "video-device", "audio-device", "page"):
        parser.add_argument("--" + option, required=True, type=int if option == "port" else str)
    args = parser.parse_args()
    if args.listen != "127.0.0.1":
        parser.error("--listen must be 127.0.0.1")
    state = State(args)
    server = Server((args.listen, args.port), state)
    def terminate(_signal, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminate)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        with state.lock:
            state._stop()
        server.server_close()


if __name__ == "__main__":
    main()
