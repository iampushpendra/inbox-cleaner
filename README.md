# 📥 Inbox Cleaner

**See which senders fill your Gmail. Select senders, review the exact scope, then confirm a move to Trash or Archive.**

[![Live App](https://img.shields.io/badge/Live%20App-open-blue?style=flat-square)](https://inbox-cleaner.vercel.app/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

**Current version: 3.4.0** — account-bound cleanup, exact review counts, protections and date scope, receipts, and Archive. See [CHANGELOG.md](CHANGELOG.md) for what's new.

---

## What it does

Inbox Cleaner discovers senders by paginating **five Gmail categories** — Primary, Social, Promotions, Updates and Forums — and ranks discovered senders by conversation/result counts. Those counts do not measure storage:

- **Conversation/result counts** per sender (color-coded: red ≥100, orange ≥50), labelled exact, sampled or unknown
- **Category badges** showing which Gmail tab their mail lands in
- **Last received** — relative timestamp of most recent email
- **Checkbox selection** — pick one sender or dozens at once
- **Verified account binding** — a scan or cleanup is tied to the signed-in address read from Gmail; an unknown, ambiguous or changed account blocks the action
- **Exact review count** — before acting, the extension performs a read-only `from:(…)` search and uses Gmail's own count for the reviewed scope. A single batch is exact; a combined multi-batch total is shown as an upper bound because a conversation can match more than one batch. Sender sums are never presented as the destructive total
- **Protections and date scope** — starred and important mail are excluded by default, optionally unread mail, and an optional `before:` date
- **Trash or Archive** — review the policy, then confirm. The extension navigates Gmail once per batch of up to 20 senders
- **Local receipts** — the last 20 runs record per-batch verified, unknown, failed and not-attempted outcomes; no message bodies or telemetry

The extension has no independent network client or backend; Gmail itself remains an online service. Scan results are cached locally. Website hosting, optional browser-app authentication and any waitlist submission are separate surfaces.

---

## Try it

**[→ Visit Inbox Cleaner](https://inbox-cleaner.vercel.app/)** — extension setup, guides and local tools. The legacy OAuth browser flow is an optional separate route, with its own access limitations.

Install the [Chrome extension](https://chromewebstore.google.com/detail/inbox-cleaner/pnlnpdidhjimchppdmojledmfakpepep), or see [Extension setup](#chrome-extension-setup) for local development.

---

## How it works

**Chrome extension** (this repo's `manifest.json`/`content.js`/`popup.js`) — no OAuth, no API, no backend:

```
Open Gmail in a tab
       │
       ▼
Content script verifies the signed-in account, then scans
category:primary / social / promotions / updates / forums
  Paginates category results with page guards, reading sender + date off each row
       │
       ▼
Group by sender → ranked list (chrome.storage.local, per account)
       │
  [You select senders → read-only exact count + policy review]
       │
       ▼
  from:(a OR b OR …) with protections → "select all matching search" → Trash or Archive
```

**Web app** (`docs/index.html` at [inbox-cleaner.vercel.app](https://inbox-cleaner.vercel.app/)) is a separate surface that still uses Google Identity Services + the Gmail API directly — see `docs/app.js`.

---

## Competitive research

[Product roadmap and model assignments](internal/superpowers/plans/2026-10-17-inbox-cleaner-roadmap.md) — phased tasks, dependencies, acceptance criteria and recommended build/review models. [Read the HTML edition](reports/inbox-cleaner-roadmap.html).

[Inbox cleaner extension teardown](reports/Inbox%20cleaner%20extension%20teardown.md) · [HTML reading edition](reports/inbox-cleaner-extension-teardown.html) — an in-depth comparison of Chrome inbox cleaners, onboarding, interaction design, safety language and recommendations for this product, researched 17 October 2026.

## Organic growth audit

[Complete SEO completion plan](internal/superpowers/plans/2026-10-26-seo-completion-plan.md) — current blockers, ten executable work packages, ownership, dependencies, access gates and 28/56/84-day review criteria.

[SEO completion status — 26 October 2026](reports/2026-10-26-seo-completion-status.md) — per-task status, verification evidence, access blockers and the next review action. [URL reconciliation](reports/2026-10-26-seo-url-reconciliation.md) records the deployed redirect and canonical checks.

[Historical SEO roadmap and delivery backlog](internal/superpowers/plans/2026-10-17-seo-roadmap.md) — SEO-01–SEO-09 tasks, all 15 audit briefs, product R27–R34 ownership and 30/60/90-day review gates.

[Organic growth audit and roadmap](reports/Inbox%20Cleaner%20organic%20growth.md) — technical and content findings, authenticated Search Console baseline, 15 page/tool briefs, and a low-budget 30/60/90-day plan, researched 17 October 2026. The [47-page content inventory](research_notes/Inbox%20Cleaner%20organic%20growth/content-inventory.csv) is the URL-level backlog. The audit is the historical baseline; use the delivery status and current roadmap for implemented work and remaining evidence dependencies.

## Analytics intelligence

[Analytics findings and roadmap priorities](reports/2026-10-17-analytics-intelligence.md) — complete available Search Console performance exports, store-linked Google Analytics reports, source-attributed install events, coverage gaps and proposed sequencing, collected 17 October 2026. [Evidence and original exports](research_notes/Analytics%20intelligence%202026-10-17/README.md) remain outside the public site output. The private Chrome Web Store dashboard was blocked in both browser extensions; website conversion and successful Gmail cleanup remain unmeasured.

## Blog publishing

The local LaunchAgent runs `scripts/daily_publish.sh` at **9 AM, 2 PM and 8 PM IST**. The day's target is **3 new posts and 1 reworked page**; later runs only finish what an earlier one could not (usage limit, network, sleep). It is a target, not a guarantee: a draft that fails review is deferred, never forced through. Vercel deploys pushes to `main`.

- **Writer:** Claude Code (`claude -p`, Sonnet, signed-in account). One session drafts, a separate session reviews. They get file and web tools only; `scripts/daily_publish.py` alone approves, runs the gates, commits and pushes.
- **Wording check:** `scripts/prose_check.py` rejects stock AI phrasing with [Vale](https://vale.sh) (`brew install vale`). Flagged sentences go back to the reviewer, then every gate runs again; a post that still fails is skipped. Without Vale nothing is published.
- **Feedback loop:** `scripts/growth_loop.py` pulls 28 days of Search Console data each run. New topics are ranked by matching query demand and by which kinds of published posts earned impressions. Pages with impressions but few clicks are reworked, at most once per 28 days each, and before/after figures feed later rewrites. New topics are added weekly from queries no topic covers.
- **Look inside:** `python3 scripts/growth_loop.py rank` shows what is next and why; `report` shows the trend and the effect of past changes.
- **Dedicated clone:** runs happen in `~/.local/share/inbox-cleaner-publisher`, so edits in a working checkout cannot block publishing. It is hard-reset to `origin/main` on every run: never edit there.
- **Private state:** search data, the change ledger and `publish.log` live in `~/.local/share/inbox-cleaner-growth`, outside this public repo.
- Queue: `scripts/blog-topics.json`; existing drafts still go through a full review before publication.
- Discovery: `node scripts/build_site.mjs` regenerates the sitemap from actual article files, the complete blog index, homepage guide links, and five related links per article. Vercel runs it on every deployment; `publish_blog.py` runs it on every publish. No hand-maintained article list and no runtime server are needed.
- Conversion: install CTAs point directly to the verified Chrome Web Store listing in `scripts/site-config.json`; the browser app remains a secondary option.
- Sitemap dates come from article metadata; repeated builds do not pretend content was updated. A sitemap aids discovery but cannot guarantee Google crawling or indexing.
- Failures trigger a macOS notification.
- When the day's 3 new posts are live, `scripts/telegram_day.py` sends one Telegram message (credentials stay outside the repo, in `~/.ta-system.env`). No message by the end of the day means the target was missed or the send failed; see `publish.log`.
- Git uses HTTPS with the signed-in GitHub CLI credential helper. Claude CLI must also remain signed in.
- Network stalls are bounded, and success requires the selected post to exist on `origin/main`.
- The analytics-led backlog includes 64 new briefs. Deferred overlaps are skipped; queue counts change as articles publish. `scripts/content-records.json` stores evidence, reviewer identity, scope, limitations and the exact reviewed authored-post fingerprint.
- [Editorial strategy and ChatGPT discovery plan](internal/superpowers/plans/2026-10-17-blog-editorial-strategy.md) explains evidence, ordering, intent owners and the review loop. `scripts/blog-refreshes.json` is the historical October refresh list; `growth_loop.py` now picks refreshes.
- Every future draft must read its complete topic brief and verify current sources and a distinct contribution. Readiness is a separate review; drafting cannot grant itself publication approval. The deployment build also rejects unreviewed new articles.
- [Growth scorecard](reports/organic-growth-scorecard.md) is reproducible with `python3 scripts/growth_scorecard.py`. Website clicks, store installs and activation remain separate; missing inputs remain unknown.
- [Delivery ledger](internal/superpowers/plans/2026-10-17-seo-delivery-progress.md) records implementation, checks and unresolved external evidence.

The installed schedule lives at `~/Library/LaunchAgents/com.inboxcleaner.dailyblog.plist`; a copy is versioned at `scripts/com.inboxcleaner.dailyblog.plist`. After editing the copy, install and reload it:

```bash
cp scripts/com.inboxcleaner.dailyblog.plist ~/Library/LaunchAgents/
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.inboxcleaner.dailyblog.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.inboxcleaner.dailyblog.plist
```

## Local cleanup tools

- [Gmail search builder and checker](https://inbox-cleaner.vercel.app/tools/gmail-cleanup-search-builder/) — manual sender/category/date/size criteria, editable query, static checks and an explicit Gmail search handoff. It never selects or deletes mail.
- [Storage troubleshooter](https://inbox-cleaner.vercel.app/tools/gmail-storage-troubleshooter/) — enter optional quota figures and a symptom for scoped next steps. No account scan or reclaimed-space estimate.

Inputs stay in page memory and are not saved to the tool URL, local storage or analytics. Opening a chosen query in Gmail sends it to Google; Copy puts it on the clipboard.

## Privacy

**Chrome extension:**
- **No extension API or OAuth client** — the content script reads rendered sender/date information and operates Gmail’s interface; it makes no independent network requests
- **Local cache** — scan results live in `chrome.storage.local` on your device, separated by verified Gmail account
- **Local receipts** — the last 20 cleanup receipts record the action, scope, per-batch outcome and sender addresses; no message bodies, subjects, credentials or telemetry
- **Account checks** — the signed-in address is read from Gmail’s own account control. If it cannot be read unambiguously, cleanup is blocked rather than guessed
- **Trash recovery** — ordinary mail can normally be restored for up to 30 days unless permanently removed sooner. Archive stays searchable and does not free storage. The extension has no separate one-click Undo.

**Web app:** all API calls go directly from your browser to `gmail.googleapis.com`; only `From`/`Date` headers are read.

[Full privacy policy →](https://inbox-cleaner.vercel.app/privacy.html)

---

## Chrome Extension setup

1. Clone or download this repo
2. Open `chrome://extensions` → enable **Developer mode** (top right)
3. **Load unpacked** → select the repo root folder (not `docs/`)
4. Click the 📥 icon in your Chrome toolbar

**Updating an existing unpacked installation:** replace its files with the new package (or keep using this repo folder), click **Reload** on Inbox Cleaner at `chrome://extensions`, then **reload the Gmail tab** before clicking the extension's Refresh button. Chrome does not replace content scripts already running in an open Gmail tab when the extension is updated. The checked-in zip files may lag this source; rebuild the package if you distribute one.

No sign-in step — the extension reads whichever Gmail tab you already have open.

---

## Tech stack

| Layer | Detail |
|-------|--------|
| Auth (web app) | Google Identity Services `initTokenClient` — token flow, no backend |
| Auth (extension) | None — content script reads the page you're already signed into |
| Scan (extension) | Content-script DOM automation — category searches and Gmail pagination |
| Cleanup (extension) | Gmail's native "select all conversations that match this search" bulk action, Trash or Archive |
| Storage | `localStorage` (web) · `chrome.storage.local` (extension) |
| Framework | None — vanilla JS; static discovery build with Node, Python publishing gate |

---

## Folder structure

```
inbox-cleaner/
├── docs/               ← Static website (Vercel), guides and local tools
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   └── privacy.html
├── content.js          ← Extension content script (Gmail DOM automation)
├── parsing.js          ← Pure parsing/aggregation logic (shared with test/)
├── popup.html          ← Extension popup
├── popup.css
├── popup.js
├── manifest.json       ← Manifest V3
├── test/               ← Node built-in test runner (`node --test`)
└── icons/
```

---

## Known limitations

- **Sender discovery reflects Gmail's category tabs** — the scan walks Primary/Social/Promotions/Updates/Forums, paginating each to the end. A sender who appears in none of those tabs will not be discovered.
- **The total is Gmail's count for the reviewed search.** Up to the top 250 discovered senders are counted. Conversations can contain several senders, so a sum of sender counts is an upper bound, not a unique-message or storage guarantee. An inexact or unavailable union count is shown as unknown, and no moved-conversation total is claimed.
- **Protections are query-level** — starred, important and optionally unread mail, plus an optional `before:` date, are excluded from both the review count and the action. Gmail's native selection still decides which conversations match.
- **Account binding is required** — the signed-in address must be readable from Gmail's account control. If the address is absent, ambiguous across tabs, or changes mid-run, the run is refused or discarded; nothing is guessed or written to another account.
- **One scan supports 10,000+ conversations** — the extension follows Gmail's Older control until the final page, even when the result counter is unavailable. An unresponsive page produces an incomplete-scan error rather than silently reporting success. The safety guard is 500 pages per category (up to 50,000 conversations per category at Gmail's 100-per-page setting).
- **Scan duration varies** — it paginates category views and then runs searches per counted sender. Fixture tests do not establish live performance or installed-package reliability.
- **The scan/cleanup flow depends on Gmail's DOM structure** and may need selector updates if Gmail changes its markup — see the `SELECTORS` object in `content.js`. Gmail search operators (`-in:trash`, `-is:starred`, `-is:important`, `-is:unread`, `before:`) and the Archive/Delete toolbar controls require live verification.
- **English Gmail UI only** — action-button and pagination selectors may not match other locales. Unsupported locales fail closed before any click.

---

## Contributing

PRs welcome. Useful areas:

- **Virtual scrolling** for large sender lists (10k+ unique senders)
- **Undo snackbar** — surface a Restore button after trashing, valid for the session

---

## License

MIT
