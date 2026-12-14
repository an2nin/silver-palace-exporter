"""Offline tests: no network, no proxy, no certificate changes.

Run with:  python -m unittest discover tests
"""
import json
import re
import tempfile
import unittest
from pathlib import Path

from silver_palace_exporter import __main__ as cli
from silver_palace_exporter import capture

capture.time.sleep = lambda _seconds: None

PAGES = {
    1: {"code": 0, "data": {"total_page": 3, "next_cursor": "c2", "log_data": [
        {"item_name": "A", "level": 3, "date": "2026-12-14 11:25:53", "user_id": "SECRET"}]}},
    2: {"code": 0, "data": {"next_cursor": "c3", "log_data": [
        {"item_name": "B", "level": 0, "date": "2026-12-14 11:25:53"}]}},
    3: {"code": 0, "data": {"next_cursor": "", "log_data": [
        {"item_name": "C", "level": 4, "date": "2026-12-14 11:25:17"}]}},
}


def make_session(pool="4001"):
    session = capture.Session(pool_id=pool, region="asia", world_id="976", role_id="123", lang="c_en")
    session.token, session.list_url = "token", "https://example.invalid/list"
    return session


class Collector:
    def __init__(self):
        self.calls = []

    def __call__(self, session, records, complete):
        self.calls.append((session, records, complete))


class CaptureTests(unittest.TestCase):
    def test_follows_cursor_through_all_pages(self):
        requested = []
        out = Collector()
        cap = capture.GachaCapture(out)
        cap._fetch = lambda s, page, cursor: (requested.append((page, cursor)), PAGES[page])[1]
        cap._download(make_session())

        self.assertEqual(requested, [(1, ""), (2, "c2"), (3, "c3")])
        _, records, complete = out.calls[0]
        self.assertTrue(complete)
        self.assertEqual([r["item_name"] for r in records], ["A", "B", "C"])

    def test_strips_account_fields(self):
        out = Collector()
        cap = capture.GachaCapture(out)
        cap._fetch = lambda s, page, cursor: PAGES[page]
        cap._download(make_session())
        self.assertFalse(any("user_id" in r for r in out.calls[0][1]))

    def test_server_error_marks_export_incomplete(self):
        out = Collector()
        cap = capture.GachaCapture(out)
        cap._fetch = lambda s, page, cursor: PAGES[1] if page == 1 else {"code": 1, "desc": "gacha_login_expired"}
        cap._download(make_session())
        _, records, complete = out.calls[0]
        self.assertFalse(complete)
        self.assertEqual(len(records), 1)

    def test_reads_token_and_list_url_from_page(self):
        html = '<script>window.GACHA_LIST_URL = "/server/index.php/gacha/get_list";' \
               ' window.GACHA_ACCESS_TOKEN = "abc.def";</script>'
        self.assertEqual(capture.TOKEN_RE.search(html).group(1), "abc.def")
        self.assertEqual(capture.LIST_RE.search(html).group(1), "/server/index.php/gacha/get_list")

    def test_only_records_site_is_decrypted(self):
        allow = re.compile(cli.ALLOW_HOSTS[0])
        self.assertTrue(allow.match("pd-release-asia-gacha.silverpalacegame.com:443"))
        self.assertFalse(allow.match("pd-release-asia-gatesvr04.silverpalacegame.com:30044"))
        self.assertFalse(allow.match("silverpalacegame.com:443"))
        self.assertFalse(allow.match("gacha.silverpalacegame.com.evil.example:443"))
        self.assertFalse(allow.match("www.youtube.com:443"))


class ExporterTests(unittest.TestCase):
    def test_reopening_a_banner_replaces_its_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            exporter = cli.Exporter(Path(tmp))
            first = make_session()
            exporter(first, [{"item_name": "A"}], True)
            old_file = exporter.by_pool["4001"]
            # Force a different file name for the second export
            exporter.by_pool["4001"] = old_file.rename(old_file.with_name("older.json"))
            exporter(make_session(), [{"item_name": "A"}, {"item_name": "B"}], True)

            files = list(Path(tmp).glob("*.json"))
            self.assertEqual(len(files), 1)
            doc = json.loads(files[0].read_text(encoding="utf-8"))
            self.assertEqual(doc["count"], 2)
            self.assertEqual(doc["pool_id"], "4001")
            self.assertTrue(doc["complete"])
            self.assertNotIn("token", json.dumps(doc))


if __name__ == "__main__":
    unittest.main()
