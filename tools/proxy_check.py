"""Check whether Silver Palace's in-game browser follows the Windows proxy setting.

Runs a pass-through proxy (no certificate, no decryption) for a fixed time,
points the current user's Windows proxy at it, logs every host that is
requested through it, then restores the original proxy settings.

Usage: python tools/proxy_check.py [seconds]
"""
import asyncio
import ctypes
import sys
import winreg

from mitmproxy import http, options
from mitmproxy.tools.dump import DumpMaster

PORT = 8899
KEY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
VALUES = ("ProxyEnable", "ProxyServer", "ProxyOverride")


def read_proxy():
    saved = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        for name in VALUES:
            try:
                saved[name] = winreg.QueryValueEx(key, name)
            except FileNotFoundError:
                saved[name] = None
    return saved


def notify_proxy_change():
    wininet = ctypes.windll.wininet
    wininet.InternetSetOptionW(None, 39, None, 0)  # INTERNET_OPTION_SETTINGS_CHANGED
    wininet.InternetSetOptionW(None, 37, None, 0)  # INTERNET_OPTION_REFRESH


def write_proxy(values):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
        for name, value in values.items():
            if value is None:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
            else:
                winreg.SetValueEx(key, name, 0, value[1], value[0])
    notify_proxy_change()


class HostLogger:
    def __init__(self):
        self.seen = set()

    def http_connect(self, flow: http.HTTPFlow):
        self._log(f"{flow.request.host}:{flow.request.port}")

    def request(self, flow: http.HTTPFlow):
        self._log(f"{flow.request.host}:{flow.request.port} (plain http)")

    def _log(self, host):
        if host not in self.seen:
            self.seen.add(host)
            print(f"  seen: {host}", flush=True)


async def run(seconds):
    opts = options.Options(listen_host="127.0.0.1", listen_port=PORT, ignore_hosts=[".*"])
    master = DumpMaster(opts, with_termlog=False, with_dumper=False)
    logger = HostLogger()
    master.addons.add(logger)
    asyncio.get_running_loop().call_later(seconds, master.shutdown)
    await master.run()
    return logger.seen


def main():
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 180
    original = read_proxy()
    print(f"Original proxy settings: {original}", flush=True)
    try:
        write_proxy({
            "ProxyEnable": (1, winreg.REG_DWORD),
            "ProxyServer": (f"127.0.0.1:{PORT}", winreg.REG_SZ),
            "ProxyOverride": ("<local>", winreg.REG_SZ),
        })
        print(f"Proxy on at 127.0.0.1:{PORT} for {seconds}s. Open Revelation Records in the game now.", flush=True)
        seen = asyncio.run(run(seconds))
    finally:
        write_proxy(original)
        print(f"Restored proxy settings: {read_proxy()}", flush=True)

    hits = sorted(h for h in seen if "silverpalacegame" in h)
    print("\nRESULT:", "in-game browser USES the system proxy" if any("gacha" in h for h in hits)
          else "no gacha traffic seen through the proxy")
    for h in hits:
        print("  ", h)


if __name__ == "__main__":
    main()
