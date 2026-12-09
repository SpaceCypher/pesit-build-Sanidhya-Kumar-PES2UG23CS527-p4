"""End-to-end: boot the real server as a subprocess from a different cwd and hit it over HTTP."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

APP = Path(__file__).parent / "app.py"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class EndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.port = free_port()
        cls.cwd = tempfile.mkdtemp()  # proves the CSV loads relative to app.py, not cwd
        cls.proc = subprocess.Popen([sys.executable, str(APP)], cwd=cls.cwd,
                                    env={**os.environ, "PORT": str(cls.port)},
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        deadline = time.time() + 10
        while time.time() < deadline:
            if cls.proc.poll() is not None:
                raise RuntimeError(f"server exited: {cls.proc.stderr.read().decode()}")
            try:
                socket.create_connection(("127.0.0.1", cls.port), timeout=0.2).close()
                return
            except OSError:
                time.sleep(0.1)
        cls.proc.kill()
        raise RuntimeError("server did not start within 10s")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.proc.terminate()
        cls.proc.wait(timeout=5)
        cls.proc.stderr.close()
        shutil.rmtree(cls.cwd, ignore_errors=True)

    def call(self, query: str) -> tuple[int, dict]:
        url = f"http://127.0.0.1:{self.port}/serviceability?{query}"
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_scenarios(self):
        cases = [
            # query, status, serviceable, cod_allowed, reason substring
            ("pincode=560020&cod_amount=1200", 200, True, True, None),
            ("pincode=560020&cod_amount=5000", 200, True, True, None),
            ("pincode=560020&cod_amount=5001", 200, True, False, "exceeds"),
            ("pincode=560014&cod_amount=100", 200, True, False, "COD not offered"),
            ("pincode=560056&cod_amount=100", 200, False, False, "not serviceable"),
            ("pincode=560999&cod_amount=100", 200, False, False, "not serviceable"),
            ("pincode=411001&cod_amount=100", 200, True, False, "COD not offered"),
            ("pincode=411045&cod_amount=1", 200, True, False, "limit not configured"),
            ("pincode=110001", 200, False, False, "not in coverage"),
        ]
        for query, status, svc, cod, reason in cases:
            with self.subTest(query=query):
                code, body = self.call(query)
                self.assertEqual(code, status)
                self.assertEqual((body["serviceable"], body["cod_allowed"]), (svc, cod))
                if reason is None:
                    self.assertIsNone(body["reason"])
                else:
                    self.assertIn(reason, body["reason"])

    def test_bad_input_returns_400_json(self):
        for query in ["", "pincode=12", "pincode=560020&cod_amount=-1", "pincode=560020&cod_amount=abc"]:
            with self.subTest(query=query):
                code, body = self.call(query)
                self.assertEqual(code, 400)
                self.assertIn("error", body)


if __name__ == "__main__":
    unittest.main()
