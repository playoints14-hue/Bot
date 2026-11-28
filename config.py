"""সব সেটিং এনভায়রনমেন্ট ভেরিয়েবল থেকে আসে। এই ফাইলে কোনো গোপন তথ্য (টোকেন, কী) নেই,
তাই GitHub-এ নিরাপদে রাখা যায়। মান বসান Render-এর Environment Variables-এ।

প্রয়োজনীয়: BOT_TOKEN, ADMIN_ID, PANEL_API_URL, PANEL_API_KEY
ঐচ্ছিক:     DB_PATH, CURRENCY, USER_CHANNEL, ADMIN_CHANNEL, DEFAULT_PREFIXES
"""
import os
from datetime import timedelta, timezone


def _required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"এনভায়রনমেন্ট ভেরিয়েবল '{name}' সেট করা নেই। Render-এর Environment-এ যোগ করুন।")
    return value


BOT_TOKEN = _required("BOT_TOKEN")
ADMIN_ID = int(_required("ADMIN_ID"))
PANEL_API_URL = _required("PANEL_API_URL")
PANEL_API_KEY = _required("PANEL_API_KEY")

# ডাটাবেস ফাইল। ফ্রি প্ল্যানে ডিস্ক স্থায়ী নয়; অটো ভল্ট (পিন করা ব্যাকআপ) ডাটা রক্ষা করে।
PERSIST_DIR = os.environ.get("PERSIST_DIR", "")  # Render Persistent Disk-এর মাউন্ট পাথ (ঐচ্ছিক)
DB_PATH = os.environ.get("DB_PATH") or os.path.join(PERSIST_DIR or "data", "sp.db")
os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)

CURRENCY = os.environ.get("CURRENCY", "৳")
TZ = timezone(timedelta(hours=6))  # Asia/Dhaka (UTC+06:00)

# চ্যানেল: খালি বা 'off' হলে বন্ধ। '@username' বা -100... আইডি।
USER_CHANNEL = os.environ.get("USER_CHANNEL", "")
ADMIN_CHANNEL = os.environ.get("ADMIN_CHANNEL", "")

# অর্ডার নম্বরের প্রিফিক্স (কমা দিয়ে আলাদা)
DEFAULT_PREFIXES = os.environ.get("DEFAULT_PREFIXES", "54,18")

_EMOJI = {
    "telegram": "✈️", "facebook": "📘", "instagram": "📸", "youtube": "▶️", "tiktok": "🎵",
    "twitter": "🐦", "whatsapp": "💬", "threads": "🧵", "snapchat": "👻", "linkedin": "💼",
    "spotify": "🎧", "discord": "🎮", "twitch": "🟣", "website": "🌐",
}


def platform_emoji(platform):
    """প্ল্যাটফর্ম/ক্যাটাগরির নামের সাথে মিলিয়ে ইমোজি। না মিললে 🛍।"""
    low = (platform or "").lower()
    return next((e for k, e in _EMOJI.items() if k in low), "🛍")
