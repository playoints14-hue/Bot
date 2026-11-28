"""media.py (স্ক্রিন ছবি/ভয়েস সেটিং) ও logo.py (অটো লোগো)।"""
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import tempfile as _tf
for _k, _v in {"BOT_TOKEN": "t", "ADMIN_ID": "1", "PANEL_API_URL": "https://panel.example.test/api/v2",
               "PANEL_API_KEY": "k", "DB_PATH": os.path.join(_tf.mkdtemp(), "t.db")}.items():
    os.environ.setdefault(_k, _v)  # আলাদাভাবে চালালেও config লোড হয়
import config  # noqa: E402
import db  # noqa: E402
import media  # noqa: E402
import logo  # noqa: E402


class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init_db()

    def test_image_roundtrip_and_clear(self):
        media.set_image("welcome", "AgACfile123")
        self.assertEqual(media.image_ref("welcome"), "AgACfile123")
        media.set_image("welcome", "")
        self.assertIsNone(media.image_ref("welcome"))

    def test_voice_priority_follows_scope_order(self):
        media.set_voice_media("svc:abc", "voice", "VOICE1")
        media.set_voice_media("service", "audio", "AUDIO1")
        self.assertEqual(media.voice_ref(("svc:abc", "service")), ("voice", "VOICE1"))
        self.assertEqual(media.voice_ref(("svc:none", "service")), ("audio", "AUDIO1"))
        media.clear_voice("svc:abc")
        self.assertIsNone(media.voice_ref(("svc:abc",)))

    def test_screen_labels_cover_every_key(self):
        keys = {k for k, _ in media.SCREENS}
        for needed in ("welcome", "service", "orders", "balance", "deposit", "settings"):
            self.assertIn(needed, keys)
        self.assertEqual(media.LABELS["welcome"], dict(media.SCREENS)["welcome"])

    def test_screen_default_none_without_images(self):
        self.assertIsNone(media.screen_default("zz-missing"))


class LogoTests(unittest.TestCase):
    def test_returns_png(self):
        buf = logo.make_logo_png("Telegram")
        self.assertEqual(buf.read(8), b"\x89PNG\r\n\x1a\n")

    def test_same_name_same_bytes(self):
        a = logo.make_logo_png("Instagram").getvalue()
        b = logo.make_logo_png("Instagram").getvalue()
        self.assertEqual(a, b)

    def test_bengali_only_name_still_works(self):
        buf = logo.make_logo_png("টেলিগ্রাম")
        self.assertEqual(buf.read(4), b"\x89PNG")


if __name__ == "__main__":
    unittest.main()
