# Architecture

This project turns public event data into static calendar files. It does not host a server. A static landing page explains the calendar and lists upcoming events.

## Pipeline

1. Load confirmed seed events from `data/manual_events.json`.
2. Load source definitions from `data/sources.json`.
3. Skip disabled sources and record the reason in `sources.json`.
4. Fetch each enabled source with a normal public HTTP request. Sources with `follow_links` are read as an index, then each matching page is fetched.
5. Discover the simplest usable format: iCal, RSS, Atom, API JSON, JSON-LD, then HTML fallback.
6. Extract raw events.
7. Normalize venue aliases, timezone, dates, categories, URLs, and source metadata.
8. Drop historical events and events outside the tracked Bukit Jalil venue cluster.
9. Deduplicate same-date, same-venue title variants.
10. Add shows from `gap_filler` sources on dates when their venue has nothing else listed.
11. Write static files to `public/`.

## Recovering From Source Failures

1. **Retry.** Timeouts, dropped connections and 429/500/502/503/504 responses are retried twice, after 3 and 10 seconds, or after `Retry-After` if that is longer (up to 30 seconds). Refusals such as 403 are not retried or worked around.
2. **Reuse.** If a source still fails, or a core source returns fewer than its `min_events`, its last good events are used instead, for up to 7 days. They go through the same filters, so past shows still drop out. A show cancelled during an outage can linger until the source recovers or the 7 days end.

Reuse never hides a failure: the source keeps its real status in `sources.json`, core-source alerts still fire, and `health.json` lists it under `recovered_sources`. A source that succeeds with no listings is trusted, unless `min_events` says otherwise.

The workflow keeps the last good events in the GitHub Actions cache. Without that file, runs behave as if there were nothing to reuse. Locally, pass `--last-good <file>` to turn this on.

## Public Data Boundary

Allowed:

- Public HTML pages.
- Public RSS, Atom, and iCal feeds.
- Public API endpoints linked from page headers or documented by the source.
- JSON-LD or structured data embedded in public pages.
- Search-indexed public event pages used as manual seed references.

Not allowed:

- Login-only pages.
- Queue or checkout-only data.
- CAPTCHA solving.
- Cloudflare or bot-challenge bypass.
- Aggressive crawling.
- Private APIs discovered from authenticated sessions.

If a source blocks ordinary HTTP access, mark it as disabled in `data/sources.json` and explain why in `note`.

## Event Model

The normalized event fields are:

- `id`: stable UID used by iCalendar clients.
- `title`: event name.
- `start`: Malaysia-local event start.
- `end`: optional event end.
- `venue`: normalized to one of the tracked Bukit Jalil venues.
- `address`: venue address when known.
- `url`: best source URL.
- `category`: broad category such as `Concert` or `Sports`.
- `description`: short source-backed note.
- `status`: normally `CONFIRMED`.
- `confidence`: derived from source priority.
- `sources`: source IDs, names, URLs, and extraction methods.

Tracked venues:

- Bukit Jalil National Stadium / TM Stadium Nasional
- Unifi Arena / Axiata Arena
- National Hockey Stadium

## Outputs

- `events.ics`: calendar subscription feed.
- `events.json`: normalized event list.
- `sources.json`: source audit log, including skipped and failed sources.
- `health.json`: generation timestamp, event and source counts, alerts, and failed, recovered and empty sources.
- `index.html`: landing page, copied from `site/` by the workflow. It builds its subscribe links from its own address, so they survive a move.
- `_headers`: Cloudflare Pages response headers for calendar and JSON files.

Generated files are intentionally static so GitHub Pages or Cloudflare Pages can serve them without a backend.

## Calendar Subscriptions

Users should subscribe to the hosted `events.ics` URL instead of importing it. A subscription lets iOS and other calendar clients poll the URL for updates.

The feed includes:

- Stable `UID` values, so clients update existing events.
- `X-PUBLISHED-TTL:PT6H`.
- `REFRESH-INTERVAL;VALUE=DURATION:PT6H`.
- `X-WR-CALNAME` and `X-WR-CALDESC`.

Client polling intervals are controlled by the calendar app. The TTL and refresh fields are hints, not guarantees.
