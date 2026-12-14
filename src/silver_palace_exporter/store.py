"""One export file per player, holding every banner, merged across runs.

The server only keeps about 6 months of history and records have no IDs, so each banner's
records are merged by date (records are newest first):

* complete download:   all fresh records + stored records older than the oldest fresh one
* incomplete download: fresh records newer than where it stopped + stored records from
                       that date on (a 10-pull split across pages is never half-lost)
"""
import datetime as dt
import json
import os
import threading
from pathlib import Path

from . import __version__

FORMAT_VERSION = 2


def merge_records(stored, fresh, complete):
    """Merge one banner's records. Both lists are newest first."""
    if not fresh:
        return list(stored)
    cutoff = fresh[-1].get("date") or ""
    if complete:
        return list(fresh) + [r for r in stored if (r.get("date") or "") < cutoff]
    return [r for r in fresh if (r.get("date") or "") > cutoff] + \
           [r for r in stored if (r.get("date") or "") <= cutoff]


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


class PlayerStore:
    def __init__(self, out_dir: Path):
        self.out_dir = out_dir
        self.lock = threading.Lock()
        self.updated = {}  # role_id -> set of banners updated this run

    def path_for(self, role_id):
        return self.out_dir / f"SilverPalace_{role_id or 'player'}.json"

    def _load(self, path, role_id):
        if path.exists():
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
                if doc.get("format_version") == FORMAT_VERSION:
                    return doc
            except (OSError, ValueError):
                pass
            # Unreadable or unknown format: keep it aside rather than overwrite it
            path.replace(path.with_suffix(f".broken-{dt.datetime.now():%Y%m%d_%H%M%S}.json"))
        doc = {"banners": {}}
        self._import_v1_files(doc, role_id)
        return doc

    def _import_v1_files(self, doc, role_id):
        """Fold in per-banner files written by version 0.1.x (format_version 1), oldest first."""
        old = []
        for f in self.out_dir.glob(f"SilverPalace_{role_id or 'player'}_*_*.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if d.get("format_version") == 1 and str(d.get("role_id")) == str(role_id):
                old.append(d)
        for d in sorted(old, key=lambda d: d.get("exported_at") or ""):
            self._merge_banner(doc, str(d.get("pool_id")), d.get("records") or [],
                               bool(d.get("complete", True)), d.get("exported_at"))
        if old:
            print(f"    imported {len(old)} file(s) from an older version; you can delete them", flush=True)

    @staticmethod
    def _merge_banner(doc, pool, records, complete, when):
        banner = doc["banners"].get(pool, {"records": []})
        merged = merge_records(banner["records"], records, complete)
        name = next((r.get("pool_type_name") for r in merged if r.get("pool_type_name")), banner.get("name"))
        doc["banners"][pool] = {
            "name": name,
            "updated_at": when,
            "last_download_complete": complete,
            "count": len(merged),
            "records": merged,
        }
        return len(merged) - len(banner["records"])

    def save(self, session, records, complete):
        role_id = session.role_id
        pool = session.pool_id or "unknown"
        path = self.path_for(role_id)
        with self.lock:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            doc = self._load(path, role_id)
            added = self._merge_banner(doc, pool, records, complete, _now())
            doc.update({
                "game": "silver_palace",
                "exporter": "silver-palace-exporter",
                "exporter_version": __version__,
                "format_version": FORMAT_VERSION,
                "updated_at": _now(),
                "region": session.region or doc.get("region"),
                "world_id": session.world_id or doc.get("world_id"),
                "role_id": role_id,
                "lang": session.lang or doc.get("lang"),
            })
            # Stable key order: metadata first, banners last
            banners = doc.pop("banners")
            doc["banners"] = dict(sorted(banners.items()))

            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, path)
            self.updated.setdefault(role_id, set()).add(pool)

        total = doc["banners"][pool]["count"]
        change = f"{added:+d} new" if added else "no new records"
        print(f"[ok] Banner {pool}: {total} records ({change}) -> {path}", flush=True)
