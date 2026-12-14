"""Build the release notes for a tag: the download header plus that version's CHANGELOG section.

Usage: python tools/release_notes.py v0.2.0 https://github.com/owner/repo > notes.md
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def changelog_section(version: str) -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]: |\Z)", text, re.M | re.S)
    if not match:
        sys.exit(f"CHANGELOG.md has no section for {version}")
    return match.group(1).strip()


def main():
    tag, repo = sys.argv[1], sys.argv[2].rstrip("/")
    version = tag.lstrip("v")
    header = (ROOT / ".github" / "release-notes.md").read_text(encoding="utf-8")
    header = header.replace("{{TAG}}", tag).replace("{{REPO}}", repo).strip()

    # Relative README links in the changelog must point at this tag on GitHub
    changes = changelog_section(version).replace("](README.md", f"]({repo}/blob/{tag}/README.md")

    sys.stdout.reconfigure(encoding="utf-8")
    print(f"{header}\n\n{changes}\n\n**Full changelog:** {repo}/blob/{tag}/CHANGELOG.md")


if __name__ == "__main__":
    main()
