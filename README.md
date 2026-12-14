# ServerBudget price tools

The price-capture and comparison scripts used by the ServerBudget site group. They fetch published prices from official provider pages twice in isolated browser contexts, compare the two reads, and write a dated report. The group's public sites are [serverbudget.com](https://serverbudget.com) (VPS and hosting price comparisons) and [couponbun.com](https://couponbun.com) (coupon and renewal-price pages). The daily refresh installed here currently targets couponbun.com.

## What is in here

- `couponbun_refresh_fetch.js` — Node script. Fetches every configured official URL twice, in two separate Chrome CDP browser contexts. It records the page text verbatim; if a page is geo-redirected, behind a security check, or empty, that is written down rather than turned into a number.
- `couponbun_daily_refresh.py` — Python comparator. Reads the day's `fetch.json`, extracts the price fields for each watch section, applies the two-pass and readability guards, and writes a dated report plus a JSONL log. A field that cannot be read is recorded as `取不到` ("not obtained"); it never borrows yesterday's value.
- `build_couponbun_refresh_config.py` — Regenerates the page/watch-section config from the public sitemap and the ledger page.
- `couponbun_index_diff.py` — Compares the ledger index against the public sitemap.
- `couponbun_daily_refresh_run.sh` — One-command runner for a given date: start Chrome CDP if needed, fetch twice, then compare.
- `reports/` — Weekly price-comparison snapshots of couponbun.com. One dated markdown file per week; raw capture logs are not committed.

## Rules baked into the scripts

Two independent reads per URL; disagreement, geo-currency redirects, security-check pages and empty bodies are reported as unreadable, not as a price. Every reported number keeps the official page it came from and the date it was read. A failed field never falls back to an older reading, and an uncaught error produces a crash row instead of a silent exit.

## Running it

The scripts keep the same paths used on the production machine, so edit `ROOT` in the Python files and the shell runner to point at your own checkout before running. The fetcher needs a local Chrome remote-debugging endpoint at `http://127.0.0.1:9222` (see the runner for the launch flags). Then:

```bash
bash couponbun_daily_refresh_run.sh 2026-12-11
```

The runner writes raw observations under `.verify/couponbun-daily-refresh/<YYYYMMDD>/` and the comparator writes `couponbun-daily-refresh-report.md` and `couponbun-daily-refresh-log.jsonl`.

## Data policy

No credentials, API keys, account passwords or private-network addresses are included. The only local address is the browser debug port above. Prices are read from public official pages; the scripts do not publish or alter them.
