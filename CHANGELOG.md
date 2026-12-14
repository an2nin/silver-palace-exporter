# Changelog

All notable changes to this project are listed here. Versions follow
[Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-14

### What's new

- **One file per player.** Your history is now saved to `exports\SilverPalace_<role_id>.json`,
  with every banner inside it under `banners.<pool_id>`. Each run updates that file, instead of
  writing a new file for every banner on every run.
- **History older than 6 months is kept.** The game's server only returns about 6 months of
  pulls. Each run now merges the fresh download with what's already in your file by date, so
  older pulls stay in your file even after the server drops them. Run the exporter at least
  every few months to keep a complete history.
- **Safe merging.** Running twice with no new pulls adds nothing. If a download stops partway,
  nothing already in your file is lost, and a 10-pull is never split.
- **Automatic upgrade.** The first time 0.2.0 saves, it imports your files from 0.1.0. After
  that you can delete the old `SilverPalace_<role_id>_<pool_id>_<time>.json` files.

### For tracker developers

- The export format changed to `format_version: 2`. Records are now under
  `banners.<pool_id>.records`, and each banner has `name`, `count`, `updated_at` and
  `last_download_complete`. See [Export format](README.md#export-format).

## [0.1.0] - 2026-12-14

First release.

### Features

- Exports your Silver Palace Revelation (pull) history to JSON, one file per banner.
- Works while you open Revelation Records in the game. A local proxy reads the records page's
  access token and downloads every page of that banner's history.
- Only the game's records site (`*-gacha.silverpalacegame.com`) is decrypted. The game's own
  connection and all other traffic pass through untouched. The game client, its files and its
  memory are never touched.
- Exports leave out access tokens, tickets, signatures, device IDs and account IDs.
- Installs its own certificate for your Windows user only (Windows asks you to confirm), and
  offers to remove it when you exit.
- Backs up your proxy settings and restores them on exit, or on the next run if it was closed
  unexpectedly.
- `--uninstall` removes the certificate and everything the tool stored.
- A first-run notice explains what the tool changes before anything happens.
- Double-click `run-exporter.cmd` to start. The first run sets up its own Python environment.

### Known limitations

- Each banner's records must be opened once per run. The game issues a separate access token
  for every banner, and the server ignores any banner parameter.
- Windows only. Requires Python 3.10 or newer.

[0.2.0]: https://github.com/an2nin/silver-palace-exporter/releases/tag/v0.2.0
[0.1.0]: https://github.com/an2nin/silver-palace-exporter/releases/tag/v0.1.0
