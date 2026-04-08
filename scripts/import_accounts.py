#!/usr/bin/env python3
"""
import_accounts.py
==================
Import a bundle of X / Twitter accounts into the format used by the scraper.

The expected input is a colon-separated text file (one account per line) that
many account-bundle formats use:

    username:password:email:email_password:auth_token:base64_cookies

This script:

1. Decodes the base64 cookie blob (an array of cookie objects).
2. Writes one twikit-compatible cookie file per account into config/cookies/.
3. Writes a manifest at config/accounts/accounts.json that the scraper reads.

Usage:
    python3 scripts/import_accounts.py <path_to_bundle.txt>

If no path is given, the script looks for any *.txt file in
config/accounts/ (other than the .example file).

Notes:
- This script never uploads, transmits, or logs the credential blob.
- The output files contain real session secrets. Keep them out of git
  (.gitignore is already set up to exclude them).
"""

import base64
import json
import sys
import urllib.parse
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
ACCOUNTS_DIR = BASE_DIR / "config" / "accounts"
COOKIES_DIR = BASE_DIR / "config" / "cookies"
MANIFEST_PATH = ACCOUNTS_DIR / "accounts.json"

REQUIRED_COOKIES = ("auth_token", "ct0", "twid")


def decode_cookie_blob(blob: str):
    """Decode a base64 cookie array into a flat name -> value dict."""
    try:
        raw = base64.b64decode(blob).decode("utf-8")
        cookies = json.loads(raw)
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"  ! could not decode cookie blob: {exc}")
        return None

    if not isinstance(cookies, list):
        print("  ! cookie blob did not decode to a list, skipping")
        return None

    flat = {}
    for cookie in cookies:
        if isinstance(cookie, dict) and "name" in cookie and "value" in cookie:
            flat[cookie["name"]] = cookie["value"]
    return flat


def extract_user_id(cookies):
    """Pull the X user id out of the twid cookie if present."""
    twid = cookies.get("twid", "")
    if "u%3D" in twid or "u=" in twid:
        decoded = urllib.parse.unquote(twid)
        if "u=" in decoded:
            return decoded.split("u=", 1)[1]
    return "unknown"


def find_default_bundle():
    """Look for a single bundle file in config/accounts/."""
    candidates = [
        path
        for path in ACCOUNTS_DIR.glob("*.txt")
        if not path.name.endswith(".example.txt")
    ]
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        return None
    print("Multiple bundle files found in config/accounts/:")
    for path in candidates:
        print(f"  - {path.name}")
    print("Pass the path explicitly: python3 scripts/import_accounts.py <file>")
    return None


def parse_bundle(path):
    """Parse the colon-separated bundle file into account dicts."""
    accounts = []
    COOKIES_DIR.mkdir(parents=True, exist_ok=True)

    with path.open("r", encoding="utf-8") as fh:
        for line_num, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue

            parts = line.split(":")
            if len(parts) < 6:
                print(f"  line {line_num}: skipping (need 6 colon-separated fields, got {len(parts)})")
                continue

            username, password, email, _email_pw, auth_token, blob = parts[:6]
            print(f"line {line_num}: importing {username}")

            cookies = decode_cookie_blob(blob)
            if not cookies:
                continue

            missing = [name for name in REQUIRED_COOKIES if name not in cookies]
            if missing:
                print(f"  ! warning: missing cookies {missing}, importing anyway")

            cookies_path = COOKIES_DIR / f"account_{line_num}.json"
            cookies_path.write_text(json.dumps(cookies, indent=2))

            accounts.append(
                {
                    "account_number": line_num,
                    "username": username,
                    "email": email,
                    "password": password,
                    "cookies_file": str(cookies_path.relative_to(BASE_DIR)),
                    "user_id": extract_user_id(cookies),
                    "auth_token": auth_token,
                    "source": "bundle",
                    "added_at": "imported",
                    "status": "ready",
                }
            )
            print(f"  ok ({cookies_path.name})")

    return accounts


def main():
    if len(sys.argv) > 1:
        bundle_path = Path(sys.argv[1]).expanduser().resolve()
    else:
        bundle_path = find_default_bundle()

    if bundle_path is None or not bundle_path.exists():
        print("No bundle file found.")
        print("Usage: python3 scripts/import_accounts.py <path_to_bundle.txt>")
        return 1

    print(f"Importing accounts from {bundle_path}")
    print()

    accounts = parse_bundle(bundle_path)

    if not accounts:
        print("No accounts were imported.")
        return 1

    ACCOUNTS_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(accounts, indent=2))

    print()
    print(f"Imported {len(accounts)} account(s).")
    print(f"Manifest: {MANIFEST_PATH.relative_to(BASE_DIR)}")
    print(f"Cookies:  {COOKIES_DIR.relative_to(BASE_DIR)}/")
    print()
    print("Next steps:")
    print("  1. Verify the cookies work: python3 scripts/test_auth.py")
    print("  2. Add target handles to config/usernames.txt")
    print("  3. Run the scraper:        python3 scripts/auto_rotating_scraper.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
