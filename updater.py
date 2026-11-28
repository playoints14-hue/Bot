"""বট নিজে আপডেট, রোলব্যাক ও অটো ভল্ট (ডাটা সুরক্ষা)।

* apply_update: অ্যাডমিন .py বা .zip পাঠালে ফাইল যাচাই (সিনট্যাক্স) করে কোড বসায়।
  আগের কোড ব্যাকআপে রাখে। কোনো ফাইল লিখতে ব্যর্থ হলে আগের অবস্থায় ফিরিয়ে দেয়।
* রোলব্যাক: নতুন কোড পরপর তিনবার শুরু হতে ব্যর্থ হলে, অথবা অ্যাডমিন চাইলে আগের কোডে ফেরে।
  নতুন কোড ১২০ সেকেন্ড চালু থাকলে 'নিশ্চিত' ধরা হয়।
* অটো ভল্ট: প্রতি ৬ ঘণ্টায় ডাটাবেস ব্যাকআপ অ্যাডমিনকে পাঠায় ও পিন করে। ডাটাবেস খালি হলে
  (নতুন কন্টেইনার) পিন করা ব্যাকআপ থেকে ডাটা ফিরিয়ে আনে।

সীমাবদ্ধতা: কোড আপডেট কন্টেইনার নতুন করে বানানো (redeploy/নতুন instance)-এ হারিয়ে যায়।
স্থায়ীভাবে রাখতে একই পরিবর্তন GitHub-এও কমিট করুন। ডাটা (ইউজার, অর্ডার) ভল্টে সুরক্ষিত থাকে।
"""
import asyncio
import io
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import time
import zipfile
from datetime import datetime

from config import ADMIN_ID, DB_PATH, TZ

log = logging.getLogger("updater")

ROOT = os.path.dirname(os.path.abspath(__file__))
PERSIST_DIR = os.environ.get("PERSIST_DIR", "")
HAS_DISK = bool(PERSIST_DIR) and os.path.isdir(PERSIST_DIR)
DATA_DIR = PERSIST_DIR if HAS_DISK else (os.path.dirname(DB_PATH) or ".")
BACKUP_DIR = os.path.join(DATA_DIR, "code-backup")
OVERLAY = BACKUP_DIR  # bot.py এ ব্যবহৃত নাম
MARKER = os.path.join(BACKUP_DIR, "pending.json")

VAULT_INTERVAL = 6 * 3600
CONFIRM_AFTER = 120
MAX_ATTEMPTS = 3
MAX_ZIP_BYTES = 5 * 1024 * 1024
PROTECTED = {"config.py"}  # গোপন মান থাকা ফাইল কখনো আপডেটে বদলাবে না
NAME_RE = re.compile(r"[A-Za-z0-9_]+\.py")

state = {"updating": False, "restart": False, "waiting": set()}


# ============================================================
# মার্কার ফাইল: কোন আপডেট চলছে ও কতবার শুরু হতে ব্যর্থ হয়েছে
# ============================================================
def _read_marker():
    try:
        with open(MARKER, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_marker(m):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    tmp = MARKER + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False)
    os.replace(tmp, MARKER)


def _clear_marker():
    try:
        os.remove(MARKER)
    except OSError:
        pass


def _restore(m):
    """মার্কারে লেখা ফাইলগুলো আগের অবস্থায় ফেরায়। নতুন যোগ হওয়া ফাইল মুছে দেয়।"""
    new_files = set(m.get("new", []))
    for fn in m.get("files", []):
        target = os.path.join(ROOT, fn)
        backup = os.path.join(BACKUP_DIR, fn)
        if fn in new_files:
            if os.path.exists(target):
                os.remove(target)
        elif os.path.exists(backup):
            shutil.copy2(backup, target)


