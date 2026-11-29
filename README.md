# YAK

Your Accounts Keeper. Single-file personal finance app. Data stays in your browser.

## Live sharing (Ethereal)

`worker/` holds the small Cloudflare Worker that passes the encrypted household bills between phones. It deploys itself from GitHub Actions (`.github/workflows/sync.yml`): `dev` goes to a test Worker (`yak-sync-dev`, which also serves the dev build of YAK for trying on a phone), `main` goes to the live one (`yak-sync`). The result of each deploy is written to the `deploy-status` branch. It needs two repository secrets: `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`.

## Bill reminders (Ethereal 1.1)

The same Worker sends Web Push reminders at 7pm UK time (cron at 18:00 and 19:00 UTC; only the run at 7pm UK time sends). Phones send only their push address and a list of dates with a kind (`due`, `pay`, `dd`); the nudge carries just the kind, and `sw.js` writes the message on the phone from the figures it already holds. When a manager updates live-shared house bills, housemates with reminders on get a `chg` nudge. The VAPID key pair is created by the Worker the first time it is needed and kept in its KV namespace.

## Releasing

`python3 tools/release.py patch|minor|major "Bullet" ["Bullet" ["Bullet"]]` bumps every version field together (page title, both meta tags, `VERSION`/`REL`, a new version history entry, and the `sw.js` cache name). `name <NewName> "Bullet"` starts a new release name at 0.1.0 on dev and `final` makes it 1.0.0 when it merges to main. `python3 tools/release.py check` changes nothing and fails if any version field is out of step, the version history entry is missing or too long, or `sw.js` is empty or has lost a handler. GitHub Actions runs the check before every Worker deploy.
