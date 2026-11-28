"""বটের UI স্তর: একই থিমের কার্ড, ধাপভিত্তিক লোডিং ও অ্যানিমেশন ফ্রেম।

এই ফাইলে টেলিগ্রাম বা অন্য বাইরের লাইব্রেরি নেই, তাই আলাদাভাবে টেস্ট করা যায়।
bot.py এখান থেকে তৈরি HTML নিয়ে মেসেজ পাঠায়। সব ইউজার-দেখানো লেখা এখানে bn/en দুই ভাষায় আছে।
"""
import html

BRAND_FALLBACK = "SMS PANEL"
DIVIDER = "┈" * 16
BAR_CELLS = 12
SPIN = ["⣾", "⣽", "⣻", "⢿", "⡿", "⣟", "⣯", "⣷"]   # ব্রেইল স্পিনার: লোডিংয়ের স্বতন্ত্র চেহারা
CHECK = "✓"
PENDING = "○"
FRAME_DELAY = 0.85  # সেকেন্ড। Telegram-এর edit সীমার ভেতরে থাকে

# (শিরোনাম bn, en), ((ধাপ bn, en), ...)
FLOWS = {
    "order": (
        ("অর্ডার পাঠানো হচ্ছে", "Placing your order"),
        (("ব্যালেন্স যাচাই", "Checking balance"),
         ("সার্ভিস নিশ্চিত", "Confirming service"),
         ("প্যানেলে পাঠানো", "Sending to panel"),
         ("অর্ডার নম্বর তৈরি", "Creating order number")),
    ),
    "update": (
        ("আপডেট প্রয়োগ হচ্ছে", "Applying update"),
        (("ফাইল যাচাই", "Verifying files"),
         ("কোড বসানো", "Installing code"),
         ("পরীক্ষা পাস", "Tests passed"),
         ("বট রিস্টার্ট", "Restarting bot")),
    ),
    "release": (
        ("আপডেটের বিবরণ আনা হচ্ছে", "Loading update details"),
        (("নোট খোঁজা", "Fetching notes"),
         ("সংস্করণ মেলানো", "Matching version"),
         ("প্রস্তুত", "Ready")),
    ),
    "restore": (
        ("ব্যাকআপ ফিরিয়ে আনা হচ্ছে", "Restoring backup"),
        (("ফাইল যাচাই", "Verifying file"),
         ("ডাটা মেলানো", "Matching data"),
         ("সেফটি কপি", "Safety copy"),
         ("চালু করা", "Going live")),
    ),
    "redeem": (
        ("কোড যাচাই হচ্ছে", "Verifying code"),
        (("কোড খোঁজা", "Finding code"),
         ("মেয়াদ যাচাই", "Checking validity"),
         ("ব্যালেন্সে জমা", "Crediting balance")),
    ),
    "refill": (
        ("রিফিল অনুরোধ পাঠানো হচ্ছে", "Sending refill request"),
        (("অর্ডার খোঁজা", "Finding order"),
         ("প্যানেলে পাঠানো", "Sending to panel"),
         ("নিশ্চিত করা", "Confirming")),
    ),
}


def h(text):
    return html.escape(str(text))


def pick(lang, bn, en):
    return en if lang == "en" else bn


def bar(pct):
    """১২ ঘরের প্রগ্রেস বার: ▰ ভরা, ▱ খালি।"""
    pct = max(0, min(100, int(round(pct))))
    full = round(pct * BAR_CELLS / 100)
    return "▰" * full + "▱" * (BAR_CELLS - full)


def _brand(brand):
    return h(brand or BRAND_FALLBACK)