def _bump_attempt_on_start():
    """বট শুরু হওয়ার সময় (import-এ) চালায়। নিশ্চিত না হওয়া আপডেট বারবার ব্যর্থ হলে রোলব্যাক।"""
    m = _read_marker()
    if not m or m.get("confirmed"):
        return
    m["attempts"] = m.get("attempts", 0) + 1
    _write_marker(m)
    if m["attempts"] > MAX_ATTEMPTS:
        log.error("নতুন আপডেট %s বার চালু হতে ব্যর্থ, আগের কোডে ফেরানো হচ্ছে", m["attempts"])
        _restore(m)
        _clear_marker()
        os.environ["ROLLED_BACK"] = "1"


def _confirm():
    m = _read_marker()
    if m and not m.get("confirmed"):
        m["confirmed"] = True
        m["attempts"] = 0
        _write_marker(m)


try:
    _bump_attempt_on_start()
except Exception:  # মার্কার পড়তে সমস্যা হলে বট যেন আটকে না যায়
    log.exception("আপডেট মার্কার যাচাই ব্যর্থ")


# ============================================================
# আপডেট ফাইল যাচাই ও বসানো
# ============================================================
def _extract_py(name, raw):
    """{ফাইলের নাম: বাইট} ফেরত দেয়। ভুল ফাইল হলে ValueError বা SyntaxError।"""
    lower = name.lower()
    files = {}
    if lower.endswith(".py"):
        files[os.path.basename(name)] = raw
    elif lower.endswith(".zip"):
        if len(raw) > MAX_ZIP_BYTES:
            raise ValueError("zip ফাইল অনেক বড়")
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            total = 0
            for info in zf.infolist():
                if info.is_dir() or info.filename.startswith("__MACOSX"):
                    continue
                base = os.path.basename(info.filename)
                if not base.endswith(".py"):
                    continue
                total += info.file_size
                if total > MAX_ZIP_BYTES:
                    raise ValueError("zip ফাইলের ভেতরের ডাটা অনেক বড়")
                files[base] = zf.read(info)
    else:
        raise ValueError("শুধু .py বা .zip ফাইল দিন")

    files = {k: v for k, v in files.items() if k not in PROTECTED}
    if not files:
        raise ValueError("আপডেটে কোনো বৈধ .py ফাইল পাওয়া যায়নি")
    for fn, data in files.items():
        if not NAME_RE.fullmatch(fn):
            raise ValueError(f"ফাইলের নাম অনুমোদিত নয়: {fn}")
        compile(data, fn, "exec")  # সিনট্যাক্স ভুল থাকলে এখানেই SyntaxError
    return files


def apply_update(name, raw):
    """ফাইল যাচাই করে কোড বসায়। সফল হলে বসানো ফাইলের তালিকা ফেরত দেয়।
    ব্যর্থ হলে আগের কোড অক্ষত থাকে এবং exception ওঠে।"""
    files = _extract_py(name, raw)
    os.makedirs(BACKUP_DIR, exist_ok=True)
    # এই আপডেটের আগের অবস্থা ব্যাকআপে রাখা: পুরোনো .py ব্যাকআপ সরিয়ে বর্তমান কোড কপি
    for old in os.listdir(BACKUP_DIR):
        if old.endswith(".py"):
            os.remove(os.path.join(BACKUP_DIR, old))
    new_files = []
    for fn in files:
        src = os.path.join(ROOT, fn)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(BACKUP_DIR, fn))
        else:
            new_files.append(fn)
    m = {"name": name, "files": sorted(files), "new": new_files, "attempts": 0,
         "confirmed": False, "created": datetime.now(TZ).isoformat()}
    written = []
    try:
        for fn, data in files.items():
            target = os.path.join(ROOT, fn)
            tmp = target + ".new"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, target)
            written.append(fn)
    except Exception:
        _restore({"files": written, "new": new_files})
        raise
    _write_marker(m)
    return sorted(files)


def rollback():
    """আগের কোড ফিরিয়ে আনে। ফেরত দেয় ফেরানো ফাইলের তালিকা।"""
    m = _read_marker()
    if not m:
        return []
    _restore(m)
    _clear_marker()
    return m.get("files", [])


# ============================================================
# অটো ভল্ট (ডাটাবেস ব্যাকআপ ও ফিরিয়ে আনা)
# ============================================================
def _user_count():
    try:
        con = sqlite3.connect(DB_PATH)
        try:
            return con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        return 0


