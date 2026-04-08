# Cookie extraction guide

The scraper authenticates as a real X / Twitter session by loading browser cookies into [`twikit`](https://github.com/d60/twikit). You bring your own accounts. This guide walks through extracting the cookies and registering them with the scraper.

## What you need

For each account you want to add to the rotation pool you need exactly one cookie file containing at least these fields:

| Cookie | Why it matters |
|---|---|
| `auth_token` | The session token. Without it, every request 401s. |
| `ct0` | CSRF token. X rejects writes and many reads without it. |
| `twid` | Encodes the user id. The scraper parses this to populate the manifest. |
| `kdt`, `guest_id`, `personalization_id` | Optional but recommended. Some endpoints respond differently without them. |

The scraper expects a flat JSON object where keys are cookie names and values are strings:

```json
{
  "auth_token": "...",
  "ct0": "...",
  "twid": "u%3D1234567890123456789",
  "kdt": "...",
  "guest_id": "v1%3A1700000000000",
  "personalization_id": "v1_..."
}
```

That file goes into `config/cookies/account_N.json` (numbered sequentially) and is referenced from `config/accounts/accounts.json`.

## Method 1: Browser DevTools (manual, no extras)

1. Open `https://x.com` in a fresh browser profile and log in to the account you want to use.
2. Open DevTools (`F12` or `Cmd+Option+I` on macOS).
3. Switch to the **Application** tab (Chromium) or **Storage** tab (Firefox).
4. Expand **Cookies** in the sidebar and click `https://x.com`.
5. Copy the values for `auth_token`, `ct0`, `twid`, and the optional cookies above.
6. Paste them into a new file at `config/cookies/account_1.json` using the JSON shape shown earlier.
7. Add the account to `config/accounts/accounts.json`. Use `config/accounts/accounts.example.json` as the template.

If you have several accounts, repeat the steps with `account_2.json`, `account_3.json`, and so on.

## Method 2: Browser extension (faster)

Any "Cookie Editor" browser extension that exports the current site's cookies as JSON works. Examples:

- [Cookie-Editor](https://cookie-editor.com/) for Chrome / Firefox / Edge.
- [EditThisCookie](http://www.editthiscookie.com/) for Chromium browsers.

Workflow:

1. Log in to the account on `x.com`.
2. Open the extension while on `x.com` and click **Export -> JSON**.
3. The export looks like an array of cookie objects. Convert it to a flat name -> value dict (or pipe it through `scripts/import_accounts.py` if your bundle is in the colon-separated format described below).

## Method 3: Bundle import (`scripts/import_accounts.py`)

Some sources distribute X accounts as a single text file with one account per line:

```
username:password:email:email_password:auth_token:base64_encoded_cookie_array
```

If your accounts arrive in that format you can import them in one shot:

```bash
python3 scripts/import_accounts.py path/to/bundle.txt
```

The script:

1. Decodes the base64 cookie array for each line.
2. Writes one cookie file per account into `config/cookies/`.
3. Builds a `config/accounts/accounts.json` manifest the scraper can read.

This script never makes a network request. The decoded cookies live only on disk.

## Where do extra accounts come from?

Outside of your own personal accounts, additional X accounts are sometimes available cheaply (a couple of cents to a few cents per account) on third-party marketplaces that resell session bundles. Whether using such accounts is appropriate is a policy and ethical question, not a technical one. See [docs/ethics.md](ethics.md) for the trade-offs. The scraper itself does not care where the cookies came from. It only checks that they authenticate.

## Verifying it worked

Run the smoke test:

```bash
python3 scripts/test_auth.py
```

Each account in the manifest is loaded and used to fetch a known public profile. If every account reports `ok`, you are ready to scrape.

## Refreshing cookies

Cookies expire. The most common signal is a sudden burst of 401s in the scraper log followed by `test_auth.py` failing for that specific account. Refresh by re-extracting the cookies from a logged-in browser session and overwriting the cookie file. The manifest does not need to change.
