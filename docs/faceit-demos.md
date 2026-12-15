# FACEIT demos

[`tools/faceit_fetch.py`](../tools/faceit_fetch.py) fetches a player's recent FACEIT CS2 demos into one folder, for the
[shot report](shot-report.md) and the [progress report](progress-report-plan.md). Python 3.14, standard library only
(CS2 demos come as `.dem.zst`; `compression.zstd` is new in 3.14).

## Setup

1. Register at [developers.faceit.com](https://developers.faceit.com), create an app in App Studio and a **server
   side** API key.
2. Put the key in `.env` at the repo root (git ignores it):

   ```
   FACEIT_API_KEY=<key>
   ```

   An environment variable of the same name takes precedence.
3. Optional: add [`tools/faceit_bigbutton.user.js`](../tools/faceit_bigbutton.user.js) to Violentmonkey (tested in
   Firefox) in the browser that opens links: dashboard, **+**, paste the file, save. Check: a room opened with
   `#getdemo` at the end of its address shows Watch demo filling the screen. The tab closes 8 s after your click
   (longer while a Cloudflare check is on screen).

## Running

```powershell
py -3.14 -I tools\faceit_fetch.py --nickname NAME --open
```

- Lists the player's newest matches (`--limit`, default 20) and skips demos already in the folder.
- Each demo is saved as `<date>_<map>_<match id>.dem` in `../demos/faceit` (`--out`), so names sort by date.
- `--open`: opens one match room at a time in the default browser. Click **Watch demo**; when the file is in Downloads
  (`--downloads`), the script unpacks it and opens the next room. `--wait` minutes per demo, default 15.
- Without `--open`: unpacks demos already in Downloads and lists the missing ones.
- The originals stay in Downloads (about 200 MB each).

## Why a click

- The demo download needs the Downloads API scope, which a Data API key lacks (`403 no valid scope provided`). Apply at
  [fce.gg/downloads-api-application](https://fce.gg/downloads-api-application) (answer in about 30 days). With the
  scope, the script downloads without the browser; no change needed.
- The demo CDN refuses direct requests, and Watch demo runs a Cloudflare Turnstile check. Tools don't get past it and
  shouldn't try: the click stays a person's.
- FACEIT rate-limits its pages (`429`): reloading many rooms quickly gets refused for a few minutes.

## Checks

[`tools/test_faceit_fetch.py`](../tools/test_faceit_fetch.py): file names, finding downloads, unpacking `.gz` and
`.zst` (the `.zst` test skips before Python 3.14), `.env` parsing.
