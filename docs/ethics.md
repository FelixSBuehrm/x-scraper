# Ethics, legality, and responsible use

This project exists because the academic and journalistic communities lost reliable, free-tier access to X / Twitter data when the public API was closed in 2023. That loss has real costs: studies of political polarization, misinformation, public health communication, election integrity, and crisis response all depended on the API. Replacement pathways have not appeared. The result is that whole research programs are stalled.

The scraper in this repository is a research tool. It is published so that researchers, journalists, and curious developers can keep collecting data from public X profiles for analysis. It is not published as a product, a growth-hacking utility, or a way to harvest private information.

This document captures the trade-offs in plain language so you can make an informed choice before you run anything.

## What the scraper does

It logs into X using session cookies you provide and pages through the public timelines of handles you specify, writing the results to a CSV. It only sees what a logged-in human user can see by visiting `https://x.com/<handle>`.

## What it does not do

- It does not access private or protected accounts unless your authenticated session already has access to them.
- It does not solve captchas or CAPTCHAs, defeat MFA, or impersonate users.
- It does not download direct messages, drafts, or anything outside a public timeline.
- It does not aggregate personal information beyond what is already public on the profile page.

## What X says

The X / Twitter Terms of Service prohibit automated scraping of the service. Running this scraper against `x.com` is technically a violation of those Terms. The realistic consequences for an individual researcher are:

- The accounts you authenticate with may be rate limited, soft-locked, or eventually suspended.
- Your IP may be challenged with captchas or temporarily blocked.
- X has historically not pursued legal action against academic scrapers, but no one can guarantee that will continue.

These are real risks. They are not theoretical. Treat any account you put into the rotation pool as disposable and never use a handle you care about losing.

## When this kind of tool is reasonable

The bar most academic ethics boards apply boils down to four questions:

1. **Is the data public?** Tweets from public profiles are by default public.
2. **Is the use proportionate?** Collecting a thousand tweets from each member of Congress for a polarization study is proportionate. Collecting every tweet from every user in a metro area is not.
3. **Is there a less invasive alternative?** If a paid official API tier or an existing dataset (Kaggle, GitHub archives, the Library of Congress) covers your needs, use it instead.
4. **What is the downside if the data leaks?** Public political speech has low downside. Health-related disclosures, location data, or anything tied to a vulnerable population requires much more care.

If you cannot answer all four comfortably, do not run the scraper.

## When this kind of tool is not reasonable

Do not use the scraper to:

- Build follower lists for spam, harassment, or doxxing.
- Aggregate location, employer, or other identifying information about non-public figures.
- Reconstruct deleted tweets in order to weaponize them against the person who deleted them.
- Train a commercial model without the platform's permission and without complying with content licensing.
- Resell scraped data.

These are the use cases that get scrapers banned. They are also the use cases that justify X's continued tightening of access. If the academic community wants the platform to stay open, the academic community has to model good behavior.

## On the cookie pool

Many scraping setups use multiple accounts in rotation. The accounts can be your own (cleanest), accounts you create yourself in throwaway browser profiles, or accounts you obtain elsewhere. Some marketplaces resell session bundles for very small amounts of money. Using such accounts is technically straightforward, ethically grey, and probably violates X's Terms separately from the scraping itself. Make your own call. The scraper is agnostic about where the cookies come from.

## On caching, sharing, and republication

If you publish scraped data alongside a paper or article:

- Share aggregated counts and derived features rather than the raw tweet bodies whenever possible. Most research questions do not require redistribution of the original text.
- If you must share tweet bodies, share tweet IDs rather than the text, and let other researchers rehydrate them. This respects deletions and account suspensions.
- Always disclose the data collection method, the date range, and the limitations.

## Bottom line

Use this scraper for research. Be proportional. Be honest about the risks to the accounts in your pool. Do not use it to harm individuals, and do not use it to grow a product. Tools that exist because the platform closed an open door deserve to be used with care so that the door does not slam shut on the next researcher.
