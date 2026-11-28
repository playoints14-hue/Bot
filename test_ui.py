"""ui.py-র লোডিং ফ্রেম ও কার্ডের টেস্ট। টেলিগ্রাম ছাড়াই চলে।"""
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

import ui  # noqa: E402

PCT = re.compile(r"(\d+)%")


def pct_of(frame):
    m = PCT.search(frame)
    return int(m.group(1)) if m else None


def balanced(text):
    """Telegram HTML-এর ট্যাগগুলো খোলা-বন্ধ মিলছে কিনা।"""
    for tag in ("b", "i", "code", "blockquote"):
        if text.count(f"<{tag}>") != text.count(f"</{tag}>"):
            return False
    return True


class FlowTests(unittest.TestCase):
    def test_every_flow_has_steps_plus_done_frame(self):
        for kind, (_, steps) in ui.FLOWS.items():
            with self.subTest(kind=kind):
                frames = ui.flow_frames(kind, "bn", "BRAND")
                self.assertEqual(len(frames), len(steps) + 1)

    def test_progress_never_goes_backwards_and_ends_at_100(self):
        for kind in ui.FLOWS:
            with self.subTest(kind=kind):
                frames = ui.flow_frames(kind, "en", None)
                pcts = [pct_of(f) for f in frames]
                self.assertEqual(pcts[-1], 100)
                self.assertEqual(pcts, sorted(pcts))

    def test_intermediate_frames_stay_below_100(self):
        frames = ui.flow_frames("order", "bn", None)
        for f in frames[:-1]:
            self.assertLess(pct_of(f), 100)

    def test_done_frame_has_all_checks_and_no_spinner_step(self):
        last = ui.flow_frames("update", "bn", None)[-1]
        self.assertIn("✅", last)
        self.assertEqual(last.count(ui.CHECK), len(ui.FLOWS["update"][1]))

    def test_steps_are_checked_in_order(self):
        frames = ui.flow_frames("order", "en", None)
        mid = frames[2]  # দ্বিতীয় ধাপ চলছে
        self.assertEqual(mid.count(ui.CHECK), 2)

    def test_frame_shows_step_counter(self):
        frames = ui.flow_frames("order", "bn", None)
        self.assertIn("ধাপ 2/4", frames[1])
        self.assertIn("Step 1/4", ui.flow_frames("order", "en", None)[0])
        self.assertNotIn("ধাপ", frames[-1])  # সম্পন্ন ফ্রেমে ধাপ-গণনা নেই

    def test_spinner_changes_between_ticks(self):
        a = ui.hold_frame("order", "bn", None, 0)
        b = ui.hold_frame("order", "bn", None, 1)
        self.assertNotEqual(a, b)

    def test_error_frame_is_marked_and_has_no_completion(self):
        f = ui.error_frame("restore", "en", None)
        self.assertIn("⚠️", f)
        self.assertNotIn("100%", f)
        self.assertNotIn("✅", f)

    def test_bengali_and_english_titles_differ(self):
        bn = ui.flow_frames("order", "bn", None)[0]
        en = ui.flow_frames("order", "en", None)[0]
        self.assertNotEqual(bn, en)
        self.assertIn("Placing your order", en)

    def test_brand_is_escaped_and_defaults(self):
        self.assertIn(ui.BRAND_FALLBACK, ui.flow_frames("redeem", "bn", None)[0])
        f = ui.flow_frames("redeem", "bn", "<b>x</b>")[0]
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", f)
        self.assertNotIn("<b>x</b>", f)


class BarTests(unittest.TestCase):
    def test_bar_width_is_fixed(self):
        for pct in (-5, 0, 1, 50, 99, 100, 250):
            self.assertEqual(len(ui.bar(pct)), ui.BAR_CELLS)

    def test_bar_fill_matches_percent(self):
        self.assertEqual(ui.bar(0), "▱" * ui.BAR_CELLS)
        self.assertEqual(ui.bar(100), "▰" * ui.BAR_CELLS)


