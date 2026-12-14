"""Windows per-user proxy and certificate helpers.

The original proxy settings are written to a backup file before they are changed,
so if the exporter is killed, the next run restores them first.
"""
import ctypes
import json
import subprocess
import winreg
from pathlib import Path

KEY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
VALUES = ("ProxyEnable", "ProxyServer", "ProxyOverride")


def _notify():
    wininet = ctypes.windll.wininet
    wininet.InternetSetOptionW(None, 39, None, 0)  # INTERNET_OPTION_SETTINGS_CHANGED
    wininet.InternetSetOptionW(None, 37, None, 0)  # INTERNET_OPTION_REFRESH


def read_settings():
    saved = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        for name in VALUES:
            try:
                value, kind = winreg.QueryValueEx(key, name)
                saved[name] = [value, kind]
            except FileNotFoundError:
                saved[name] = None
    return saved


def write_settings(values):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
        for name, value in values.items():
            if value is None:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
            else:
                winreg.SetValueEx(key, name, 0, value[1], value[0])
    _notify()


class SystemProxy:
    def __init__(self, backup_file: Path):
        self.backup_file = backup_file

    def recover(self) -> bool:
        """Restore settings left behind by a run that did not exit cleanly."""
        if self.backup_file.exists():
            write_settings(json.loads(self.backup_file.read_text(encoding="utf-8")))
            self.backup_file.unlink()
            return True
        return False

    def enable(self, port: int):
        self.backup_file.parent.mkdir(parents=True, exist_ok=True)
        self.backup_file.write_text(json.dumps(read_settings()), encoding="utf-8")
        write_settings({
            "ProxyEnable": [1, winreg.REG_DWORD],
            "ProxyServer": [f"127.0.0.1:{port}", winreg.REG_SZ],
            "ProxyOverride": ["<local>", winreg.REG_SZ],
        })

    def restore(self):
        self.recover()


def cert_thumbprint(cer_path: Path) -> str:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes

    cert = x509.load_pem_x509_certificate(cer_path.read_bytes())
    return cert.fingerprint(hashes.SHA1()).hex().upper()


def _certutil(*args) -> bool:
    result = subprocess.run(["certutil", "-user", *args], capture_output=True, text=True)
    return result.returncode == 0


def cert_installed(thumbprint: str) -> bool:
    return _certutil("-store", "Root", thumbprint)


def install_cert(cer_path: Path) -> bool:
    # Windows shows its own confirmation dialog for the current user's Root store.
    return _certutil("-addstore", "Root", str(cer_path))


def remove_cert(thumbprint: str) -> bool:
    return _certutil("-delstore", "Root", thumbprint)
