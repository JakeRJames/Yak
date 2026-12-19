# YAK

Your Accounts Keeper. Single-file personal finance app. Data stays in your browser.

## Copyright

Copyright © 2026 Jake James. All rights reserved. YAK is not open source: no licence is granted to copy, modify or distribute any part of it without written permission. See [LICENSE](LICENSE).

## Live sharing (Ethereal)

`worker/` holds the small Cloudflare Worker that passes the encrypted household bills between phones. It deploys itself from GitHub Actions (`.github/workflows/sync.yml`): `dev` goes to a test Worker (`yak-sync-dev`, which also serves the dev build of YAK for trying on a phone), `main` goes to the live one (`yak-sync`). The result of each deploy is written to the `deploy-status` branch. It needs two repository secrets: `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`.

## Bill reminders (Ethereal 1.1)

The same Worker sends Web Push reminders at 7pm UK time (cron at 18:00 and 19:00 UTC; only the run at 7pm UK time sends). Phones send only their push address and a list of dates with a kind (`due`, `pay`, `dd`); the nudge carries just the kind, and `sw.js` writes the message on the phone from the figures it already holds. When a manager updates live-shared house bills, housemates with reminders on get a `chg` nudge. The VAPID key pair is created by the Worker the first time it is needed and kept in its KV namespace.

## Admin page and diagnostics (Ethereal 1.6)

Four quick taps on the release name at the foot of any page open the admin page, behind its own passcode (only a PBKDF2 hash is in `index.html`; to change it, replace the `ADMIN` hash). It shows this device's diagnostics and `yak.log`, the last 200 events (errors with stack traces, sync, reminders, import, update and recovery). When an uncaught error happens anyone gets a **Copy details** message, so a report can be sent without the passcode. Reports never include figures, names, invite keys or tokens.

## Releasing

`python3 tools/release.py patch|minor|major "Bullet" ["Bullet" ["Bullet"]]` bumps every version field together (page title, both meta tags, `VERSION`/`REL`, a new version history entry, and the `sw.js` cache name). `name <NewName> "Bullet"` starts a new release name at 0.1.0 on dev and `final` makes it 1.0.0 when it merges to main. `python3 tools/release.py check` changes nothing and fails if any version field is out of step, the version history entry is missing or too long, or `sw.js` is empty or has lost a handler. GitHub Actions runs the check before every Worker deploy.

## Tests

Every push to `dev` or `main` runs the tests in GitHub Actions, and the sync Worker only deploys if they pass.

- `tests/worker.test.mjs` (Node, `node --test tests/worker.test.mjs`): the sync Worker against an in-memory KV and fake push services — household claim and write token, bad input, push sign-up, encryption (decrypted by a separate RFC 8291 implementation), Test notifications and its rate limit, nudges on change, the 7pm-only evening run.
- `tests/test_*.py` (Python + Playwright, `pip install -r tests/requirements.txt && python -m playwright install chromium && python -m pytest tests -q`): YAK in a headless phone-sized browser, UK time, clock fixed at 15 Nov 2026.
  - `test_smoke.py`: YAK opens, every tab opens, the welcome tour runs, and every screen and prompt in the demo opens for Manager and Housemate (the list comes from `tools/build-demo.py`).
  - `test_calc.py`: a hand-worked household (figures in the file's notes) — totals, share for 1–3 people, saving and rate, this month's Payments, the 31st in short months, goal dates, monthly snapshots.
  - `test_data.py`: saving survives reopening, export then import round-trips, old budg.it and v4 files upgrade, non-YAK files are refused, imports keep live sharing on, housemates can't edit house bills.
  - `test_security.py`: names containing code show as text everywhere, shared bills can't be read or opened with the wrong key or household and tampering is caught, passcode right/wrong and never stored, locked app hides figures.
  - `test_admin.py`: four taps on the release name ask for the admin passcode, wrong ones are refused, errors are logged with stack traces and offer Copy details, and a report never carries figures, names, invite keys or tokens.
  - `test_release.py`: `tools/release.py check` passes, and catches an empty `sw.js` or a missed version field.

When a feature changes a figure on purpose, update the worked example in `test_calc.py` alongside it.
