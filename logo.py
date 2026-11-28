"""ক্যাটাগরির জন্য স্বয়ংক্রিয় লোগো (PNG)। Pillow লাগে (requirements.txt-এ আছে)।"""
import hashlib
import io

from PIL import Image, ImageDraw, ImageFont

PALETTE = [
    (37, 99, 235), (16, 185, 129), (245, 158, 11), (239, 68, 68),
    (139, 92, 246), (236, 72, 153), (14, 165, 233), (20, 184, 166),
]


def _initials(name):
    """ইংরেজি অক্ষর থেকে প্রথম দুটি। বাংলা বা অন্য ভাষা হলে 'SP'।"""
    letters = [c for c in name if c.isascii() and c.isalpha()]
    return "".join(letters[:2]).upper() or "SP"


def _font(size):
    try:
        return ImageFont.load_default(size=size)  # Pillow 10.1+
    except TypeError:
        return ImageFont.load_default()


def make_logo_png(name, size=512):
    """নাম থেকে স্থির রঙের বর্গাকার লোগো। একই নাম সবসময় একই রঙ পায়।"""
    color = PALETTE[int(hashlib.md5(name.encode("utf-8")).hexdigest(), 16) % len(PALETTE)]
    img = Image.new("RGB", (size, size), color)
    draw = ImageDraw.Draw(img)
    text = _initials(name)
    font = _font(size // 2)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    x = (size - (right - left)) / 2 - left
    y = (size - (bottom - top)) / 2 - top
    draw.text((x, y), text, font=font, fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    buf.name = "logo.png"
    return buf