# ============================================================
# লোডিং অ্যানিমেশন
# ============================================================
def flow_frame(kind, lang, brand=None, active=0, tick=0, done=False, error=False):
    """একটি ফ্রেম: স্পিনার, শিরোনাম, প্রগ্রেস বার এবং ধাপের চেকলিস্ট।

    active: এখন কোন ধাপ চলছে (0 থেকে শুরু)। done=True হলে সব ধাপ ✓ ও ১০০%।
    error=True হলে ⚠️ দেখায়। tick স্পিনার ঘোরায়।"""
    (title_bn, title_en), steps = FLOWS[kind]
    n = len(steps)
    spin = SPIN[tick % len(SPIN)]
    if error:
        head, pct, spin, active = pick(lang, "কিছু একটা ভুল হয়েছে", "Something went wrong"), None, "⚠️", 0
    elif done:
        head, pct, spin, active = pick(lang, "সম্পন্ন হয়েছে", "Completed"), 100, "✅", n
    else:
        head = pick(lang, title_bn, title_en)
        pct = min(95, round(100 * (active + 0.5) / n))

    lines = [f"📡 <b>{_brand(brand)}</b>", DIVIDER, f"{spin} <b>{h(head)}</b>"]
    if pct is not None:
        step = "" if done else f"  ·  {pick(lang, 'ধাপ', 'Step')} {active + 1}/{n}"
        lines.append(f"<code>{bar(pct)}</code>  <b>{pct}%</b>{step}")
    lines.append("")
    for i, (bn, en) in enumerate(steps):
        label = h(pick(lang, bn, en))
        if error and i >= active:
            lines.append(f"<i>{PENDING}</i> {label}")
        elif i < active or done:
            lines.append(f"<b>{CHECK}</b> {label}")
        elif i == active:
            lines.append(f"{spin} <i>{label}</i>")
        else:
            lines.append(f"<i>{PENDING}</i> {label}")
    return "\n".join(lines)


def flow_frames(kind, lang, brand=None):
    """শুরু থেকে শেষ পর্যন্ত সব ফ্রেম। শেষটি সম্পন্ন ফ্রেম।"""
    n = len(FLOWS[kind][1])
    frames = [flow_frame(kind, lang, brand, active=k, tick=k * 2) for k in range(n)]
    frames.append(flow_frame(kind, lang, brand, done=True, tick=0))
    return frames


def hold_frame(kind, lang, brand, tick):
    """কাজ এখনো শেষ না হলে শেষ ধাপে স্পিনার ঘুরতে থাকে।"""
    n = len(FLOWS[kind][1])
    return flow_frame(kind, lang, brand, active=n - 1, tick=tick)


def error_frame(kind, lang, brand=None):
    return flow_frame(kind, lang, brand, error=True)


# ============================================================
# কার্ড
# ============================================================
def panel_card(icon, title, body, hint=None, lang="bn"):
    """সব বার্তার একই কাঠামো: আইকন + শিরোনাম, ডিভাইডার, ব্লককোট বডি, ঐচ্ছিক ইঙ্গিত।
    body আগে থেকেই HTML (এখানে এস্কেপ হয় না); শিরোনাম এখানে এস্কেপ হয়।"""
    out = f"{icon} <b>{h(title)}</b>\n{DIVIDER}\n<blockquote>{body}</blockquote>"
    if hint:
        out += f"\n<i>{hint}</i>"
    return out


def welcome_card(brand, name, uid, balance_text, orders, vip_html, lang="bn"):
    """/start-এর স্বাগত কার্ড। balance_text ও vip_html তৈরি করে আগেই পাঠাতে হবে।"""
    if lang == "en":
        body = (f"🪪 ID  <code>{uid}</code>\n"
                f"💰 Balance  <b>{h(balance_text)}</b>\n"
                f"📦 Orders  <b>{orders}</b>\n"
                f"{vip_html}")
        return "\n".join([
            f"📡 <b>{_brand(brand)}</b>",
            "<i>⚡ Fast  •  🛡 Secure  •  💎 Premium</i>",
            DIVIDER,
            f"👋 Welcome back, <b>{h(name)}</b>",
            f"<blockquote>{body}</blockquote>",
            "",
            "<i>👇 Choose an option below</i>",
        ])
    body = (f"🪪 আইডি  <code>{uid}</code>\n"
            f"💰 ব্যালেন্স  <b>{h(balance_text)}</b>\n"
            f"📦 মোট অর্ডার  <b>{orders}</b>\n"
            f"{vip_html}")
    return "\n".join([
        f"📡 <b>{_brand(brand)}</b>",
        "<i>⚡ দ্রুত  •  🛡 নিরাপদ  •  💎 প্রিমিয়াম</i>",
        DIVIDER,
        f"👋 স্বাগতম, <b>{h(name)}</b>",
        f"<blockquote>{body}</blockquote>",
        "",
        "<i>👇 নিচ থেকে একটি অপশন বেছে নিন</i>",
    ])


