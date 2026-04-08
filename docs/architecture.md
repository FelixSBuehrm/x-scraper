# Architecture

This document explains how `auto_rotating_scraper.py` actually works once it is running. The scraper is intentionally a single file so that someone reading the code top-to-bottom can hold the whole pipeline in their head.

## High-level loop

```
config/usernames.txt   ->   for each handle:
config/accounts/*.json          for each cycle (until quota or end of timeline):
                                    pick the most-rested account
                                    sleep for the random pre-cycle delay
                                    fetch a page of tweets via twikit
                                    paginate until cycle target is met
                                    append rows to all_users_tweets.csv
                                    checkpoint progress to bulk_progress.json
                                    rotate to next account
```

The loop is fully resumable. Pressing `Ctrl+C` stops the run after the current page write. Re-running the script picks up from the last checkpoint, including the last cursor for an in-flight handle.

## Account selection

`get_next_account` picks the account with the longest idle time, computed as `now - account_last_used[label]`. Accounts that have never been used rank above any used account because their idle time is `+inf`. If every account is still in cooldown, the function returns the one whose cooldown expires first along with the wait duration. The scraper sleeps until that account is ready instead of busy-looping.

The cooldown is `ACCOUNT_COOLDOWN_MINUTES` (default 15). With ten accounts and a 15-minute cooldown, the scraper can sustain roughly one handle every minute and a half indefinitely without any single account being touched twice in a 15-minute window.

## Jitter and rate-limit hygiene

X serves tweet timelines through endpoints that watch for unnaturally regular request patterns. The scraper introduces several sources of randomness to keep its traffic profile less predictable:

| Where | Range | Purpose |
|---|---|---|
| `TWEETS_PER_ACCOUNT_MIN..MAX` | 480 to 520 | Per-cycle quota varies, so the cursor walked by each account differs from run to run. |
| `CYCLE_DELAY_RANGE` | 1 to 3 s | Wait before starting each new cycle. |
| `PAGE_DELAY_RANGE` | 0.3 to 1.0 s | Wait between pagination requests within a cycle. |
| `ACCOUNT_SWAP_DELAY` | 2 to 5 s | Wait after rotating to the next account. |
| Initial `asyncio.sleep(0.5..2.0)` | 0.5 to 2.0 s | Wait before the first request of every cycle. |

None of this defeats Akamai-class fingerprinting. It only avoids the most obvious "bot fired exactly N requests per second from a single token" patterns.

## Pagination and end-of-timeline

`twikit` returns a `Result` object that wraps a list of tweets and a `next_cursor`. The scraper:

1. Iterates the current page and appends tweets to the local buffer.
2. Calls `result.next()` to fetch the next page.
3. If the next page is empty, it concludes the timeline ended and breaks the cycle loop.
4. The current cursor is checkpointed every cycle so the next account picks up exactly where the previous one left off.

When the cap (`TWEETS_PER_USER`, default 1000) is reached the cycle exits even if more tweets are available. Because cursors are persisted, you can lift the cap later and continue without re-scraping anything.

## Output schema

Every tweet becomes one row in `output/csv/all_users_tweets.csv`. The schema has 25 columns. Tweet identity and content come first, then engagement counts, then a snapshot of the user profile at the time of scrape.

| Group | Columns |
|---|---|
| Identity | `Tweet_ID`, `Posted_Time`, `Tweet_URL`, `Tweet_Content` |
| Engagement | `Replies_Count`, `Reposts_Count`, `Likes_Count`, `Views_Count`, `Quote_Count`, `Bookmark_Count` |
| Profile snapshot | `User_Handle`, `User_Name`, `UserID`, `Follower_Count`, `Following_Count`, `Posts_Count`, `Media_Count`, `Joined_Date`, `Location`, `Professional_Category`, `Website`, `Is_Blue_Verified`, `Can_DM`, `Account_URL`, `Birthdate` |

The full text resolution prefers, in order: `note_tweet.text` (long-form, up to 25k characters), `full_text` (extended), then `text` (the legacy 280-character field). Newlines are replaced with spaces so the CSV stays one row per tweet.

## Checkpointing

`output/bulk_progress.json` is rewritten after every successful cycle. The relevant keys are:

| Key | Meaning |
|---|---|
| `completed_users` | Handles that finished, in order. |
| `current_user`, `current_user_tweets_collected`, `current_cursor` | The in-flight handle and where we are in its timeline. |
| `account_last_used` | Map of account label to last-used ISO timestamp, used by `get_next_account`. |
| `total_users_completed`, `total_tweets_collected` | Aggregate counters surfaced in the run summary. |
| `started_at`, `last_updated` | Wall-clock bookkeeping for the run. |

To start a fresh run, delete `output/bulk_progress.json` and `output/csv/all_users_tweets.csv`.

## Failure modes the loop already handles

| Symptom | What happens |
|---|---|
| HTTP 429 mid-cycle | The cycle exits gracefully, the account is still marked as "just used", and the next cycle picks the next-rested account. |
| Cookies expired (HTTP 401) | The cycle exits, the account is still marked as used, and `test_auth.py` will surface the failed account on the next health check. |
| Network blip on `next()` | Logged as a pagination error, the cycle exits, the next cycle reuses the same cursor with a fresh account. |
| End of a handle's timeline | Logged, the loop moves on to the next handle. |
| `Ctrl+C` mid-page | The current page write completes, the script exits, the next run resumes from the last checkpoint. |

## What the loop does NOT handle

- Captchas. If X starts serving an interstitial, the scraper will see auth-style errors and back off, but it will not solve the challenge.
- Account locks. If an account is suspended mid-run, the scraper just logs the failure and rotates to the next one. Removing the dead account from the manifest is a manual step.
- Rich media downloads. Only the tweet text and metadata are captured. Image and video URLs are not saved separately.

## Where to extend

- **Backend swap**: replace `twikit` calls with another client by editing `scrape_with_account` and `scrape_user` only.
- **New output format**: replace `append_tweets_to_csv` with a Parquet or JSONL writer. The schema dict in `extract_tweet_data` is the contract.
- **More sophisticated rotation**: `get_next_account` is a single function. Plug in priority queues, host bans, residential proxy assignments, or whatever you need.
