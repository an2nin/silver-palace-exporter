"""Silver Palace Revelation (pull) history exporter.

1. Installs a local certificate for the current Windows user (Windows asks you to confirm).
2. Points the Windows proxy at a local proxy that decrypts ONLY the game's records site
   (*-gacha.silverpalacegame.com). All other traffic, including the game itself, passes
   through untouched.
3. Open Revelation Records in the game and view each banner. Every banner you open is
   downloaded in full and written to the exports folder.
4. Press Ctrl+C to finish. The proxy setting is restored and you are asked whether to
   remove the certificate.
"""
import argparse
import asyncio
import datetime as dt
import json
import os
import sys
import threading
from pathlib import Path

from . import __version__

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "silver-palace-exporter"
CONF_DIR = APP_DIR / "mitmproxy"  # our own CA, separate from any other mitmproxy install
BACKUP_FILE = APP_DIR / "proxy-backup.json"
ACCEPTED_FILE = APP_DIR / "notice-accepted"
ALLOW_HOSTS = [r"^([a-z0-9-]+\.)*[a-z0-9-]*gacha\.silverpalacegame\.com(:\d+)?$"]

NOTICE = """\
silver-palace-exporter is an unofficial, community-made tool. It is not affiliated with,
endorsed by, or supported by Happy Elements or the Silver Palace team.

While it runs, it will:
  * install a certificate in YOUR Windows user's trusted root store (Windows asks first),
  * point your Windows proxy setting at itself until you press Ctrl+C,
  * decrypt only the game's records site (*-gacha.silverpalacegame.com).

It does not read or modify the game, its files or its memory. Using third-party tools may
still be against the game's Terms of Service. You use it at your own risk; the authors
accept no responsibility for any consequences, including action against your account.
Read the README for details.
"""


class Exporter:
    def __init__(self, out_dir: Path):
        self.out_dir = out_dir
        self.lock = threading.Lock()
        self.by_pool = {}

    def __call__(self, session, records, complete):
        now = dt.datetime.now()
        pool = session.pool_id or "unknown"
        doc = {
            "game": "silver_palace",
            "exporter": "silver-palace-exporter",
            "exporter_version": __version__,
            "format_version": 1,
            "exported_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "region": session.region,
            "world_id": session.world_id,
            "role_id": session.role_id,
            "lang": session.lang,
            "pool_id": pool,
            "complete": complete,
            "count": len(records),
            "records": records,
        }
        self.out_dir.mkdir(parents=True, exist_ok=True)
        name = f"SilverPalace_{session.role_id or 'player'}_{pool}_{now:%Y%m%d_%H%M%S}.json"
        path = self.out_dir / name
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

        with self.lock:
            # Reopening a banner in the same run replaces its earlier file.
            previous = self.by_pool.get(pool)
            if previous and previous != path and previous.exists():
                previous.unlink()
            self.by_pool[pool] = path
        print(f"[ok] Banner {pool}: {len(records)} records -> {path}", flush=True)


def ensure_ca() -> Path:
    """Create this install's own CA on first use and return its public .cer path."""
    from mitmproxy.certs import CertStore

    CONF_DIR.mkdir(parents=True, exist_ok=True)
    CertStore.from_store(str(CONF_DIR), "mitmproxy", 2048)
    return CONF_DIR / "mitmproxy-ca-cert.cer"


async def serve(port, addon):
    from mitmproxy import options
    from mitmproxy.tools.dump import DumpMaster

    opts = options.Options(listen_host="127.0.0.1", listen_port=port,
                           allow_hosts=ALLOW_HOSTS, confdir=str(CONF_DIR))
    master = DumpMaster(opts, with_termlog=False, with_dumper=False)
    master.addons.add(addon)
    await master.run()


def ask(question) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def accept_notice() -> bool:
    if ACCEPTED_FILE.exists():
        return True
    print(NOTICE)
    if not ask("Do you understand and want to continue?"):
        return False
    APP_DIR.mkdir(parents=True, exist_ok=True)
    ACCEPTED_FILE.write_text(__version__, encoding="utf-8")
    return True


def uninstall():
    """Remove the certificate and this tool's data folder."""
    from . import winproxy

    cer = CONF_DIR / "mitmproxy-ca-cert.cer"
    if cer.exists():
        thumb = winproxy.cert_thumbprint(cer)
        if winproxy.cert_installed(thumb):
            print("Certificate removed." if winproxy.remove_cert(thumb) else "Could not remove the certificate.")
    if BACKUP_FILE.exists():
        winproxy.SystemProxy(BACKUP_FILE).recover()
        print("Proxy setting restored.")
    import shutil

    shutil.rmtree(APP_DIR, ignore_errors=True)
    print(f"Deleted {APP_DIR}")


def main():
    parser = argparse.ArgumentParser(
        prog="silver-palace-exporter",
        description="Exports your Silver Palace Revelation (pull) history to JSON.",
    )
    parser.add_argument("--port", type=int, default=8899, help="local proxy port (default 8899)")
    parser.add_argument("--out", type=Path, default=Path("exports"), help="export folder (default ./exports)")
    parser.add_argument("--keep-cert", action="store_true", help="don't offer to remove the certificate on exit")
    parser.add_argument("--uninstall", action="store_true",
                        help="remove the certificate and all data this tool stored, then exit")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args()

    if sys.platform != "win32":
        sys.exit("silver-palace-exporter only runs on Windows.")

    from . import winproxy
    from .capture import GachaCapture

    if args.uninstall:
        uninstall()
        return

    print(f"silver-palace-exporter {__version__}\n")
    if not accept_notice():
        sys.exit("Cancelled. Nothing was changed.")

    proxy = winproxy.SystemProxy(BACKUP_FILE)
    if proxy.recover():
        print("Restored proxy settings left over from a previous run.")

    cer = ensure_ca()
    thumb = winproxy.cert_thumbprint(cer)
    if not winproxy.cert_installed(thumb):
        print("Installing this tool's certificate for your Windows user.")
        print("Windows will ask you to confirm. It is only used to read the game's records page.")
        if not winproxy.install_cert(cer):
            sys.exit("The certificate was not installed; the records page can't be read without it.")

    exporter = Exporter(args.out.resolve())
    proxy.enable(args.port)
    print(f"\nProxy running on 127.0.0.1:{args.port}.")
    print("Open Revelation Records in the game and view each banner you want to export.")
    print("Press Ctrl+C here when you are done.\n")
    try:
        asyncio.run(serve(args.port, GachaCapture(exporter)))
    except KeyboardInterrupt:
        pass
    finally:
        proxy.restore()
        print("\nProxy setting restored.")

    if exporter.by_pool:
        print(f"Exported {len(exporter.by_pool)} banner(s) to {exporter.out_dir}")
    else:
        print("No banners were exported. Make sure the records page loads while the exporter runs.")

    if not args.keep_cert and ask("Remove the certificate now? (It will be reinstalled next time.)"):
        print("Certificate removed." if winproxy.remove_cert(thumb) else "Could not remove the certificate.")


if __name__ == "__main__":
    main()