def order_success_card(order_no, platform, service, qty, cost_text, balance_text, when, lang="bn"):
    if lang == "en":
        body = (f"🔢 Order no  <code>{h(order_no)}</code>\n"
                f"🛍 Service  <b>{h(platform or '—')} · {h(service)}</b>\n"
                f"📊 Quantity  <b>{qty}</b>\n"
                f"💵 Charged  <b>{h(cost_text)}</b>\n"
                f"💳 Remaining  <b>{h(balance_text)}</b>")
        return panel_card("✅", "Order placed successfully", body,
                          hint=f"🕒 {h(when)}  ·  Tap below to repeat this service.", lang=lang)
    body = (f"🔢 অর্ডার নম্বর  <code>{h(order_no)}</code>\n"
            f"🛍 সার্ভিস  <b>{h(platform or '—')} · {h(service)}</b>\n"
            f"📊 পরিমাণ  <b>{qty}</b>\n"
            f"💵 কাটা হয়েছে  <b>{h(cost_text)}</b>\n"
            f"💳 বাকি ব্যালেন্স  <b>{h(balance_text)}</b>")
    return panel_card("✅", "অর্ডার নিশ্চিত হয়েছে", body,
                      hint=f"🕒 {h(when)}  ·  একই সার্ভিসে আবার অর্ডারের জন্য নিচের বাটন চাপুন।", lang=lang)


NOTE_LIMIT = 2500  # টেলিগ্রাম বার্তার ৪০৯৬ অক্ষর সীমার ভেতরে থাকতে নোট ছোট করা হয়


def release_card(rel_id, when, note, lang="bn"):
    """আপডেটের নোটিশ ও বিস্তারিত। note সাধারণ লেখা; এখানে এস্কেপ হয় ও সীমা মানে।"""
    if note and len(note) > NOTE_LIMIT:
        note = note[:NOTE_LIMIT].rstrip() + "…"
    if lang == "en":
        note_html = h(note) if note else "No details were provided."
        body = f"🕒 {h(when)}\n\n{note_html}"
        return panel_card("🆕", f"New update · #{rel_id}", body,
                          hint="The bot is now running the new version.", lang=lang)
    note_html = h(note) if note else "বিস্তারিত দেওয়া হয়নি।"
    body = f"🕒 {h(when)}\n\n{note_html}"
    return panel_card("🆕", f"নতুন আপডেট · #{rel_id}", body,
                      hint="বট এখন নতুন সংস্করণে চলছে।", lang=lang)


def restore_card(users, orders, services, lang="bn"):
    if lang == "en":
        body = (f"👥 Users  <b>{users}</b>\n"
                f"🧾 Orders  <b>{orders}</b>\n"
                f"🛍 Services  <b>{services}</b>")
        return panel_card("✅", "Data restored", body,
                          hint="Users, balances, services and orders are back. Data created after the backup is not included.",
                          lang=lang)
    body = (f"👥 ইউজার  <b>{users}</b>\n"
            f"🧾 অর্ডার  <b>{orders}</b>\n"
            f"🛍 সার্ভিস  <b>{services}</b>")
    return panel_card("✅", "ডাটা ফিরে এসেছে", body,
                      hint="ইউজার, ব্যালেন্স, সার্ভিস ও অর্ডার ফিরে এসেছে। ব্যাকআপের পরের নতুন ডাটা এতে নেই।",
                      lang=lang)


def sync_prices(items, markup_pct, only=None):
    """দাম = প্যানেল রেট × (১ + মার্কআপ%)। রেট ০ বা না থাকা সার্ভিস বাদ যায়।
    only দিলে শুধু সেই আইডিগুলো (অটো-যোগের জন্য)।"""
    mult = 1 + float(markup_pct) / 100
    keys = list(items) if only is None else only
    out = {}
    for k in keys:
        s = items.get(k)
        if s and s["rate"] > 0:
            out[k] = round(s["rate"] * mult, 4)
    return out


def fits_telegram(text, limit=4096):
    """টেলিগ্রাম বার্তার সীমা (৪০৯৬ অক্ষর) পার হয়েছে কিনা।"""
    return len(text) <= limit


# ============================================================
# আরও স্ক্রিন: ব্যালেন্স, জমা, অর্ডার তালিকা, সার্ভিস, অ্যাডমিন হোম
# ============================================================
ORDER_STATE = {  # কাঁচা অবস্থা -> (আইকন, বাংলা, English)
    "placed": ("🕒", "চলছে", "In progress"),
    "pending": ("🕒", "অপেক্ষমাণ", "Pending"),
    "processing": ("⚙️", "প্রসেস হচ্ছে", "Processing"),
    "in progress": ("🚀", "চলছে", "In progress"),
    "completed": ("✅", "সম্পন্ন", "Completed"),
    "partial": ("🟡", "আংশিক", "Partial"),
    "canceled": ("❌", "বাতিল", "Canceled"),
}


