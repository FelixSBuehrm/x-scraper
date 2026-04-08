#!/usr/bin/env python3
"""
auto_rotating_scraper.py
========================
Multi-account X / Twitter scraper with rotation, jitter, cooldowns, and resume.

Reads target handles from `config/usernames.txt`, authenticates with each
account from `config/accounts/accounts.json`, and writes one consolidated
CSV at `output/csv/all_users_tweets.csv`.

Highlights:
- Rotates across N accounts and picks the most-rested account each cycle.
- Per-account cooldown to space out usage and reduce rate-limit pressure.
- Per-cycle jitter (random tweet quotas, random page delays) so traffic
  patterns are not perfectly uniform.
- Cursor-based pagination with graceful end-of-timeline detection.
- Checkpoints to `output/bulk_progress.json` so a long run can be stopped
  with Ctrl+C and resumed later from exactly where it left off.

Usage:
    python3 scripts/auto_rotating_scraper.py
"""

import asyncio
import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

from twikit import Client

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).parent.parent
USERNAMES_FILE = BASE_DIR / "config" / "usernames.txt"
ACCOUNTS_FILE = BASE_DIR / "config" / "accounts" / "accounts.json"
OUTPUT_FILE = BASE_DIR / "output" / "csv" / "all_users_tweets.csv"
PROGRESS_FILE = BASE_DIR / "output" / "bulk_progress.json"

# ---------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------
TWEETS_PER_USER = 1000          # cap per handle (also stops at end of timeline)
TWEETS_PER_ACCOUNT_MIN = 480    # random per-cycle quota lower bound
TWEETS_PER_ACCOUNT_MAX = 520    # random per-cycle quota upper bound
TWEETS_PER_PAGE = 20
ACCOUNT_COOLDOWN_MINUTES = 15   # min wait before reusing the same account
PAGE_DELAY_RANGE = (0.3, 1.0)   # seconds between pagination calls
CYCLE_DELAY_RANGE = (1, 3)      # seconds before each new account cycle
ACCOUNT_SWAP_DELAY = (2, 5)     # seconds between switching accounts

CSV_COLUMNS = [
    "Tweet_ID", "Posted_Time", "User_Handle", "Follower_Count", "Following_Count",
    "Posts_Count", "Media_Count", "Joined_Date", "Birthdate", "Professional_Category",
    "Website", "Is_Blue_Verified", "Can_DM", "Tweet_URL", "Tweet_Content",
    "User_Name", "Replies_Count", "Reposts_Count", "Likes_Count", "Views_Count",
    "Quote_Count", "Bookmark_Count", "UserID", "Account_URL", "Location",
]


# ---------------------------------------------------------------------------
# Pretty logging
# ---------------------------------------------------------------------------
class C:
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    RED = "\033[91m"
    CYAN = "\033[96m"
    BOLD = "\033[1m"
    END = "\033[0m"


_LEVEL_COLORS = {
    "OK": C.GREEN,
    "WARN": C.YELLOW,
    "INFO": C.BLUE,
    "ERR": C.RED,
    "DATA": C.CYAN,
}


def log(level, message):
    color = _LEVEL_COLORS.get(level, "")
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"{color}[{timestamp}] {message}{C.END}")


# ---------------------------------------------------------------------------
# IO helpers
# ---------------------------------------------------------------------------
def load_usernames():
    if not USERNAMES_FILE.exists():
        log("ERR", f"usernames file not found: {USERNAMES_FILE}")
        return []

    handles = []
    with USERNAMES_FILE.open("r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            handles.append(line.lstrip("@"))
    return handles


def load_accounts():
    if not ACCOUNTS_FILE.exists():
        log("ERR", f"accounts manifest not found: {ACCOUNTS_FILE}")
        log("INFO", "See config/accounts/accounts.example.json for the schema.")
        log("INFO", "Or import a bundle: python3 scripts/import_accounts.py <bundle.txt>")
        return []
    return json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))


def load_progress():
    if PROGRESS_FILE.exists():
        return json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    return {
        "completed_users": [],
        "current_user": None,
        "current_user_tweets_collected": 0,
        "current_cursor": None,
        "account_last_used": {},
        "started_at": datetime.now().isoformat(),
        "total_users_completed": 0,
        "total_tweets_collected": 0,
    }


def save_progress(progress):
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    progress["last_updated"] = datetime.now().isoformat()
    PROGRESS_FILE.write_text(json.dumps(progress, indent=2))


