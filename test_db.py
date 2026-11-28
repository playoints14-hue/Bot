"""db.py-এর প্রাইভেট মোড, অনুমোদিত ইউজার, প্রাপক ও আপডেট রেকর্ড যাচাই।

config.py ছাড়াই চলে: টেস্টে একটি অস্থায়ী config মডিউল বসানো হয়।
চালানো: python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import types
import unittest
from datetime import timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

_tmp = tempfile.mkdtemp()
_cfg = types.ModuleType("config")
_cfg.DB_PATH = os.path.join(_tmp, "test.db")
_cfg.DEFAULT_PREFIXES = "54,18"
_cfg.TZ = timezone(timedelta(hours=6))
_cfg.ADMIN_CHANNEL = "@admin_ch"
_cfg.ADMIN_ID = 1
_cfg.PANEL_API_URL = "https://panel.example.test/api/v2"
_cfg.PANEL_API_KEY = "k"
_cfg.BOT_TOKEN = "t"
_cfg.USER_CHANNEL = "@user_ch"
_cfg.platform_emoji = lambda p: "🛍"
sys.modules["config"] = _cfg

import db  # noqa: E402


def fake_user(uid, username):
    return types.SimpleNamespace(id=uid, first_name="F", last_name="L", username=username)


class DbTests(unittest.TestCase):
    def setUp(self):
        db.init_db()
        with db.closing(db.db()) as c:
            for table in ("users", "allowed_users", "releases", "settings"):
                c.execute(f"DELETE FROM {table}")
        for u in [fake_user(1, "rahim"), fake_user(2, None),
                  fake_user(3, "Karim_01"), fake_user(4, "nobody")]:
            db.upsert_user(u)

    def test_norm_username(self):
        self.assertEqual(db.norm_username("@Rahim "), "rahim")
        self.assertEqual(db.norm_username(None), "")

    def test_allow_list_validates_and_dedupes(self):
        self.assertEqual(db.allow_usernames(["@Rahim", "bad!", "karim_01", "rahim"]), (2, 1))
        self.assertTrue(db.is_allowed_username("@RAHIM"))
        self.assertFalse(db.is_allowed_username(None))
        self.assertFalse(db.is_allowed_username("nobody"))

    def test_audience_public_and_private(self):
        db.set_private(False)
        self.assertEqual(sorted(db.audience_ids()), [1, 2, 3, 4])
        db.allow_usernames(["rahim", "karim_01"])
        db.set_private(True)
        self.assertEqual(sorted(db.audience_ids()), [1, 3])

    def test_banned_users_excluded(self):
        db.allow_usernames(["rahim", "karim_01"])
        db.set_private(True)
        db.set_ban(3, None, 1)
        self.assertEqual(db.audience_ids(), [1])
        db.set_ban(3, None, 0)

    def test_disallow(self):
        db.allow_usernames(["rahim"])
        self.assertEqual(db.disallow_usernames(["@rahim"]), 1)
        self.assertFalse(db.is_allowed_username("rahim"))

    def test_release_lifecycle(self):
        rid = db.add_release("bot.py", "নতুন ফিচার")
        self.assertEqual(db.latest_release()["id"], rid)
        self.assertEqual(len(db.unannounced_releases()), 1)
        db.mark_announced(rid)
        self.assertEqual(db.unannounced_releases(), [])
        self.assertEqual(db.get_release(rid)["note"], "নতুন ফিচার")


if __name__ == "__main__":
    unittest.main()