def order_state(raw, lang="bn"):
    icon, bn, en = ORDER_STATE.get(str(raw or "placed").lower(), ("📌", str(raw), str(raw)))
    return f"{icon} {pick(lang, bn, en)}"


def order_row(label, state_text, service, qty, cost_text):
    """অর্ডার তালিকার একটি সারি: নম্বর, দাম, অবস্থা, সার্ভিস ও পরিমাণ।"""
    return (f"🧾 <code>{h(label)}</code>  ·  <b>{h(cost_text)}</b>\n"
            f"   {h(state_text)}  ·  {h(service)} × {h(qty)}")


def balance_card(balance, deposits, spent, redeems, orders, vip_html, lang="bn"):
    if lang == "en":
        body = (f"💰 Balance  <b>{h(balance)}</b>\n"
                f"┈┈┈┈┈┈┈┈┈┈┈┈\n"
                f"📥 Added  {h(deposits)}\n📤 Spent  {h(spent)}\n🎁 Redeemed  {h(redeems)}\n"
                f"📦 Orders  <b>{orders}</b>\n{vip_html}")
        return panel_card("💳", "My account", body, hint="Tap ➕ Add funds to top up.", lang=lang)
    body = (f"💰 ব্যালেন্স  <b>{h(balance)}</b>\n"
            f"┈┈┈┈┈┈┈┈┈┈┈┈\n"
            f"📥 মোট জমা  {h(deposits)}\n📤 মোট খরচ  {h(spent)}\n🎁 রিডিম থেকে  {h(redeems)}\n"
            f"📦 মোট অর্ডার  <b>{orders}</b>\n{vip_html}")
    return panel_card("💳", "আমার অ্যাকাউন্ট", body, hint="টাকা যোগ করতে ➕ বাটনে চাপুন।", lang=lang)


def deposit_card(contact, uid, lang="bn"):
    if lang == "en":
        body = ("1️⃣  Complete the payment\n2️⃣  Send your ID to support\n"
                "3️⃣  You will be notified once funds are added\n\n"
                f"{contact}\n🪪 Your ID: <code>{uid}</code>")
        return panel_card("➕", "Add funds", body, lang=lang)
    body = (f"১️⃣  পেমেন্ট সম্পন্ন করুন\n২️⃣  সাপোর্টে আপনার আইডি জানান\n"
            f"৩️⃣  ব্যালেন্স যোগ হলে বার্তা পাবেন\n\n{contact}\n🪪 আপনার আইডি: <code>{uid}</code>")
    return panel_card("➕", "টাকা যোগ করুন", body, lang=lang)


def orders_card(rows_html, lang="bn"):
    """rows_html: order_row() দিয়ে তৈরি সারির তালিকা।"""
    if lang == "en":
        return panel_card("📦", "My orders", "\n".join(rows_html), hint="Tap an order number for details.", lang=lang)
    return panel_card("📦", "আমার অর্ডার", "\n".join(rows_html), hint="বিস্তারিত দেখতে অর্ডার নম্বরে চাপুন।", lang=lang)


def service_card(title, rate_text, min_text, max_text, step_hint, icon="🛍", lang="bn"):
    if lang == "en":
        body = f"💎 Rate  <b>{h(rate_text)}</b> / 1000\n📉 Min  <b>{h(min_text)}</b>\n📈 Max  <b>{h(max_text)}</b>"
    else:
        body = f"💎 রেট  <b>{h(rate_text)}</b> / ১০০০\n📉 সর্বনিম্ন  <b>{h(min_text)}</b>\n📈 সর্বোচ্চ  <b>{h(max_text)}</b>"
    return panel_card(icon, title, body, hint=step_hint, lang=lang)


def admin_home_card(is_open, users, orders, today, spent, services, lang="bn"):
    status = "🟢 অর্ডার চালু আছে" if is_open else "🔴 অর্ডার বন্ধ আছে"
    body = (f"{status}\n┈┈┈┈┈┈┈┈┈┈┈┈\n"
            f"👥 ইউজার  <b>{users}</b>\n🧾 মোট অর্ডার  <b>{orders}</b>\n📅 আজ  <b>{today}</b>\n"
            f"💰 মোট বিক্রি  <b>{h(spent)}</b>\n🛍 চালু সার্ভিস  <b>{services}</b>")
    return panel_card("👑", "কন্ট্রোল সেন্টার", body, hint="একটি অপশন বেছে নিন।", lang=lang)