def get_full_tweet_text(tweet):
    """
    Resolve the longest available text for a tweet, in order of preference:
    note_tweet (long form, up to 25k chars), full_text (extended), then text.
    """
    note = getattr(tweet, "note_tweet", None)
    if note and getattr(note, "text", None):
        return note.text.replace("\n", " ").replace("\r", " ")

    full = getattr(tweet, "full_text", None)
    if full:
        return full.replace("\n", " ").replace("\r", " ")

    text = getattr(tweet, "text", "") or ""
    return text.replace("\n", " ").replace("\r", " ")


def extract_tweet_data(tweet, fallback_handle):
    user = tweet.user
    screen_name = getattr(user, "screen_name", None) or fallback_handle
    return {
        "Tweet_ID": tweet.id,
        "Posted_Time": tweet.created_at,
        "User_Handle": screen_name,
        "Follower_Count": getattr(user, "followers_count", "N/A"),
        "Following_Count": getattr(user, "friends_count", getattr(user, "following_count", "N/A")),
        "Posts_Count": getattr(user, "statuses_count", "N/A"),
        "Media_Count": getattr(user, "media_count", "N/A"),
        "Joined_Date": getattr(user, "created_at", "N/A"),
        "Birthdate": "N/A",
        "Professional_Category": getattr(user, "professional_category", "N/A"),
        "Website": getattr(user, "url", "N/A"),
        "Is_Blue_Verified": getattr(user, "blue_verified", False),
        "Can_DM": getattr(user, "can_dm", "N/A"),
        "Tweet_URL": f"https://x.com/{screen_name}/status/{tweet.id}",
        "Tweet_Content": get_full_tweet_text(tweet),
        "User_Name": getattr(user, "name", ""),
        "Replies_Count": getattr(tweet, "reply_count", "N/A"),
        "Reposts_Count": getattr(tweet, "retweet_count", "N/A"),
        "Likes_Count": getattr(tweet, "favorite_count", "N/A"),
        "Views_Count": getattr(tweet, "view_count", "N/A"),
        "Quote_Count": getattr(tweet, "quote_count", "N/A"),
        "Bookmark_Count": getattr(tweet, "bookmark_count", "N/A"),
        "UserID": getattr(user, "id", ""),
        "Account_URL": f"https://x.com/{screen_name}",
        "Location": getattr(user, "location", "N/A"),
    }


def append_tweets_to_csv(tweets, fallback_handle):
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    is_new_file = (not OUTPUT_FILE.exists()) or OUTPUT_FILE.stat().st_size == 0

    with OUTPUT_FILE.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        if is_new_file:
            writer.writeheader()
        for tweet in tweets:
            writer.writerow(extract_tweet_data(tweet, fallback_handle))


# ---------------------------------------------------------------------------
# Account selection
# ---------------------------------------------------------------------------
def account_label(account):
    return account.get("username") or account.get("name") or f"account_{account.get('account_number', '?')}"


def get_next_account(accounts, progress):
    """
    Return (account, wait_seconds). Picks the most-rested ready account.
    If none are ready, returns the one whose cooldown expires soonest.
    """
    now = datetime.now()
    last_used = progress["account_last_used"]
    cooldown = timedelta(minutes=ACCOUNT_COOLDOWN_MINUTES)

    ranked = []
    for account in accounts:
        label = account_label(account)
        if label not in last_used:
            ranked.append((account, 0, float("inf")))
            continue

        last = datetime.fromisoformat(last_used[label])
        ready_at = last + cooldown
        if now >= ready_at:
            ranked.append((account, 0, (now - last).total_seconds()))
        else:
            wait = (ready_at - now).total_seconds()
            ranked.append((account, wait, -wait))

    ranked.sort(key=lambda item: item[2], reverse=True)
    best = ranked[0]
    return best[0], best[1]


