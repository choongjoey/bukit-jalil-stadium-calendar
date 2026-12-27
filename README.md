# Bukit Jalil Stadium Calendar

Aggregates upcoming events for the Bukit Jalil venue cluster and publishes static calendar files.

Subscribe at <https://choongjoey.github.io/bukit-jalil-stadium-calendar/>.

The public contract is:

- `public/events.ics` - iCalendar subscription feed
- `public/events.json` - normalized events
- `public/sources.json` - source fetch and parser audit
- `public/health.json` - run health summary

The landing page is one static file, `site/index.html`. It reads `events.json` and `health.json` in the browser, and the workflow copies it into `public/`.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the pipeline design and [docs/SOURCES.md](docs/SOURCES.md) for source maintenance notes.

Tracked venues:

- Bukit Jalil National Stadium / TM Stadium Nasional
- Unifi Arena / Axiata Arena
- National Hockey Stadium

## Current Sources

Enabled sources: Live Nation, Ticket2U, iLasso, Fantopia, Star Planet, Taomeo, MyTicket Asia, Hello Universe, Songkick, Concerts50, Ticketmelon, FAM, KL Concert and Balconyview. Blocked or unsuitable sources stay disabled with a note instead of using workarounds.

For current event and failure counts, see the published [health.json](https://choongjoey.github.io/bukit-jalil-stadium-calendar/health.json).

## Calendar Subscription

Subscribe to the hosted `events.ics` URL. Do not download and import the file, because imports are one-time copies.

For iOS:

1. Copy `https://choongjoey.github.io/bukit-jalil-stadium-calendar/events.ics`.
2. Open Calendar settings.
3. Add a subscription calendar.
4. Paste the URL.

You can also use the `webcal://` form of the same URL if the host supports opening calendar subscription links.

## Source Policy

Every configured source is evaluated in this order:

1. Native iCal/ICS feed
2. RSS/Atom feed
3. Official JSON/API endpoint
4. JSON-LD embedded in HTML
5. Stable HTML fallback parsing

Full site-specific parsing should be added only when none of the simpler formats are available.

The project uses public data only. Do not bypass login walls, queues, Cloudflare challenges, CAPTCHAs, rate limits, or anti-bot pages. If a source blocks normal HTTP access, mark it as skipped and document the reason.

## Local Run

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/kl-stadium-calendar --output public
```

Preview the landing page at <http://localhost:8000>:

```bash
cp site/index.html public/ && python3 -m http.server -d public
```

Run tests:

```bash
.venv/bin/pytest
```

Run lint:

```bash
.venv/bin/ruff check .
```

## Deployment

The included GitHub Actions workflow runs daily and publishes `public/` to GitHub Pages. Enable Pages in the repository with GitHub Actions as the source.

If `https://choongjoey.github.io/bukit-jalil-stadium-calendar/events.ics` returns a GitHub Pages 404 while the workflow succeeds, check the repository's Pages setting. The source must be `GitHub Actions`; `Deploy from a branch` serves the README/Jekyll site and will not expose the generated `public/` files.

Cloudflare Pages can serve the same `public/` directory. The generated `_headers` file sets `events.ics` to `text/calendar` and adds cache headers. GitHub Pages ignores `_headers`, but still serves the static file at a stable URL.

## Source Configuration

Edit `data/sources.json` to add or tune sources. Prefer source URLs that are already narrowed to the stadium, organizer, or event category.

Each source supports:

- `id`: stable source identifier
- `name`: display name
- `url`: page/feed/API endpoint
- `priority`: lower numbers win conflicts
- `allowed_methods`: optional list of method names
- `venue_aliases`: optional venue names that should be accepted for that source
- `enabled`: optional boolean; set `false` for blocked or unsuitable public sources
- `note`: optional explanation for skipped sources
- `request_json`: optional POST JSON payload for public JSON endpoints
- `request_pages`: optional page count for paginated POST JSON sources
- `follow_links`: optional regex; treats `url` as an index (sitemap or HTML listing) and reads every linked page whose URL matches
- `gap_filler`: optional boolean; the source only adds a show when no other source lists anything at that venue on that date
- `max_pages`: safety limit for `follow_links` (default 80); the source errors instead of silently reading a subset
- `min_events`: optional; marks a core source and alerts when it returns fewer raw events (see [Source health alerts](#source-health-alerts))

`data/manual_events.json` contains high-confidence seed events from official or near-official pages. Keep this file small and source-backed; it exists because several Malaysian event sites do not expose reliable feeds or JSON-LD.

## Maintenance Loop

1. Run `.venv/bin/kl-stadium-calendar --output public`.
2. Check `public/health.json` for event and failure counts.
3. Check `public/sources.json` for each source's method and error.
4. Promote confirmed events from official pages into `data/manual_events.json` only when live extraction cannot read them.
5. Add tests when a new extractor or source shape is introduced.

### Source health alerts

Sources with `"min_events": N` in `data/sources.json` are core sources. If one errors or returns fewer than N raw events, `health.json` lists it under `alerts`. The workflow still publishes the feed, then its `health` job fails, so GitHub sends a failed-run email. Add `min_events` to any new source that should always have listings; leave it off sources that are often legitimately empty.

When a source fails, the workflow retries temporary errors, then reuses its last good events for up to 7 days. These appear under `recovered_sources` in `health.json`. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#recovering-from-source-failures).
