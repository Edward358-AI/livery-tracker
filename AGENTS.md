# AGENTS.md

Guide for AI coding agents (Antigravity, Claude Code, Codex, ...) working on this repo.
Read [README.md](README.md) for what the tracker does from a user's point of view;
this file covers what you need to change the code without breaking it.

## What this is

A Python 3.12 Telegram bot that watches a list of special-livery aircraft
(the *watchlist*) and tracks every leg they fly into or out of the owner's
airports (OAK, SFO, SJC). It posts one daily *digest* message that it edits in
place all day. The owner and their friends plan real plane-spotting trips from
it, so a wrong line in the digest costs someone a wasted trip. Accuracy beats
features.

Zero-cost by design: free/public data only (FR24 web endpoints, adsb.fi,
adsb.lol, OurAirports). **Never add a paid API or one that needs an API key.**

## Ground rules from the owner

- **Never release** unless the owner explicitly asks. Releases go only through
  `.\release.ps1 X.Y.Z` (bumps `__version__`, runs tests, commits, tags,
  pushes, creates the GitHub release). Friends' installs auto-update from
  published releases, so a release ships to everyone within a day.
- **Don't commit or push** unless asked. Commit messages end with your
  tool's co-author line if it has one.
- **The live tracker runs from this checkout.** On the owner's PC it is a
  Windows service (NSSM, name `livery-tracker`) running this working tree.
  Your edits go live the next time the service restarts, with no pull needed.
  Restarting it needs admin rights; ask the owner.
- **Don't start a second copy of the bot.** One Telegram bot token allows one
  running instance; a second one causes `Conflict` errors for both. Use the
  tests instead of running the app.
- **`data/` is live state, not fixtures.** Read it freely to debug; don't edit
  it unless the owner asks (and back up whatever you touch first).

## Commands

```powershell
.\.venv\Scripts\python.exe -m pytest -q          # full suite, ~300+ tests, under a minute
.\.venv\Scripts\python.exe -m pytest tests/test_digest.py -q
```

Tests are fully offline: `tests/conftest.py` points `LT_DATA_DIR` at a temp dir
and stubs the incidental network lookups. A test that exercises
`airports` or `adsb.fr24_touchdown_time` directly must re-patch them itself.
Every behaviour change ships with a test.

## Layout

| Module | Role |
|---|---|
| `tracker.py` | Scheduler and per-leg state machine (mirror-and-verify). The heart; most bugs live here. |
| `schedule_provider.py` | Harvests schedules from FR24's public web endpoints. |
| `adsb.py` | Live positions: adsb.fi / adsb.lol first, FR24 as backstop. Also FR24 trail touchdown lookup. |
| `digest.py` | Renders the digest and keeps it as one anchored set of messages, edited in place. |
| `flights.py` | `FlightEvent` / `FlightStore` (`flights_today.json`), journal and history logs. |
| `bot.py` | Telegram commands (`/add`, `/remove`, `/info`, `/view`, `/refresh`, `/rebuild`, ...). |
| `config.py` | `.env` credentials, `config_and_watch.json`, `atomic_write_json`, `normalize_reg`. |
| `resolver.py` / `aircraft.py` | Aircraft metadata (airline, model, type code) and `/info` dossier. |
| `airports.py` | OurAirports lookup (coordinates, field elevation). |
| `throttle.py` / `web.py` | Rate limiting and shared HTTP for the free APIs. Respect them. |
| `updater.py` | Self-update from GitHub Releases (disabled in git checkouts and Docker). |
| `app.py` / `__main__.py` / `setup_wizard.py` | Wiring, entry point, first-run wizard. |

## How tracking works (don't break these)

- **Mirror-and-verify.** FR24 is the schedule source. Pending legs mirror it via
  an hourly sync plus a 15-minute hot pass for legs about to go live.
- **Live window.** From T-1h (`LIVE_LEAD`) a leg is LIVE and polled every
  120 s on ADS-B. A live leg that ADS-B has never seen stays with the mirror.
- **Telemetry can hold a leg; only the source can kill it.** Seeing the plane
  keeps a leg alive, but cancelling or withdrawing a leg needs the schedule
  source to say so. Not seeing a plane is never proof it isn't flying.
- **Conclusions are verified.** LANDED/DEPARTED are re-checked against FR24
  about 25 min later (`VERIFY_DELAY`). Give up 3 h past schedule
  (`LIVE_MAX_OVERRUN`).
- **Touchdown time** is projected from the last airborne fix's descent rate
  against field elevation, not taken as the poll time. FR24's own ETAs are
  gate times; wheels-down runs about 10 min earlier.
- **Registrations:** `VH-ZNJ` and `VHZNJ` are the same aircraft. Compare with
  `normalize_reg()` / `Config.watched_as()`, but store the spelling the user typed.

## Digest conventions

- Line format: livery first in bold, identity last, e.g.
  `🟡 <b>Livery</b> — SEA➔SFO AS1234, ETA 3:45 PM · <a href=FlightAware>N123AB</a> (B738)`.
  No livery → the bold linked tail leads. Telegram HTML parse mode.
- `≈` marks our own projection; `~` marks a time adopted from the source.
  Keep that distinction.
- Per-line timezones are stripped; the footer carries it. All times use the
  **machine's local timezone**.
- Edited in place all day; part-count changes grow or shrink at the tail. The
  only full repost is the morning rollover. `refresh()` is serialized by a
  lock. Never introduce a delete-and-resend path.
- Telegram limits: 4096 UTF-16 units per message; a bot can't delete its own
  messages after 48 h.

## Debugging a wrong digest line

1. `grep <TAIL> data/journal*.jsonl`. Every state change is journaled with
   the code path (`trigger`) and the data it acted on (`evidence`). Start here.
2. `data/history.jsonl` has every concluded leg with final telemetry
   (accuracy auditing; `touchdown_at` vs `touchdown_fr24_at`).
3. `tracker.log` in the repo root (rotated copies are `tracker-<timestamp>.log`).

## Gotchas that have bitten before

- **State writes go through `atomic_write_json`** (temp file + fsync + replace).
  A power cut once zeroed `flights_today.json`; loaders now quarantine corrupt
  files instead of crashing. Keep it that way.
- **Iterate snapshots** (`list(config.watchlist.items())`) in any async loop: a
  user's `/remove` can land mid-iteration.
- **`FlightStore()` rehydrates from disk.** In tests, shrink a store with
  `remove_where`; don't build a second store in the same data dir.
- **Windows PowerShell 5.1:** `Get-Content`/`Set-Content` default to ANSI and
  mangle the emoji and `➔`/`≈` in this repo. Read and write files as UTF-8
  explicitly. Run `release.ps1` without `2>&1`; with it, git's harmless stderr can abort the script.
  Avoid double quotes inside commit messages passed from PowerShell.
- Long-form design notes from past work live in `docs/superpowers/`.
