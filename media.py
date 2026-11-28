"""স্ক্রিন অনুযায়ী ছবি ও ভয়েস। অ্যাডমিন ছবি/ভয়েস পাঠালে Telegram file_id সেটিংসে থাকে।

ছবি বা ভয়েস না থাকলে কোনো ছবি ছাড়াই শুধু লেখা যায়। প্রকল্পের images/ ফোল্ডারে
default.png (বা স্ক্রিনের নামে png) থাকলে সেটি ডিফল্ট হিসেবে ব্যবহৃত হয়।
"""
import os

from db import get_setting, set_setting

# (স্ক্রিন কী, অ্যাডমিন মেনুতে দেখানো নাম)
SCREENS = [
    ("welcome", "👋 স্বাগতম"), ("home", "🏠 মেনু"), ("category", "📂 ক্যাটাগরি"),
    ("service", "🛍 সার্ভিস"), ("qty", "🔢 পরিমাণ"), ("summary", "📋 সারাংশ"),
    ("success", "✅ অর্ডার সফল"), ("orders", "📦 আমার অর্ডার"), ("report", "📝 বিস্তারিত"),
    ("balance", "💳 ব্যালেন্স"), ("deposit", "➕ টাকা যোগ"), ("redeem", "🎁 রিডিম কোড"),
    ("refill", "🔄 রিফিল"), ("settings", "⚙️ সেটিংস"), ("voice_ask", "🔊 ভয়েস গাইড"),
    ("join", "🔐 জয়েন"), ("lang", "🌐 ভাষা"),
]
LABELS = dict(SCREENS)

IMG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "images")


def screen_default(key):
    """স্ক্রিনের নিজস্ব ডিফল্ট ছবি, না থাকলে default.png, না থাকলে None।"""
    for name in (key, "default"):
        path = os.path.join(IMG_DIR, f"{name}.png")
        if os.path.isfile(path):
            return path
    return None


def image_ref(key):
    return get_setting(f"img:{key}") or None


def set_image(scope, file_id):
    set_setting(f"img:{scope}", file_id or "")


def set_voice_media(scope, kind, file_id):
    """kind: 'voice' (Telegram ভয়েস) বা 'audio' (অডিও ফাইল)।"""
    set_setting(f"voice:{scope}", f"{kind}|{file_id}")


def clear_voice(scope):
    set_setting(f"voice:{scope}", "")


def voice_ref(scopes):
    """scopes-এর ক্রমে প্রথম পাওয়া ভয়েস: (kind, file_id), না থাকলে None।
    সবচেয়ে নির্দিষ্ট scope আগে দিতে হবে (যেমন svc:..., তারপর স্ক্রিনের নাম)।"""
    for scope in scopes:
        value = get_setting(f"voice:{scope}")
        if value and "|" in value:
            kind, file_id = value.split("|", 1)
            return kind, file_id
    return None