# ---------------------------------------------------------------------------
# Scraping primitives
# ---------------------------------------------------------------------------
async def scrape_with_account(account, cursor, target_count, user_id):
    """Scrape one rotation cycle with a single account."""
    client = Client("en-US")
    cookies_path = BASE_DIR / account["cookies_file"]
    client.load_cookies(str(cookies_path))

    collected = []
    started = datetime.now()
    hit_end = False

    await asyncio.sleep(random.uniform(0.5, 2.0))

    try:
        if cursor:
            result = await client.get_user_tweets(user_id, "Tweets", count=TWEETS_PER_PAGE, cursor=cursor)
        else:
            result = await client.get_user_tweets(user_id, "Tweets", count=TWEETS_PER_PAGE)
    except Exception as exc:
        log("ERR", f"  failed to fetch first page: {exc}")
        return [], None, True

    while result and len(collected) < target_count:
        for tweet in result:
            collected.append(tweet)
            if len(collected) >= target_count:
                break

        if collected and len(collected) % 100 == 0:
            elapsed = (datetime.now() - started).total_seconds()
            log("INFO", f"  ... {len(collected)}/{target_count} tweets ({elapsed:.1f}s elapsed)")

        if len(collected) >= target_count:
            break

        await asyncio.sleep(random.uniform(*PAGE_DELAY_RANGE))

        try:
            result = await result.next()
            if not result or not list(result):
                log("WARN", f"  reached end of timeline at {len(collected)} tweets")
                hit_end = True
                break
        except Exception as exc:
            message = str(exc)
            if "429" in message or "rate" in message.lower():
                log("WARN", f"  soft rate limit at {len(collected)} tweets (HTTP 429)")
            else:
                log("ERR", f"  pagination error: {exc}")
            break

    final_cursor = getattr(result, "next_cursor", None) if result else None
    return collected, final_cursor, hit_end


