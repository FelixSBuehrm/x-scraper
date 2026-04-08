# Example: scraping the U.S. Congress

This folder is a worked example of using `x-scraper` against a real, well-defined target population: every member of the 118th and 119th U.S. Congress with a known X / Twitter handle.

## Why this example exists

Political scientists, journalists, and polarization researchers have leaned on Twitter / X data for over a decade. After the public API closed in 2023, the standard datasets stopped updating. This example shows how to use the scraper to keep collecting tweets from public officials whose statements are explicitly part of the public record.

## Files in this folder

| File | Rows | What it is |
|---|---|---|
| `congress119_socials.csv` | 527 | 119th Congress members with their public social handles (Twitter, Instagram, Facebook, YouTube, Mastodon) keyed by `id_bioguide`. |
| `congress118_socials.csv` | 424 | Same shape, for the 118th Congress. |
| `congress119.csv` | 538 | Full 119th Congress member metadata: bioguide, party, state, chamber, term dates, contact info, external IDs (FEC, OpenSecrets, VoteSmart, Wikipedia). |
| `info.csv` | 1612 | Master table with one row per (member, account) pair. Some members have multiple accounts (office plus campaign), this table preserves that. |
| `example_usernames.txt` | 10 | A tiny handful of well-known handles wired up so you can try the scraper end to end without scraping the whole Congress. |

All of this data was assembled from public sources: the [Press Gallery 119th Congress handles list](https://pressgallery.house.gov/member-data/members-official-x-handles-119th-congress) and the [unitedstates/congress-legislators](https://github.com/unitedstates/congress-legislators) project. None of it is scraped output, none of it is personal information, and none of it is gated.

## Joining the scraped tweets back to member metadata

The scraper writes tweets to `output/csv/all_users_tweets.csv` keyed by handle (`User_Handle`). To enrich those rows with party, chamber, and state, join through the socials tables:

```text
all_users_tweets.User_Handle  (lowercased)
        |
        v
congress119_socials.social_twitter  (lowercased)  ->  id_bioguide
        |
        v
congress119.bioguide  ->  current_party, current_state, current_chamber, ...
```

A couple of practical notes:

- Do the join on lowercased handles. Twitter / X handles are case-insensitive, but the casing in the source files is inconsistent.
- A small number of members are missing from the official socials lists because they joined mid-session or use a campaign account that the Press Gallery has not catalogued. Use `congress118_socials.csv` to backfill anyone who is missing from the 119th.
- Members with two accounts (`office` and `campaign`) appear twice in `info.csv`. That is intentional. Both accounts are theirs.

## Running the example

From the repo root:

```bash
# Use the example handles file as your scrape target
cp examples/congress/example_usernames.txt config/usernames.txt

# Make sure you have at least one cookie file in config/cookies/
# and an entry in config/accounts/accounts.json
python3 scripts/test_auth.py

# Scrape
python3 scripts/auto_rotating_scraper.py
```

To scrape the full 119th Congress, replace `example_usernames.txt` with the `social_twitter` column from `congress119_socials.csv`:

```bash
awk -F',' 'NR>1 && $8!="" {print $8}' examples/congress/congress119_socials.csv > config/usernames.txt
```

That gives you about 470 handles. With ten accounts in the rotation pool and the default 1000-tweet cap per handle, a complete sweep takes roughly a day and a half of wall-clock time.

## A note on what is NOT in this example

There is no thesis content here. The political-polarization analysis pipeline that consumes this data lives in a separate (forthcoming) repository. The point of this folder is just to show that the scraper handles a real, mid-sized population well, and to give you a reusable starter set of handles for any U.S. Congress study.