def _valid_db(path):
    try:
        con = sqlite3.connect(path)
        try:
            ok = con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            has_users = con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='users'").fetchone() is not None
            return ok and has_users
        finally:
            con.close()
    except sqlite3.Error:
        return False


def _backup_caption():
    now = datetime.now(TZ).strftime("%d %b %Y, %I:%M %p")
    return (f"💾 <b>ডাটা ব্যাকআপ</b>\n"
            f"<blockquote>সময়: {now} (BD)\n"
            f"ফিরিয়ে আনতে এই ফাইলটি বটে পাঠিয়ে ক্যাপশনে <code>restore</code> লিখুন।</blockquote>")


async def backup_now(bot):
    """ডাটাবেসের সুসংগত কপি নিয়ে অ্যাডমিনকে পাঠায় ও পিন করে।"""
    if not os.path.exists(DB_PATH):
        return None
    stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M")
    tmpdir = tempfile.mkdtemp()
    path = os.path.join(tmpdir, f"sp-backup-{stamp}.db")
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(path)
    try:
        src.backup(dst)  # লেখা চলাকালীনও সঠিক কপি
    finally:
        dst.close()
        src.close()
    try:
        with open(path, "rb") as f:
            msg = await bot.send_document(ADMIN_ID, f, caption=_backup_caption())
        try:
            await bot.pin_chat_message(ADMIN_ID, msg.message_id, disable_notification=True)
        except Exception as e:
            log.warning("ব্যাকআপ পিন হয়নি: %s", e)
        return msg
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


async def _restore_from_vault(bot):
    try:
        chat = await bot.get_chat(ADMIN_ID)
    except Exception as e:
        log.warning("ভল্ট পড়া যায়নি: %s", e)
        return False
    pm = chat.pinned_message
    if not pm or not pm.document or not (pm.document.file_name or "").startswith("sp-backup"):
        return False
    tmp = DB_PATH + ".vault"
    file = await pm.document.get_file()
    await file.download_to_drive(tmp)
    if not _valid_db(tmp):
        os.remove(tmp)
        log.warning("পিন করা ব্যাকআপ বৈধ নয়")
        return False
    os.replace(tmp, DB_PATH)
    log.info("পিন করা ব্যাকআপ থেকে ডাটা ফিরিয়ে আনা হয়েছে")
    return True


async def recover(bot):
    """বট শুরুর সময়: ডাটাবেস খালি থাকলে (নতুন কন্টেইনার) ভল্ট থেকে ফিরিয়ে আনে।"""
    if _user_count() == 0:
        try:
            if await _restore_from_vault(bot):
                await bot.send_message(ADMIN_ID, "♻️ নতুন সার্ভারে পিন করা ব্যাকআপ থেকে ডাটা ফিরে এসেছে।")
        except Exception:
            log.exception("ভল্ট থেকে ফিরিয়ে আনা ব্যর্থ")


async def loop(bot):
    """ব্যাকগ্রাউন্ড: নতুন কোড নিশ্চিত করে, আর প্রতি ৬ ঘণ্টায় ব্যাকআপ পাঠায়।"""
    started = time.time()
    confirmed = False
    last_backup = 0.0
    while True:
        await asyncio.sleep(60)
        if not confirmed and time.time() - started >= CONFIRM_AFTER:
            try:
                _confirm()
            except OSError:
                log.exception("আপডেট নিশ্চিত করা যায়নি")
            confirmed = True
        if time.time() - last_backup >= VAULT_INTERVAL:
            last_backup = time.time()
            try:
                await backup_now(bot)
            except Exception:
                log.exception("ব্যাকআপ পাঠানো যায়নি")


async def sync(bot):
    """বট বন্ধ বা রিস্টার্টের আগে একটি শেষ ব্যাকআপ।"""
    try:
        await asyncio.wait_for(backup_now(bot), 25)
    except Exception as e:
        log.warning("শেষ ব্যাকআপ হয়নি: %s", e)