async def scrape_user(handle, accounts, progress):
    """Scrape one target handle, rotating accounts as needed."""
    log("INFO", "=" * 80)
    log("INFO", f"SCRAPING @{handle}")
    log("INFO", "=" * 80)

    bootstrap = Client("en-US")
    bootstrap.load_cookies(str(BASE_DIR / accounts[0]["cookies_file"]))
    try:
        user = await bootstrap.get_user_by_screen_name(handle)
        user_id = user.id
        log("OK", f"resolved @{handle}: {user.name} (id={user_id})")
    except Exception as exc:
        log("ERR", f"failed to resolve @{handle}: {exc}")
        return 0
    print()

    cycle = 1
    collected_for_user = progress["current_user_tweets_collected"]

    while collected_for_user < TWEETS_PER_USER:
        remaining = TWEETS_PER_USER - collected_for_user
        cycle_target = min(random.randint(TWEETS_PER_ACCOUNT_MIN, TWEETS_PER_ACCOUNT_MAX), remaining)

        log("INFO", f"cycle {cycle}: need {remaining:,} more, targeting {cycle_target} this cycle")

        account, wait_seconds = get_next_account(accounts, progress)
        await asyncio.sleep(random.uniform(*CYCLE_DELAY_RANGE))

        if wait_seconds > 0:
            ready_at = (datetime.now() + timedelta(seconds=wait_seconds)).strftime("%H:%M:%S")
            log("WARN", f"all accounts cooling down, sleeping {wait_seconds/60:.1f} min")
            log("INFO", f"  next account ready at {ready_at}: {account_label(account)}")
            await asyncio.sleep(wait_seconds)
            log("OK", "cooldown complete, resuming")
            print()

        label = account_label(account)
        log("OK", f"using account: {label}")

        cycle_started = datetime.now()
        try:
            tweets, new_cursor, hit_end = await scrape_with_account(
                account,
                progress["current_cursor"],
                cycle_target,
                user_id,
            )
        except Exception as exc:
            log("ERR", f"unhandled error with {label}: {exc}")
            progress["account_last_used"][label] = datetime.now().isoformat()
            save_progress(progress)
            cycle += 1
            await asyncio.sleep(random.uniform(*ACCOUNT_SWAP_DELAY))
            continue

        progress["account_last_used"][label] = datetime.now().isoformat()

        if tweets:
            append_tweets_to_csv(tweets, handle)
            collected_for_user += len(tweets)
            progress["current_user_tweets_collected"] = collected_for_user
            progress["total_tweets_collected"] += len(tweets)
            progress["current_cursor"] = new_cursor
            save_progress(progress)

            elapsed = (datetime.now() - cycle_started).total_seconds()
            rate = len(tweets) / elapsed if elapsed > 0 else 0

            print()
            log("OK", "-" * 60)
            log("OK", f"cycle {cycle} done with {label}")
            log("DATA", f"  tweets this cycle: {len(tweets)}")
            log("DATA", f"  cycle time:        {elapsed:.1f}s")
            log("DATA", f"  rate:              {rate:.1f} tweets/sec")
            log("DATA", f"  user progress:     {collected_for_user:,}/{TWEETS_PER_USER:,} ({collected_for_user*100/TWEETS_PER_USER:.1f}%)")
            log("OK", "-" * 60)
        else:
            log("WARN", f"no tweets returned by {label}")
            save_progress(progress)

        if hit_end:
            log("WARN", f"reached end of @{handle}'s timeline at {collected_for_user} tweets")
            break

        print()
        cycle += 1
        await asyncio.sleep(random.uniform(*ACCOUNT_SWAP_DELAY))

    log("OK", "-" * 80)
    log("OK", f"@{handle} done: {collected_for_user:,} tweets collected")
    log("OK", "-" * 80)
    print()
    return collected_for_user


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
async def main():
    print()
    log("INFO", "=" * 80)
    log("INFO", "x-scraper: bulk run with account rotation")
    log("INFO", "=" * 80)
    print()

    handles = load_usernames()
    accounts = load_accounts()
    progress = load_progress()

    if not handles:
        log("ERR", "no handles to scrape, edit config/usernames.txt and try again")
        return
    if not accounts:
        log("ERR", "no accounts loaded, see message above")
        return

    log("INFO", f"handles to scrape:   {len(handles)}")
    log("INFO", f"tweets per handle:   {TWEETS_PER_USER:,} (cap)")
    log("INFO", f"accounts in pool:    {len(accounts)}")
    log("INFO", f"per-account cooldown:{ACCOUNT_COOLDOWN_MINUTES} min")
    log("INFO", f"already completed:   {len(progress['completed_users'])} handle(s)")
    print()
    log("INFO", "Jitter:")
    log("INFO", f"  random per-cycle quota: {TWEETS_PER_ACCOUNT_MIN}-{TWEETS_PER_ACCOUNT_MAX}")
    log("INFO", f"  delay between cycles:   {CYCLE_DELAY_RANGE[0]}-{CYCLE_DELAY_RANGE[1]}s")
    log("INFO", f"  delay between pages:    {PAGE_DELAY_RANGE[0]}-{PAGE_DELAY_RANGE[1]}s")
    log("INFO", f"  delay between accounts: {ACCOUNT_SWAP_DELAY[0]}-{ACCOUNT_SWAP_DELAY[1]}s")
    print()

    remaining = [h for h in handles if h not in progress["completed_users"]]

    # Resume in-flight handle first
    if progress["current_user"] and progress["current_user"] in remaining:
        remaining.remove(progress["current_user"])
        remaining.insert(0, progress["current_user"])
        log("INFO", f"resuming in-flight handle: @{progress['current_user']} ({progress['current_user_tweets_collected']} tweets so far)")
        print()

    if not remaining:
        log("OK", "all handles already complete, nothing to do")
        return

    log("INFO", f"handles still to run: {len(remaining)}")
    log("INFO", f"starting from:        @{remaining[0]}")
    print()

    for idx, handle in enumerate(remaining, 1):
        log("INFO", f"=== handle {idx}/{len(remaining)}: @{handle} ===")
        print()

        progress["current_user"] = handle
        if handle != remaining[0] or progress["current_user_tweets_collected"] == 0:
            progress["current_user_tweets_collected"] = 0
            progress["current_cursor"] = None
        save_progress(progress)

        collected = await scrape_user(handle, accounts, progress)

        if collected > 0:
            progress["completed_users"].append(handle)
            progress["total_users_completed"] += 1
        progress["current_user"] = None
        progress["current_user_tweets_collected"] = 0
        progress["current_cursor"] = None
        save_progress(progress)

        log("INFO", f"progress: {len(progress['completed_users'])}/{len(handles)} handles complete")
        print()

    print()
    log("OK", "=" * 80)
    log("OK", "all handles complete")
    log("OK", "=" * 80)
    log("OK", f"total handles processed: {progress['total_users_completed']}")
    log("OK", f"total tweets collected:  {progress['total_tweets_collected']:,}")
    log("OK", f"output file:             {OUTPUT_FILE}")
    duration = datetime.now() - datetime.fromisoformat(progress["started_at"])
    log("OK", f"total duration:          {duration}")

    print()
    log("INFO", "Account usage summary:")
    for label, last_used_str in progress["account_last_used"].items():
        last_used = datetime.fromisoformat(last_used_str)
        log("DATA", f"  {label}: last used {last_used.strftime('%H:%M:%S')}")
    print()


if __name__ == "__main__":
    asyncio.run(main())
