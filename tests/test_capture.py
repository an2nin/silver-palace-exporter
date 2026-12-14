"""Offline tests: no network, no proxy, no certificate changes.

Run with:  python -m unittest discover tests
"""
import json
import re
import tempfile
import unittest
from pathlib import Path

from silver_palace_exporter import __main__ as cli
from silver_palace_exporter import capture, store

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


def rec(name, date):
    return {"item_name": name, "date": date, "pool_type_name": "Debut Performance"}


class MergeTests(unittest.TestCase):
    OLD = [rec("C", "2026-12-10 10:00:00"), rec("B", "2026-06-01 10:00:00"), rec("A", "2026-05-01 10:00:00")]

    def test_complete_download_keeps_history_the_server_dropped(self):
        fresh = [rec("D", "2026-12-14 11:00:00"), rec("C", "2026-12-10 10:00:00"), rec("B", "2026-06-01 10:00:00")]
        merged = store.merge_records(self.OLD, fresh, complete=True)
        self.assertEqual([r["item_name"] for r in merged], ["D", "C", "B", "A"])

    def test_same_download_twice_adds_nothing(self):
        merged = store.merge_records(self.OLD, list(self.OLD), complete=True)
        self.assertEqual(merged, self.OLD)

    def test_incomplete_download_never_splits_a_ten_pull(self):
        stored = [rec(f"x{i}", "2026-12-14 11:25:53") for i in range(10)]
        fresh = [rec("new", "2026-12-14 12:00:00")] + stored[:4]  # stopped mid 10-pull
        merged = store.merge_records(stored, fresh, complete=False)
        self.assertEqual(len(merged), 11)
        self.assertEqual(merged[0]["item_name"], "new")

    def test_empty_download_keeps_stored(self):
        self.assertEqual(store.merge_records(self.OLD, [], complete=True), self.OLD)


class PlayerStoreTests(unittest.TestCase):
    def test_one_file_per_player_with_all_banners(self):
        with tempfile.TemporaryDirectory() as tmp:
            ps = store.PlayerStore(Path(tmp))
            ps.save(make_session("4001"), [rec("A", "2026-12-14 11:25:53")], True)
            ps.save(make_session("1001"), [{"item_name": "Alf", "date": "2026-12-14 11:24:32",
                                            "pool_type_name": "Standard Repertoire"}], True)
            ps.save(make_session("4001"), [rec("B", "2026-12-14 12:00:00"), rec("A", "2026-12-14 11:25:53")], True)

            files = list(Path(tmp).glob("*.json"))
            self.assertEqual([f.name for f in files], ["SilverPalace_123.json"])
            doc = json.loads(files[0].read_text(encoding="utf-8"))
            self.assertEqual(doc["format_version"], 2)
            self.assertEqual(sorted(doc["banners"]), ["1001", "4001"])
            self.assertEqual(doc["banners"]["4001"]["count"], 2)
            self.assertEqual(doc["banners"]["1001"]["name"], "Standard Repertoire")
            self.assertNotIn("token", json.dumps(doc))

    def test_imports_files_from_version_0_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = {"format_version": 1, "role_id": "123", "pool_id": "4001", "complete": True,
                   "exported_at": "2026-12-14T04:05:57+00:00", "records": [rec("A", "2026-05-01 10:00:00")]}
            (Path(tmp) / "SilverPalace_123_4001_20261214_100557.json").write_text(json.dumps(old), encoding="utf-8")
            ps = store.PlayerStore(Path(tmp))
            ps.save(make_session("4001"), [rec("B", "2026-12-14 12:00:00")], True)
            doc = json.loads((Path(tmp) / "SilverPalace_123.json").read_text(encoding="utf-8"))
            self.assertEqual([r["item_name"] for r in doc["banners"]["4001"]["records"]], ["B", "A"])


if __name__ == "__main__":
    unittest.main()
