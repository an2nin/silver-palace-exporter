# silver-palace-exporter

Exports your **Silver Palace** Revelation (pull) history to JSON files you can import into a
pull tracker.

> [!IMPORTANT]
> This is an **unofficial, community-made tool**. It is not affiliated with, endorsed by, or
> supported by Happy Elements or the Silver Palace team. Read the [Disclaimer](#disclaimer)
> before using it.

## Contents

- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Usage](#usage)
- [Export format](#export-format)
- [Security and privacy](#security-and-privacy)
- [Uninstalling](#uninstalling)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Disclaimer](#disclaimer)
- [License](#license)

## How it works

Silver Palace shows your pull history in a web page inside the game. Other exporters usually
read a link from the game's cache, but that doesn't work here:

- The records page is opened with a **single-use ticket**. The game spends it as soon as it
  opens the page, so a saved link is already dead.
- The game's own connection is encrypted with per-session keys, so passive packet capture
  can't read it either.

Instead, while you open the records page in the game, this tool runs a small local HTTPS proxy:

1. Windows' proxy setting points at the tool. The game's built-in browser follows that setting.
2. **Only the records site, `*-gacha.silverpalacegame.com`, is decrypted.** Everything else,
   including the game's own connection and your normal browsing, passes through untouched.
3. When the records page loads, the tool reads its access token, then downloads every page of
   that banner's history from the same API the page uses:
   `GET /server/index.php/gacha/get_list?page=<n>&cursor=<cursor>` with
   `Authorization: Bearer <token>`.
4. When you stop it, your proxy setting is restored.

The tool **never** reads, modifies or injects into the game, its files or its memory.

Each access token only works for the banner it was opened for. The server ignores any banner
parameter, so **you need to open each banner's records once** per run.

## Requirements

- Windows 10 or 11
- [Python 3.10 or newer](https://www.python.org/downloads/). Tick "Add python.exe to PATH" when
  installing.
- Silver Palace (global client). Tested with the Epic Games version, Asia region.

## Usage

1. Download or clone this repository.
2. Double-click **`run-exporter.cmd`**, or run `.\run-exporter.ps1` in PowerShell.
   The first run sets up a local Python environment, which takes a minute.
3. Read the notice and confirm. On first use, Windows asks you to trust the tool's certificate.
   Click **Yes**.
4. In the game, open **Revelation Records** and view each banner you want to export.
   Each banner only needs to load. You don't need to scroll through the pages.
5. Press **Ctrl+C** in the exporter window when you're done. Your proxy setting is restored,
   and you're asked whether to remove the certificate.

Your history is saved to `exports\SilverPalace_<role_id>.json`, one file per player with every
banner. Running again updates the same file.

Options:

| Option | Description |
| --- | --- |
| `--out <folder>` | Export folder (default `.\exports`) |
| `--port <port>` | Local proxy port (default `8899`) |
| `--keep-cert` | Don't offer to remove the certificate on exit |
| `--uninstall` | Remove the certificate and all data this tool stored, then exit |
| `--version` | Show the version |

## Export format

There is **one file per player**, `exports\SilverPalace_<role_id>.json`, holding every banner.
Each run updates it in place:

```json
{
  "game": "silver_palace",
  "exporter": "silver-palace-exporter",
  "exporter_version": "0.2.0",
  "format_version": 2,
  "updated_at": "2026-12-14T04:05:57+00:00",
  "region": "asia",
  "world_id": "976",
  "role_id": "1234567890",
  "lang": "c_en",
  "banners": {
    "4001": {
      "name": "Debut Performance",
      "updated_at": "2026-12-14T04:05:57+00:00",
      "last_download_complete": true,
      "count": 20,
      "records": [
        {
          "item_type_name": "Character",
          "item_name": "Argos",
          "level": 1,
          "pool_type_name": "Debut Performance",
          "date": "2026-12-14 11:25:53"
        }
      ]
    }
  }
}
```

- `banners` is keyed by `pool_id`. Banners you didn't open in a run are kept from earlier runs.
- `records` are newest first, in the order the server returns them.
- `level` is rarity: `0` normal, `1` purple, `2` purple (rate-up), `3` gold, `4` gold (rate-up).
- `date` is in your server's time zone, as shown in the game.
- `last_download_complete` is `false` if a page failed to download. Reopen that banner in the
  game to retry. Nothing already in the file is lost.
- Records have **no unique ID**, and every pull in a 10-pull shares the same `date`. Trackers
  should de-duplicate using the date plus the record's position in the list.

**History is kept beyond 6 months.** The server only returns about 6 months of history, and new
pulls can take about 1 hour to appear. Each run merges by date: the fresh download replaces
everything from its oldest record onwards, and older records already in the file are kept. Run
the exporter at least every few months and your full history builds up over time.

Files written by version 0.1.x (`SilverPalace_<role_id>_<pool_id>_<time>.json`) are imported
automatically the first time 0.2.0 writes the player file. After that you can delete them.

Known banners (`pool_id`): `1001` Standard Repertoire, `4001` Debut Performance. `1002`, `2001` and
`3001` also exist. Their names are filled in from the records once you have pulled on them.

## Security and privacy

Please read this before running the tool.

- **The certificate.** The tool creates its own certificate authority, unique to your install,
  and adds it to *your Windows user's* trusted root store. While installed, anything holding its
  private key could impersonate websites to your user account. The key is stored at
  `%APPDATA%\silver-palace-exporter\mitmproxy\` and never leaves your PC. Remove the certificate
  when you're done (the tool offers this on exit, or use `--uninstall`). Don't share that folder.
- **What is decrypted.** Only `*-gacha.silverpalacegame.com`. Other traffic is tunnelled through
  without decryption, but it does pass through the local proxy while the tool runs.
- **What is stored.** The tool does not save access tokens, tickets, signatures, device IDs or
  account IDs. Exports contain your in-game `role_id`, region, server and pull history. Only
  share exports with sites or people you trust.
- **What is sent.** Only requests to the game's own records API, using your own token. Nothing
  is sent anywhere else.
- **Proxy safety.** Your original proxy settings are backed up to
  `%APPDATA%\silver-palace-exporter\proxy-backup.json` before they're changed. If the tool is
  closed without cleaning up, the next run, or `--uninstall`, restores them.

## Uninstalling

```powershell
.\run-exporter.ps1 --uninstall
```

This removes the certificate, restores your proxy setting if needed, and deletes
`%APPDATA%\silver-palace-exporter`. Then delete this folder.

## Troubleshooting

**The records page shows a connection or certificate error.** The certificate wasn't trusted.
Run the tool again and accept the Windows prompt. If it still fails, run `--uninstall`, then
try again.

**Nothing happens when I open the records.** Make sure the exporter is running *before* you open
the records page, then close and reopen it. To check that the game's browser goes through the
system proxy, run `.venv\Scripts\python.exe tools\proxy_check.py`. It's a pass-through proxy that
only lists which sites were requested, with nothing decrypted, and it restores your settings
after 3 minutes.

**"Login expired" or "server refused page".** The page's token expired before the download
finished. Reopen that banner in the game.

**My internet stopped working after the tool closed.** Run the tool once, or use `--uninstall`.
Either restores your saved proxy settings. You can also turn off "Use a proxy server" in
Windows Settings > Network & internet > Proxy.

**A banner exported 0 records.** You haven't pulled on that banner in the last 6 months, or the
pulls are newer than about an hour.

## Development

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\python.exe -m unittest discover tests
```

The tests are offline. They don't touch the network, the proxy setting or the certificate store.

Project layout:

```
src/silver_palace_exporter/
  __main__.py   command line, notice, export files
  capture.py    mitmproxy addon: reads the token, downloads all pages
  store.py      one file per player, merges banners and history across runs
  winproxy.py   Windows proxy setting and certificate store helpers
tools/
  proxy_check.py  checks whether the game's browser uses the system proxy
tests/
```

Issues and pull requests are welcome. Please never include tokens, tickets, signatures, device
IDs or account IDs in issues, logs or screenshots.

## Disclaimer

- **Unofficial.** This project is not affiliated with, endorsed by, sponsored by, or supported by
  Happy Elements, the Silver Palace team, or Epic Games. "Silver Palace" and all related names,
  characters and content are trademarks or property of their respective owners. They are used
  here only to describe what the tool works with.
- **Terms of Service.** Using third-party tools with an online game may be against its Terms of
  Service. Check them yourself. This tool does not modify, read or inject into the game client,
  bypass anti-cheat, or automate gameplay. It only reads your own pull history from the same
  page the game shows you. Even so, **we can't guarantee the game's operators will see it that
  way.**
- **Use at your own risk.** The software is provided "as is", without warranty of any kind. The
  authors and contributors are not liable for any damage, data loss, security issue, or action
  taken against your account that results from using it. See the [LICENSE](LICENSE).
- **No account access.** The tool never asks for, stores, or sends your password or login. If
  anyone offers you a modified version, or asks you to send them files from
  `%APPDATA%\silver-palace-exporter` or your access tokens, don't.
- **It may break.** The game can change its records page or API at any time, which may stop this
  tool from working.
- **Takedown.** If you represent the rights holder and have concerns about this project, please
  open an issue and we'll respond promptly.

## License

[MIT](LICENSE). Not an official Happy Elements product.
