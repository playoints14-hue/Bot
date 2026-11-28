"""ড্রিপ-ফিড, পেজ করা মেনু, প্যানেল থেকে ইমপোর্ট, সাইটের নাম মোছা।"""
import re
import uuid
from contextlib import closing
from urllib.parse import urlparse

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M

from config import PANEL_API_URL, platform_emoji
from db import db, get_setting, set_setting, now_dt

PER = 8
PLATFORMS = ["telegram", "facebook", "instagram", "youtube", "tiktok", "twitter", "whatsapp", "threads",
             "snapchat", "linkedin", "spotify", "discord", "twitch", "website"]
_host = (urlparse(PANEL_API_URL).hostname or "").split(".")
SITE = _host[-2] if len(_host) > 1 else ""


GREEN = ("order_confirm", "shop", "imp:go", "imp:all", "dm:drip", "voice:on", "newcat_refill:on", "adm:addbal",
         "deposit", "again:", "refill:", "joincheck", "adm:newcat", "adm:codenew", "adm:allowadd", "adm:unban",
         "adm:priv", "adm:castgo", "catsvc:", "drip:*1")
RED = ("order_cancel", "flowcancel", "imp:close", "imp:none", "adm:close", "adm:ban", "adm:subbal", "adm:codedel",
       "adm:svcdel", "svcdel:", "catdel:", "imgdel:", "voicedel:", "voice:off", "adm:rollback", "drip:*0",
       "adm:allowdel")
BLUE = ("cat_u:", "pl:", "svc:", "balance", "orders", "live:", "search", "qty:", "dv:", "adm:m:", "adm:update",
        "adm:import", "imp:price", "dm:normal", "redeem", "favs", "fav:", "lang_menu", "report:", "adm:report",
        "adm:cast", "adm:users", "adm:userinfo", "adm:codes", "adm:cats", "adm:svclist", "adm:svcprice",
        "adm:svcphoto", "adm:svcvoice", "adm:ordset", "adm:ordprefix", "adm:ordmode", "adm:loadanim",
        "adm:allowlist", "adm:chtest", "adm:orderfind", "adm:panelbal", "adm:support", "adm:bulkprice",
        "adm:drip", "adm:join", "gen:", "chset:", "catlogo:", "catrefill:", "rel:", "lang:", "imp:cats",
        "imp:search", "scr:", "imgset:", "voiceset:", "drip:")


def b(text, data):
    style = next((s for s, keys in (("success", GREEN), ("danger", RED), ("primary", BLUE))
                  if data.startswith(keys)), None)
    if data == "adm:m:home" or data == "adm:m:settings":
        style = None
    return B(text, callback_data=data, api_kwargs={"style": style} if style else None)


STATUS = {"pending": ("🕒", "অপেক্ষমাণ", "Pending"), "processing": ("⚙️", "প্রসেস হচ্ছে", "Processing"),
          "in progress": ("🚀", "চলছে", "In progress"), "completed": ("✅", "সম্পন্ন", "Completed"),
          "partial": ("🟡", "আংশিক", "Partial"), "canceled": ("❌", "বাতিল", "Canceled")}


def status_view(raw, remains, qty, lang):
    """অনুবাদ করা অবস্থা ও অগ্রগতির বার।"""
    icon, bn, en = STATUS.get(str(raw).lower(), ("📌", str(raw), str(raw)))
    try:
        pct = 100 if str(raw).lower() == "completed" else max(0, min(100, round(100 * (1 - float(remains) / qty))))
    except (TypeError, ValueError, ZeroDivisionError):
        pct = 0
    return f"{icon} {en if lang == 'en' else bn}", f"{'▰' * (pct // 10)}{'▱' * (10 - pct // 10)} {pct}%"


def scrub(text):
    """নাম থেকে ওয়েবসাইটের লিংক, ডোমেইন ও প্যানেলের নাম মুছে দেয়।"""
    t = re.sub(r"(?i)(https?://|www\.)\S+", "", str(text))
    t = re.sub(r"(?i)\b[\w-]+\.(com|net|org|io|co|xyz|me|in|info|shop|pro|online|site|bd)\b(/\S*)?", "", t)
    if len(SITE) > 3:
        t = re.sub(re.escape(SITE), "", t, flags=re.I)
    return " ".join(t.split()).strip(" -|·~") or "Service"


