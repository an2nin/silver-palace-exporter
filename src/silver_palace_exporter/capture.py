"""mitmproxy addon: picks up the records page's access token and downloads every page.

Flow, per banner:
  1. The game opens /gacha/redirect?...&pool_id=<banner>&ticket=...&sign=...
  2. The server answers with the records page, which carries an access token bound to
     that player and banner, plus the address of the list API.
  3. We call GET <list api>?page=N&cursor=C with "Authorization: Bearer <token>"
     until there are no more pages.

Only *-gacha.silverpalacegame.com is decrypted (see ALLOW_HOSTS in __main__).
"""
import json
import re
import threading
import time
import urllib.parse
import urllib.request

from mitmproxy import http

GACHA_HOST = re.compile(r"(^|\.)[a-z0-9-]*gacha\.silverpalacegame\.com$", re.I)
TOKEN_RE = re.compile(r"GACHA_ACCESS_TOKEN\s*[=:]\s*[\"'`]([^\"'`]+)[\"'`]")
LIST_RE = re.compile(r"GACHA_LIST_URL\s*[=:]\s*[\"'`]([^\"'`]+)[\"'`]")

# Fields that identify the account or session; never written to exports.
SENSITIVE = {"ticket", "sign", "token", "access_token", "udid", "user_id", "openid", "device_id"}

# A direct opener: the system proxy points at us, so don't route our own requests through it.
DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))
USER_AGENT = "silver-palace-exporter"


class Session:
    """One opened banner: what the redirect told us, plus what the page gave us."""

    def __init__(self, pool_id=None, region=None, world_id=None, role_id=None, lang=None):
        self.pool_id = pool_id
        self.region = region
        self.world_id = world_id
        self.role_id = role_id
        self.lang = lang
        self.token = None
        self.list_url = None


class GachaCapture:
    def __init__(self, on_export):
        self.on_export = on_export
        self.pending = Session()
        self.lock = threading.Lock()
        self.started_tokens = set()

    # --- mitmproxy hooks -------------------------------------------------

    def request(self, flow: http.HTTPFlow):
        if not GACHA_HOST.search(flow.request.pretty_host):
            return

        if flow.request.path.startswith("/gacha/redirect"):
            q = flow.request.query
            with self.lock:
                self.pending = Session(
                    pool_id=q.get("pool_id"), region=q.get("region"),
                    world_id=q.get("world_id"), role_id=q.get("role_id"), lang=q.get("lang"),
                )
            print(f"\n[+] Records page opened for banner {q.get('pool_id')}", flush=True)
            return

        # The page's own list request carries the token: the most reliable place to read it.
        auth = flow.request.headers.get("authorization", "")
        if auth.lower().startswith("bearer ") and len(auth) > 7:
            self._start(auth[7:].strip(), flow.request.url.split("?", 1)[0])

    def response(self, flow: http.HTTPFlow):
        if not GACHA_HOST.search(flow.request.pretty_host) or not flow.response:
            return
        if "html" not in flow.response.headers.get("content-type", ""):
            return
        text = flow.response.get_text(strict=False) or ""
        token = TOKEN_RE.search(text)
        list_url = LIST_RE.search(text)
        if token and list_url:
            self._start(token.group(1), urllib.parse.urljoin(flow.request.url, list_url.group(1)))

    # --- download --------------------------------------------------------

    def _start(self, token, list_url):
        with self.lock:
            if token in self.started_tokens:
                return
            self.started_tokens.add(token)
            session = self.pending
            session.token, session.list_url = token, list_url
            self.pending = Session()
        threading.Thread(target=self._download, args=(session,), daemon=True).start()

    def _fetch(self, session, page, cursor):
        params = urllib.parse.urlencode({"page": page, "cursor": cursor, "t": int(time.time() * 1000)})
        req = urllib.request.Request(
            f"{session.list_url}?{params}",
            headers={
                "Authorization": f"Bearer {session.token}",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
        )
        with DIRECT.open(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _download(self, session):
        records, page, cursor, total = [], 1, "", 1
        label = session.pool_id or "unknown"
        complete = False
        try:
            while page <= total:
                payload = self._fetch(session, page, cursor)
                if payload.get("code") != 0 or not payload.get("data"):
                    msg = payload.get("desc") or payload.get("message") or payload.get("code")
                    print(f"[!] Banner {label}: server refused page {page} ({msg}).", flush=True)
                    break
                data = payload["data"]
                if page == 1:
                    total = max(1, int(data.get("total_page") or 1))
                rows = data.get("log_data") or []
                records.extend({k: v for k, v in r.items() if k not in SENSITIVE} for r in rows)
                print(f"    banner {label}: page {page}/{total} ({len(rows)} records)", flush=True)
                if not rows or data.get("next_cursor") in (None, "") or page >= total:
                    complete = True
                    break
                cursor = str(data["next_cursor"])
                page += 1
                time.sleep(0.3)  # be gentle with the server
        except Exception as exc:  # network errors, bad JSON
            print(f"[!] Banner {label}: download failed: {exc}", flush=True)

        if not complete:
            print(f"[!] Banner {label}: export is incomplete. Reopen this banner in the game to retry.",
                  flush=True)
        self.on_export(session, records, complete)
