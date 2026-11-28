"""Render-এ বট ঘুমে না যাওয়ার ব্যবস্থা।

1. PORT-এ একটি ছোট HTTP সার্ভার চালায় (Render ওয়েব সার্ভিসে পোর্ট খোলা থাকা বাধ্যতামূলক)।
2. প্রতি ১০ মিনিটে নিজের পাবলিক URL-এ একটি রিকোয়েস্ট পাঠায়, যাতে সার্ভিস নিষ্ক্রিয় হয়ে না পড়ে।

এনভায়রনমেন্ট ভেরিয়েবল (সব ঐচ্ছিক):
  PORT                  Render নিজে দেয়
  RENDER_EXTERNAL_URL   Render নিজে দেয়, যেমন https://sp-smm-bot.onrender.com
  KEEPALIVE_URL         দিলে এটিই ব্যবহার হবে
  KEEPALIVE_DISABLED=1  পিং বন্ধ করতে
"""
import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import httpx
except ImportError:  # পরিবেশে httpx না থাকলে বট চলবে, শুধু ping বন্ধ থাকবে
    httpx = None

log = logging.getLogger("keepalive")

PING_INTERVAL = 10 * 60  # সেকেন্ড
DEFAULT_URL = "https://sp-smm-bot.onrender.com"


class _Health(BaseHTTPRequestHandler):
    def _reply(self, with_body):
        body = b"ok"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if with_body:
            self.wfile.write(body)

    def do_GET(self):
        self._reply(True)

    def do_HEAD(self):
        self._reply(False)

    def log_message(self, *args):
        return  # প্রতি রিকোয়েস্টের লগ দরকার নেই


def _serve_health(port):
    server = ThreadingHTTPServer(("0.0.0.0", port), _Health)
    threading.Thread(target=server.serve_forever, name="health", daemon=True).start()
    log.info("health server listening on port %s", port)


def self_url():
    return (os.environ.get("KEEPALIVE_URL") or os.environ.get("RENDER_EXTERNAL_URL") or DEFAULT_URL).rstrip("/")


def _pinger(url):
    while True:
        time.sleep(PING_INTERVAL)
        if httpx is None:
            log.warning("httpx নেই, keep-alive ping বন্ধ")
            return
        try:
            r = httpx.get(url, timeout=30, follow_redirects=True)
            log.info("keep-alive ping %s -> %s", url, r.status_code)
        except Exception as e:
            log.warning("keep-alive ping failed: %s", e)


def start_keepalive():
    port = os.environ.get("PORT")
    if port:
        try:
            _serve_health(int(port))
        except (OSError, ValueError) as e:
            log.error("health server could not start: %s", e)
    if os.environ.get("KEEPALIVE_DISABLED") == "1":
        log.info("keep-alive disabled")
        return
    threading.Thread(target=_pinger, args=(self_url(),), name="keepalive", daemon=True).start()
    log.info("keep-alive pinger started (every %s min)", PING_INTERVAL // 60)
