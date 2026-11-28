"""updater.py: আপডেট যাচাই, রোলব্যাক, ক্র্যাশ-লুপ সুরক্ষা, ব্যাকআপ ও ভল্ট থেকে ফিরিয়ে আনা।"""
import asyncio
import io
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import tempfile as _tf
for _k, _v in {"BOT_TOKEN": "t", "ADMIN_ID": "1", "PANEL_API_URL": "https://panel.example.test/api/v2",
               "PANEL_API_KEY": "k", "DB_PATH": os.path.join(_tf.mkdtemp(), "t.db")}.items():
    os.environ.setdefault(_k, _v)  # আলাদাভাবে চালালেও config লোড হয়
import config  # noqa: E402  (tests/test_db.py-র স্টাব বা আসল config)
import updater  # noqa: E402
import db  # noqa: E402


class Sandbox(unittest.TestCase):
    """প্রতিটি টেস্টে আলাদা ফোল্ডার: কোড, ব্যাকআপ ও ডাটাবেস।"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.code = os.path.join(self.tmp, "code")
        os.makedirs(self.code)
        self.saved = (updater.ROOT, updater.BACKUP_DIR, updater.MARKER, updater.DB_PATH, config.DB_PATH, db.DB_PATH)
        updater.ROOT = self.code
        updater.BACKUP_DIR = os.path.join(self.tmp, "backup")
        updater.MARKER = os.path.join(updater.BACKUP_DIR, "pending.json")
        updater.DB_PATH = config.DB_PATH = db.DB_PATH = os.path.join(self.tmp, "sp.db")
        os.environ.pop("ROLLED_BACK", None)

    def tearDown(self):
        updater.ROOT, updater.BACKUP_DIR, updater.MARKER, updater.DB_PATH, config.DB_PATH, db.DB_PATH = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)
        os.environ.pop("ROLLED_BACK", None)

    def write(self, name, text):
        with open(os.path.join(self.code, name), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, name):
        with open(os.path.join(self.code, name), encoding="utf-8") as f:
            return f.read()


class ExtractTests(unittest.TestCase):
    def test_single_py_accepted(self):
        files = updater._extract_py("mod.py", b"x = 1\n")
        self.assertEqual(files, {"mod.py": b"x = 1\n"})

    def test_non_py_rejected(self):
        with self.assertRaises(ValueError):
            updater._extract_py("photo.png", b"x")

    def test_syntax_error_rejected(self):
        with self.assertRaises(SyntaxError):
            updater._extract_py("bad.py", b"def broken(:\n")

    def test_zip_skips_config_and_folders(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("sp/bot.py", "a = 1\n")
            zf.writestr("sp/config.py", "SECRET = 'x'\n")
            zf.writestr("sp/readme.md", "hi")
        files = updater._extract_py("upd.zip", buf.getvalue())
        self.assertEqual(set(files), {"bot.py"})

    def test_zip_without_py_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("config.py", "x = 1\n")
        with self.assertRaises(ValueError):
            updater._extract_py("upd.zip", buf.getvalue())

    def test_bad_name_rejected(self):
        with self.assertRaises(ValueError):
            updater._extract_py("bad-name.py", b"x=1\n")


class ApplyRollbackTests(Sandbox):
    def test_apply_replaces_and_rollback_restores(self):
        self.write("part.py", "VERSION = 1\n")
        written = updater.apply_update("part.py", b"VERSION = 2\n")
        self.assertEqual(written, ["part.py"])
        self.assertEqual(self.read("part.py"), "VERSION = 2\n")
        updater.rollback()
        self.assertEqual(self.read("part.py"), "VERSION = 1\n")

    def test_new_file_is_removed_on_rollback(self):
        self.write("part.py", "VERSION = 1\n")
        updater.apply_update("extra.py", b"NEW = True\n")
        self.assertTrue(os.path.exists(os.path.join(self.code, "extra.py")))
        updater.rollback()
        self.assertFalse(os.path.exists(os.path.join(self.code, "extra.py")))

    def test_invalid_update_leaves_code_untouched(self):
        self.write("part.py", "VERSION = 1\n")
        with self.assertRaises(SyntaxError):
            updater.apply_update("part.py", b"VERSION = (\n")
        self.assertEqual(self.read("part.py"), "VERSION = 1\n")
        self.assertIsNone(updater._read_marker())

    def test_rollback_without_update_is_noop(self):
        self.assertEqual(updater.rollback(), [])


class CrashLoopTests(Sandbox):
    def test_three_failed_starts_are_tolerated_fourth_rolls_back(self):
        self.write("part.py", "VERSION = 1\n")
        updater.apply_update("part.py", b"VERSION = 2\n")
        for _ in range(updater.MAX_ATTEMPTS):
            updater._bump_attempt_on_start()
        self.assertEqual(self.read("part.py"), "VERSION = 2\n")
        updater._bump_attempt_on_start()  # চতুর্থবার
        self.assertEqual(self.read("part.py"), "VERSION = 1\n")
        self.assertEqual(os.environ.get("ROLLED_BACK"), "1")
        self.assertIsNone(updater._read_marker())

    def test_confirmed_update_never_rolls_back(self):
        self.write("part.py", "VERSION = 1\n")
        updater.apply_update("part.py", b"VERSION = 2\n")
        updater._confirm()
        for _ in range(updater.MAX_ATTEMPTS + 3):
            updater._bump_attempt_on_start()
        self.assertEqual(self.read("part.py"), "VERSION = 2\n")
        self.assertIsNone(os.environ.get("ROLLED_BACK"))


class VaultTests(Sandbox):
    def make_db(self, users):
        db.init_db()
        con = sqlite3.connect(config.DB_PATH)
        for i in range(users):
            con.execute("INSERT INTO users (id, first_name) VALUES (?, 'u')", (1000 + i,))
        con.commit()
        con.close()

    def test_valid_db_check(self):
        self.make_db(2)
        self.assertTrue(updater._valid_db(config.DB_PATH))
        bad = os.path.join(self.tmp, "junk.db")
        with open(bad, "wb") as f:
            f.write(b"not a database")
        self.assertFalse(updater._valid_db(bad))

    def test_backup_sends_pins_and_caption(self):
        self.make_db(1)

        class Msg:
            message_id = 77

        class FakeBot:
            def __init__(self):
                self.sent, self.pinned = [], []

            async def send_document(self, chat, document, caption=None):
                self.sent.append((chat, document.name, caption))
                return Msg()

            async def pin_chat_message(self, chat, mid, disable_notification=False):
                self.pinned.append((chat, mid))

        bot = FakeBot()
        asyncio.run(updater.backup_now(bot))
        chat, name, caption = bot.sent[0]
        self.assertEqual(chat, config.ADMIN_ID)
        self.assertTrue(os.path.basename(name).startswith("sp-backup-"))
        self.assertIn("restore", caption)
        self.assertEqual(bot.pinned, [(config.ADMIN_ID, 77)])

    def test_recover_restores_when_db_empty(self):
        self.make_db(0)
        good = os.path.join(self.tmp, "vault.db")
        con = sqlite3.connect(good)
        con.executescript("CREATE TABLE users (id INTEGER PRIMARY KEY, first_name TEXT);"
                          "INSERT INTO users (id, first_name) VALUES (5, 'kept');")
        con.commit()
        con.close()

        class Doc:
            file_name = "sp-backup-20261128-0958.db"

            async def get_file(self):
                class F:
                    async def download_to_drive(_s, path):
                        shutil.copy(good, path)
                return F()

        class Pinned:
            document = Doc()

        class Chat:
            pinned_message = Pinned()

        class FakeBot:
            async def get_chat(self, chat):
                return Chat()

            async def send_message(self, chat, text):
                self.msg = text

        asyncio.run(updater.recover(FakeBot()))
        self.assertEqual(updater._user_count(), 1)

    def test_recover_does_nothing_when_users_exist(self):
        self.make_db(3)

        class FakeBot:
            async def get_chat(self, chat):
                raise AssertionError("ভল্ট পড়া উচিত নয়")

        asyncio.run(updater.recover(FakeBot()))
        self.assertEqual(updater._user_count(), 3)


if __name__ == "__main__":
    unittest.main()
