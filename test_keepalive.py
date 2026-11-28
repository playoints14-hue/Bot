"""keepalive.py: HTTP health endpoint ও self-ping যাচাই।

httpx না থাকলে ping অংশ স্কিপ হবে; HTTP অংশ সবসময় চলে।
"""
import os
import socket
import sys
import threading
import time
import unittest
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import keepalive  # noqa: E402


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class HealthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        keepalive._serve_health(cls.port)
        time.sleep(0.2)

    def test_get_returns_ok(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/") as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(r.read(), b"ok")

    def test_head_returns_200(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/", method="HEAD")
        with urllib.request.urlopen(req) as r:
            self.assertEqual(r.status, 200)


class PingTests(unittest.TestCase):
    def test_self_url_prefers_keepalive_url(self):
        old = dict(os.environ)
        try:
            os.environ["KEEPALIVE_URL"] = "https://example.test/"
            self.assertEqual(keepalive.self_url(), "https://example.test")
        finally:
            os.environ.clear()
            os.environ.update(old)

    @unittest.skipUnless(keepalive.httpx is not None, "httpx not installed")
    def test_pinger_calls_url_periodically(self):
        calls = []
        real_get = keepalive.httpx.get

        class R:
            status_code = 200

        def fake_get(url, **kw):
            calls.append(url)
            return R()

        keepalive.httpx.get = fake_get
        old_interval = keepalive.PING_INTERVAL
        keepalive.PING_INTERVAL = 0.05
        try:
            t = threading.Thread(target=keepalive._pinger, args=("https://x.test",), daemon=True)
            t.start()
            time.sleep(0.4)
        finally:
            keepalive.PING_INTERVAL = old_interval
            keepalive.httpx.get = real_get
        self.assertGreaterEqual(len(calls), 3)
        self.assertTrue(all(u == "https://x.test" for u in calls))


class RetryTests(unittest.TestCase):
    """httpx ছাড়াও চলে: একটি ফেইল করা ping-এর পর retry হয়েছে কিনা যাচাই।"""

    def test_failed_ping_is_retried_once(self):
        calls = []

        class R:
            status_code = 200

        def fake_get(url, **kw):
            calls.append(url)
            if len(calls) == 1:
                raise ConnectionError("network blip")
            return R()

        class FakeHttpx:
            get = staticmethod(fake_get)

        real_httpx = keepalive.httpx
        old_interval, old_retry = keepalive.PING_INTERVAL, keepalive.RETRY_DELAY
        keepalive.httpx = FakeHttpx
        keepalive.PING_INTERVAL = 0.02
        keepalive.RETRY_DELAY = 0.02
        try:
            t = threading.Thread(target=keepalive._pinger, args=("https://x.test",), daemon=True)
            t.start()
            time.sleep(0.25)
        finally:
            keepalive.httpx = real_httpx
            keepalive.PING_INTERVAL, keepalive.RETRY_DELAY = old_interval, old_retry
        # প্রথম ping ফেইল -> retry -> তারপর নিয়মিত ping চলতে থাকে
        self.assertGreaterEqual(len(calls), 3)
        self.assertEqual(calls[0], calls[1])


if __name__ == "__main__":
    unittest.main()
