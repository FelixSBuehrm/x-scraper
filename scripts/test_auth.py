#!/usr/bin/env python3
"""
test_auth.py
============
Quick health check for every account in `config/accounts/accounts.json`.

Each cookie file is loaded into a fresh twikit client, then we attempt
to fetch a known public profile (elonmusk by default). Any auth error
means that account needs fresh cookies before the scraper will work.

Usage:
    python3 scripts/test_auth.py
"""

import asyncio
import json
import sys
from pathlib import Path

from twikit import Client

BASE_DIR = Path(__file__).parent.parent
ACCOUNTS_FILE = BASE_DIR / "config" / "accounts" / "accounts.json"
PROBE_HANDLE = "elonmusk"


async def test_account(account):
    label = account.get("username") or account.get("name") or f"account_{account.get('account_number', '?')}"
    cookies_path = BASE_DIR / account["cookies_file"]

    print()
    print("=" * 60)
    print(f"testing: {label}")
    print(f"cookies: {account['cookies_file']}")
    print("=" * 60)

    try:
        client = Client("en-US")
        client.load_cookies(str(cookies_path))
        user = await client.get_user_by_screen_name(PROBE_HANDLE)
        print(f"  ok: probe {PROBE_HANDLE} resolved as {user.name}")
        return True
    except Exception as exc:
        message = str(exc)
        if "401" in message or "authenticate" in message.lower():
            print(f"  fail: authentication error ({message[:120]})")
            print("        the cookies for this account are stale, refresh them")
        else:
            print(f"  fail: {message[:160]}")
        return False


async def main():
    if not ACCOUNTS_FILE.exists():
        print(f"accounts manifest not found: {ACCOUNTS_FILE}")
        print("see config/accounts/accounts.example.json or run scripts/import_accounts.py")
        return 1

    accounts = json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))
    if not accounts:
        print("manifest is empty, nothing to test")
        return 1

    print()
    print("=" * 60)
    print(f"cookie health check: {len(accounts)} account(s)")
    print("=" * 60)

    results = []
    for account in accounts:
        ok = await test_account(account)
        results.append((account.get("username", "?"), ok))
        await asyncio.sleep(1)

    print()
    print("=" * 60)
    print("summary")
    print("=" * 60)
    working = sum(1 for _, ok in results if ok)
    failed = len(results) - working
    for label, ok in results:
        print(f"  {label}: {'ok' if ok else 'fail'}")
    print()
    print(f"working: {working}/{len(results)}")
    print(f"failed:  {failed}/{len(results)}")

    if working == len(results):
        print()
        print("all good. you can now run:")
        print("  python3 scripts/auto_rotating_scraper.py")
    elif working > 0:
        print()
        print(f"warning: {failed} account(s) need fresh cookies before the next run")
    else:
        print()
        print("all accounts failed, refresh cookies and try again")
        print("see docs/cookies.md for the extraction guide")

    print()
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
