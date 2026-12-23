import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace

import server


class BackendTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        helper = os.path.join(self.temp.name, "ffmpeg")
        with open(helper, "w") as f:
            f.write(f"#!{sys.executable}\n"
                    "import os, sys, time\n"
                    "if 'fail' in sys.argv: sys.exit(1)\n"
                    "while True:\n"
                    " os.write(1, b'x' * 8192)\n"
                    " time.sleep(0.001)\n")
        os.chmod(helper, 0o755)
        page = os.path.join(self.temp.name, "index.html")
        with open(page, "w") as f:
            f.write("page")
        args = SimpleNamespace(ffmpeg=helper, page=page, video_device="video", audio_device="audio")
        self.state = server.State(args, duration=1.5)
        self.httpd = server.Server(("127.0.0.1", 0), self.state)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.httpd.server_port

    def tearDown(self):
        with self.state.lock:
            self.state._stop()
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()
        self.temp.cleanup()

    def request(self, path, method="GET", headers=None, stream=False):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        conn.request(method, path, headers=headers or {})
        response = conn.getresponse()
        if stream:
            return conn, response
        body = response.read()
        conn.close()
        return response, body

    def post(self, path):
        response, body = self.request(path, "POST", {"X-Rog-Webcam": "1"})
        return response.status, json.loads(body)

    def wait_for(self, condition):
        end = time.monotonic() + 3
        while not condition():
            if time.monotonic() > end:
                self.fail("condition timed out")
            time.sleep(0.01)

    def test_security_and_transitions(self):
        response, body = self.request("/")
        self.assertEqual(body, b"page")
        self.assertEqual(response.getheader("Cross-Origin-Resource-Policy"), "same-origin")
        self.assertEqual(response.getheader("Cache-Control"), "no-store")
        self.assertEqual(response.getheader("X-Frame-Options"), "DENY")
        for headers in ({"Host": "evil.test"}, {"Host": "foo.ts.net:99999"},
                        {"Host": "localhost?evil"}, {"Host": "localhost#evil"},
                        {"Sec-Fetch-Site": "cross-site"}):
            self.assertEqual(self.request("/api/status", headers=headers)[0].status, 403)
        self.assertEqual(self.request("/api/start", "POST")[0].status, 403)
        self.assertEqual(self.request("/api/status", headers={"Host": "node.tail.ts.net:443"})[0].status, 200)
        self.assertEqual(self.post("/api/mic/on")[0], 409)
        self.assertEqual(self.request("/stream/video")[0].status, 409)
        code, status = self.post("/api/start")
        self.assertEqual((code, status["active"], status["mic"]), (200, True, False))
        deadline = self.state.deadline
        self.assertEqual(self.post("/api/start")[0], 409)
        self.assertEqual(deadline, self.state.deadline)
        self.assertEqual(self.request("/stream/audio")[0].status, 409)
        self.assertEqual(self.post("/api/mic/on")[0], 200)
        self.assertEqual(self.post("/api/mic/off")[0], 200)
        self.assertEqual(self.post("/api/stop")[1], {"active": False, "mic": False, "remaining": 0})
        self.post("/api/start")
        timer = self.state.timer
        self.state._deadline_fired(deadline)
        self.assertIs(self.state.timer, timer)
        self.assertTrue(self.state.status()["active"])
        self.post("/api/stop")

    def test_blocked_stream_stop_and_deadline(self):
        self.post("/api/start")
        self.post("/api/mic/on")
        vc, vr = self.request("/stream/video", stream=True)
        ac, ar = self.request("/stream/audio", stream=True)
        self.assertEqual((vr.status, ar.status), (200, 200))
        self.assertEqual(vr.getheader("Content-Type"), "multipart/x-mixed-replace; boundary=rogwebcam")
        self.assertEqual(ar.getheader("Content-Type"), "audio/mpeg")
        self.wait_for(lambda: all(self.state.processes.values()))
        video, audio = self.state.processes.values()
        self.assertEqual(self.request("/stream/video")[0].status, 409)
        self.assertEqual(self.post("/api/mic/off")[0], 200)
        self.wait_for(lambda: audio.poll() is not None)
        self.assertIsNone(video.poll())
        self.wait_for(lambda: not self.state.status()["active"])
        self.wait_for(lambda: video.poll() is not None)
        vc.close()
        ac.close()

    def test_failure_and_disconnect(self):
        self.state.duration = 5
        self.state.args.video_device = "fail"
        self.post("/api/start")
        conn, _ = self.request("/stream/video", stream=True)
        self.wait_for(lambda: not self.state.status()["active"])
        conn.close()
        self.state.args.video_device = "video"
        self.state.args.audio_device = "fail"
        self.post("/api/start")
        self.post("/api/mic/on")
        conn, _ = self.request("/stream/audio", stream=True)
        self.wait_for(lambda: not self.state.status()["mic"])
        self.assertTrue(self.state.status()["active"])
        conn.close()
        conn, response = self.request("/stream/video", stream=True)
        self.assertTrue(response.read(100))
        response.close()
        conn.close()
        self.wait_for(lambda: self.state.processes["video"] is None)
        self.assertTrue(self.state.status()["active"])
        self.post("/api/stop")


if __name__ == "__main__":
    unittest.main()