class CardTests(unittest.TestCase):
    def test_release_note_is_escaped(self):
        bad = "<script>alert(1)</script> & more"
        text = ui.release_card(7, "1 Jan", bad, "bn")
        self.assertNotIn("<script>", text)
        self.assertIn("&lt;script&gt;", text)
        self.assertIn("&amp; more", text)

    def test_release_without_note_has_fallback(self):
        self.assertIn("বিস্তারিত দেওয়া হয়নি", ui.release_card(1, "x", None, "bn"))
        self.assertIn("No details", ui.release_card(1, "x", None, "en"))

    def test_welcome_card_uses_language_and_escapes_name(self):
        bn = ui.welcome_card("SP", "<i>Tom</i>", 42, "৳10", 3, "🥉 Bronze", "bn")
        en = ui.welcome_card("SP", "Tom", 42, "৳10", 3, "🥉 Bronze", "en")
        self.assertIn("স্বাগতম", bn)
        self.assertIn("Welcome back", en)
        self.assertIn("&lt;i&gt;Tom&lt;/i&gt;", bn)
        self.assertTrue(balanced(bn) and balanced(en))

    def test_order_success_card_contains_key_fields(self):
        text = ui.order_success_card("SP000123", "telegram", "Views", 1000, "৳5", "৳40",
                                     "29 Nov 2026, 10:00 AM (BD)", "bn")
        for needle in ("SP000123", "Views", "1000", "৳5", "৳40"):
            self.assertIn(needle, text)
        self.assertTrue(balanced(text))

    def test_restore_card_reports_counts(self):
        text = ui.restore_card(3, 31, 12, "bn")
        self.assertIn("<b>3</b>", text)
        self.assertIn("<b>31</b>", text)
        self.assertIn("<b>12</b>", text)

    def test_all_frames_fit_telegram_limit(self):
        long_note = "পরীক্ষা " * 600
        for kind in ui.FLOWS:
            for lang in ("bn", "en"):
                for f in ui.flow_frames(kind, lang, "A" * 200):
                    self.assertTrue(ui.fits_telegram(f))
        # খুব লম্বা নোটও সীমার ভেতরে থাকে
        self.assertTrue(ui.fits_telegram(ui.release_card(1, "x", long_note * 5, "bn")))
        self.assertTrue(ui.fits_telegram(ui.release_card(1, "x", long_note * 5, "en")))

    def test_all_frames_have_balanced_tags(self):
        for kind in ui.FLOWS:
            for lang in ("bn", "en"):
                for f in ui.flow_frames(kind, lang, None):
                    self.assertTrue(balanced(f), f)


class SyncPriceTests(unittest.TestCase):
    ITEMS = {
        "101": {"id": "101", "name": "Views", "cat": "Telegram", "rate": 2.0, "min": 100, "max": 10000, "drip": 0},
        "102": {"id": "102", "name": "Likes", "cat": "Telegram", "rate": 0, "min": 10, "max": 500, "drip": 0},
        "201": {"id": "201", "name": "Followers", "cat": "Instagram", "rate": 5.5, "min": 50, "max": 1000, "drip": 1},
    }

    def test_markup_applied_to_panel_rate(self):
        prices = ui.sync_prices(self.ITEMS, 50)
        self.assertEqual(prices["101"], 3.0)
        self.assertEqual(prices["201"], 8.25)

    def test_zero_rate_service_is_skipped(self):
        self.assertNotIn("102", ui.sync_prices(self.ITEMS, 50))

    def test_zero_markup_keeps_rate(self):
        self.assertEqual(ui.sync_prices(self.ITEMS, 0)["101"], 2.0)

    def test_only_limits_to_given_ids(self):
        self.assertEqual(set(ui.sync_prices(self.ITEMS, 10, only=["201"])), {"201"})

    def test_unknown_id_in_only_is_ignored(self):
        self.assertEqual(ui.sync_prices(self.ITEMS, 10, only=["999"]), {})


class NewScreenTests(unittest.TestCase):
    def test_balance_card_escapes_and_balances(self):
        t = ui.balance_card("৳<40>", "৳500", "৳460", "৳0", 3, "🏅 x", "bn")
        self.assertIn("&lt;40&gt;", t)
        self.assertTrue(balanced(t))
        self.assertIn("আমার অ্যাকাউন্ট", t)
        self.assertIn("My account", ui.balance_card("৳1", "৳1", "৳0", "৳0", 0, "", "en"))

    def test_order_row_escapes_service_name(self):
        r = ui.order_row("SP000001", "✅ সম্পন্ন", "<script>", 100, "৳5")
        self.assertNotIn("<script>", r)
        self.assertTrue(balanced(r))

    def test_order_state_known_and_unknown(self):
        self.assertIn("সম্পন্ন", ui.order_state("completed"))
        self.assertIn("Completed", ui.order_state("Completed", "en"))
        self.assertIn("weird", ui.order_state("weird"))

    def test_service_card_has_limits(self):
        t = ui.service_card("Telegram · Views", "৳5", "100", "10000", "step", "🛍", "bn")
        self.assertIn("<b>৳5</b>", t)
        self.assertIn("10000", t)
        self.assertTrue(balanced(t))

    def test_admin_home_status_switches(self):
        self.assertIn("চালু", ui.admin_home_card(True, 3, 31, 0, "৳1", 12))
        self.assertIn("বন্ধ", ui.admin_home_card(False, 3, 31, 0, "৳1", 12))

    def test_new_cards_fit_limit(self):
        for t in (ui.balance_card("৳1", "৳1", "৳0", "৳0", 0, "", "bn"),
                  ui.deposit_card("@sup", 1, "bn"),
                  ui.orders_card([ui.order_row("SP1", "✅", "x", 1, "৳1")] * 10, "en")):
            self.assertTrue(ui.fits_telegram(t))
            self.assertTrue(balanced(t))


if __name__ == "__main__":
    unittest.main()