def cut(text, size):
    return text.encode()[:size].decode(errors="ignore").strip()


def cat_name(panel_cat):
    """বাটনের ৬৪ বাইট সীমার ভেতরে অনন্য ক্যাটাগরি নাম।"""
    saved = get_setting(f"catmap:{panel_cat}")
    if saved:
        return saved
    base = cut(scrub(panel_cat).replace(":", " "), 44)
    name, n = base, 2
    with closing(db()) as c:
        while c.execute("SELECT 1 FROM categories WHERE name = ?", (name,)).fetchone():
            name, n = f"{cut(base, 40)} {n}", n + 1
    set_setting(f"catmap:{panel_cat}", name)
    return name


def platform_of(name):
    low = name.lower()
    return next((p for p in PLATFORMS if p in low), "others")


def pager(rows, prefix, page):
    """rows: বাটনের সারি। prefix + পেজ নম্বর = callback।"""
    pages = max(1, (len(rows) + PER - 1) // PER)
    page = min(max(page, 0), pages - 1)
    out = rows[page * PER:(page + 1) * PER]
    if pages > 1:
        out.append([b("‹", f"{prefix}{max(page - 1, 0)}"), b(f"{page + 1}/{pages}", "noop"),
                    b("›", f"{prefix}{min(page + 1, pages - 1)}")])
    return out


def link_ok(category, text):
    if " " in text or "\n" in text or len(text) > 500:
        return False
    if platform_of(category or "") == "telegram":
        return "t.me/" in text.lower()
    return text.startswith("@") or "." in text


# ---------- ইমপোর্ট ----------
def parse_services(resp):
    """শুধু লিংক + পরিমাণ লাগে এমন (Default) সার্ভিস নেয়।"""
    items = {}
    for s in resp:
        try:
            if str(s.get("type", "Default")).lower() != "default":
                continue
            sid = str(s["service"])
            items[sid] = {"id": sid, "name": scrub(s["name"]), "cat": str(s.get("category") or "Others"),
                          "rate": float(s["rate"]), "min": int(float(s["min"])), "max": int(float(s["max"])),
                          "drip": 1 if str(s.get("dripfeed", "")).lower() in ("1", "true") else 0}
        except (KeyError, ValueError, TypeError):
            continue
    return items


def parse_prices(text):
    out = {}
    for sid, price in re.findall(r"(\d+)\s*[=:]\s*(\d+(?:\.\d+)?)", text):
        if float(price) > 0:
            out[sid] = float(price)
    return out


def import_services(items, prices):
    """prices: {panel_id: বিক্রয় মূল্য}। আগে থাকলে আপডেট হয়, ডুপ্লিকেট হয় না।"""
    names = {i: cat_name(items[i]["cat"]) for i in prices if i in items}
    with closing(db()) as c:
        c.execute("BEGIN IMMEDIATE")
        for sid, cat in names.items():
            s, price, now = items[sid], prices[sid], now_dt().isoformat()
            c.execute("INSERT INTO categories (name, refill_days, active, created) VALUES (?, 0, 1, ?) "
                      "ON CONFLICT(name) DO UPDATE SET active = 1", (cat, now))
            cur = c.execute("UPDATE services SET price=?, min_qty=?, max_qty=?, active=1, platform=?, name=? "
                            "WHERE CAST(panel_id AS TEXT)=?", (price, s["min"], s["max"], cat, s["name"], sid))
            if not cur.rowcount:
                c.execute("INSERT INTO services (key, platform, name, emoji, panel_id, price, min_qty, max_qty, "
                          "active, created, dripfeed) VALUES (?,?,?,?,?,?,?,?,1,?,?)",
                          ("s" + uuid.uuid4().hex[:8], cat, s["name"], platform_emoji(cat), sid, price,
                           s["min"], s["max"], now, s["drip"]))
        c.execute("COMMIT")
    return len(names)


def auto_add_on():
    """চালু থাকলে সার্চ/তালিকায় সার্ভিস বাছাই করলেই সাথে সাথে বট-এ যোগ হয়।"""
    return get_setting("auto_add") == "1"


def sync_markup():
    try:
        return float(get_setting("sync_markup") or 50)
    except ValueError:
        return 50.0


def imp_home(st):
    n = len(st["sel"])
    text = (f"📥 <b>প্যানেল থেকে আপলোড</b>\nমোট সার্ভিস: <b>{len(st['items'])}</b>\nবাছাই করা: <b>{n}</b>")
    return text, M([[b("✅ সব সিলেক্ট", "imp:all"), b("⬜ সব বাদ", "imp:none")],
                    [b("📂 ক্যাটাগরি থেকে", "imp:cats:0"), b("🔎 আইডি/নাম সার্চ", "imp:search")],
                    [b(f"💰 দাম দিয়ে আপলোড ({n})", "imp:price")],
                    [b("⚡ সব সার্ভিস অটো সিঙ্ক", "imp:auto")],
                    [b(f"🔁 নির্বাচনেই অটো যোগ: {'চালু ✅' if auto_add_on() else 'বন্ধ'}", "imp:autotoggle")],
                    [b("✖ বন্ধ", "imp:close")]])


def imp_cats(st):
    return list(dict.fromkeys(s["cat"] for s in st["items"].values()))


def imp_view(st):
    """বর্তমান পেজ (ক্যাটাগরি তালিকা বা সার্ভিস তালিকা)।"""
    view, page = st["view"], st["page"]
    if view == "cats":
        rows = []
        for i, c in enumerate(imp_cats(st)):
            ids = [k for k, s in st["items"].items() if s["cat"] == c]
            got = sum(k in st["sel"] for k in ids)
            mark = "✅" if got == len(ids) else "➖" if got else "📂"
            rows.append([b(f"{mark} {scrub(c)} ({got}/{len(ids)})", f"imp:cat:{i}")])
        kb = pager(rows, "imp:cats:", page)
        title = "ক্যাটাগরি বেছে নিন"
    else:
        rows = [[b(f"{'✅' if k in st['sel'] else '⬜'} {k} · {st['items'][k]['name']}", f"imp:t:{k}")]
                for k in st["list"]]
        kb = pager(rows, "imp:pg:", page)
        kb.append([b("☑️ এই তালিকার সব / বাদ", "imp:listall")])
        title = f"চাপ দিয়ে মার্ক করুন · বাছাই {len(st['sel'])}"
    kb.append([b("‹ আপলোড মেনু", "imp:home")])
    return f"📥 <b>{title}</b>", M(kb)


# ---------- পছন্দের তালিকা ও VIP ----------
LEVELS = [(0, "🥉 Bronze"), (500, "🥈 Silver"), (2000, "🥇 Gold"), (10000, "💎 Diamond")]


def vip_line(uid):
    with closing(db()) as c:
        spent = c.execute("SELECT COALESCE(SUM(cost), 0) FROM orders WHERE user_id=? AND status='placed' "
                          "AND COALESCE(final, '') != 'canceled'", (uid,)).fetchone()[0]
    i = max(n for n, (need, _) in enumerate(LEVELS) if spent >= need)
    if i == len(LEVELS) - 1:
        return f"🏅 <b>{LEVELS[i][1]}</b> ▰▰▰▰▰▰▰▰"
    low, high = LEVELS[i][0], LEVELS[i + 1][0]
    full = int(8 * (spent - low) / (high - low))
    return f"🏅 <b>{LEVELS[i][1]}</b> {'▰' * full}{'▱' * (8 - full)} → {LEVELS[i + 1][1]}"


def is_fav(uid, key):
    with closing(db()) as c:
        return bool(c.execute("SELECT 1 FROM favs WHERE user_id=? AND key=?", (uid, key)).fetchone())


def toggle_fav(uid, key):
    on = not is_fav(uid, key)
    with closing(db()) as c:
        c.execute("INSERT INTO favs VALUES (?, ?)" if on else "DELETE FROM favs WHERE user_id=? AND key=?", (uid, key))
    return on


def fav_keys(uid):
    with closing(db()) as c:
        return {r[0] for r in c.execute("SELECT key FROM favs WHERE user_id=?", (uid,))}
