"""Fetch a player's recent FACEIT CS2 demos into one folder.

The Data API lists the matches. The demo comes from the Downloads API when the key has its scope (apply at
https://fce.gg/downloads-api-application); otherwise --open opens each match room in the browser, and the script
unpacks each demo from the Downloads folder as soon as it arrives.

    py -3.14 -I tools/faceit_fetch.py --nickname NAME [--limit 20] [--open]

Each demo is saved as <date>_<map>_<match id>.dem, so names sort by date. The key is read from FACEIT_API_KEY, in the environment or in .env at the repo root.
"""

import argparse
import gzip
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

API = "https://open.faceit.com"
ROOM = "https://www.faceit.com/en/cs2/room/"
PACKED = (".dem.zst", ".dem.gz", ".dem")


class NoScope(Exception):
    pass


def call(key, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403) and path.startswith("/download/"):
            raise NoScope() from e
        raise SystemExit(f"FACEIT {e.code} on {path}: {e.read()[:200].decode(errors='replace')}")


def read_env(path):
    """KEY=value lines of a .env file; # comments and quotes allowed. Empty when the file is missing."""
    if not path.is_file():
        return {}
    pairs = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.partition("=")
        if sep and not name.strip().startswith("#"):
            pairs[name.strip()] = value.strip().strip("\"'")
    return pairs


def demo_name(match):
    day = time.strftime("%Y-%m-%d", time.gmtime(match.get("started_at") or 0))
    pick = (match.get("voting") or {}).get("map", {}).get("pick") or ["unknown"]
    return f"{day}_{pick[0]}_{match['match_id']}.dem"


def find_download(folder, match_id):
    """The newest finished demo file for the match in folder, preferring a packed one, or None.

    Firefox creates the file empty at the start and writes to <file>.part beside it; both mean not finished."""
    for suffix in PACKED:
        files = [p for p in folder.glob(f"*{match_id}*{suffix}")
                 if p.is_file() and p.stat().st_size and not p.with_name(p.name + ".part").exists()]
        if files:
            return max(files, key=lambda p: p.stat().st_mtime)
    return None


def unpack(src, dest):
    """Writes the demo in src (.dem, .dem.gz or .dem.zst) to dest. src stays."""
    name = src.name.lower()
    if name.endswith(".zst"):
        try:
            from compression import zstd
        except ImportError:
            raise SystemExit("unpacking .zst needs Python 3.14: run with py -3.14")
        opener = zstd.open
    elif name.endswith(".gz"):
        opener = gzip.open
    else:
        opener = open
    part = dest.with_name(dest.name + ".part")
    try:
        with opener(src, "rb") as f, open(part, "wb") as out:
            shutil.copyfileobj(f, out, 1 << 20)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    part.replace(dest)


def fetch_signed(key, demo_url, dest):
    signed = call(key, "/download/v2/demos/download", {"resource_url": demo_url})["payload"]["download_url"]
    packed = dest.with_name(dest.name + Path(urllib.parse.urlparse(demo_url).path).suffix)
    with urllib.request.urlopen(signed, timeout=60) as r, open(packed, "wb") as out:
        shutil.copyfileobj(r, out, 1 << 20)
    unpack(packed, dest)
    packed.unlink()


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    repo = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--nickname", required=True)
    ap.add_argument("--limit", type=int, default=20, help="newest matches to keep (default 20)")
    ap.add_argument("--out", type=Path, default=repo.parent / "demos" / "faceit")
    ap.add_argument("--downloads", type=Path, default=Path.home() / "Downloads")
    ap.add_argument("--open", action="store_true",
                    help="open the room of each missing demo in the browser and unpack the downloads as they arrive")
    ap.add_argument("--wait", type=float, default=15, help="minutes to wait for each download with --open (default 15)")
    args = ap.parse_args(argv)

    key = os.environ.get("FACEIT_API_KEY") or read_env(repo / ".env").get("FACEIT_API_KEY")
    if not key:
        raise SystemExit("put FACEIT_API_KEY=<key> in .env at the repo root (a FACEIT Data API server-side key)")
    args.out.mkdir(parents=True, exist_ok=True)

    player = call(key, "/data/v4/players?nickname=" + urllib.parse.quote(args.nickname))
    history = call(key, f"/data/v4/players/{player['player_id']}/history?game=cs2&limit={args.limit}")["items"]
    have = {p.stem.rsplit("_", 1)[-1] for p in args.out.glob("*.dem")}
    scope = True
    missing = []
    for item in history:
        if item["match_id"] in have or item.get("status", "finished").lower() != "finished":
            continue
        match = call(key, f"/data/v4/matches/{item['match_id']}")
        dest = args.out / demo_name(match)
        found = find_download(args.downloads, match["match_id"])
        if found:
            unpack(found, dest)
            print("unpacked", dest.name)
            continue
        urls = match.get("demo_url") or []
        if scope and urls:
            try:
                fetch_signed(key, urls[0], dest)
                print("downloaded", dest.name)
                continue
            except NoScope:
                scope = False
                print("the key has no Downloads API scope: download the demos in the browser")
        if urls:
            missing.append((dest, match["match_id"]))
        else:
            print("no demo yet", dest.name)

    if missing and args.open:
        # Watch demo runs a Cloudflare Turnstile check, so the click stays yours. One room at a time: the next opens
        # once this one's demo is in Downloads.
        print(f"opening {len(missing)} match rooms one at a time: click Watch demo in each")
        for dest, match_id in list(missing):
            webbrowser.open(ROOM + match_id + "#getdemo")  # faceit_bigbutton.user.js shows one large button
            deadline = time.monotonic() + args.wait * 60
            last = None
            while time.monotonic() < deadline:
                time.sleep(3)
                found = find_download(args.downloads, match_id)
                # Finished means the same size on two looks in a row: browsers differ in how they mark a download.
                size = found and (found, found.stat().st_size)
                if not found or size != last:
                    last = size
                    continue
                try:
                    unpack(found, dest)
                except Exception as e:  # truncated or corrupt: still downloading after all, look again
                    print("not ready yet:", e)
                    last = None
                    continue
                print("unpacked", dest.name)
                missing.remove((dest, match_id))
                break
            else:
                print("timed out", dest.name)
    for dest, _ in missing:
        print("missing", dest.name)
    if missing:
        print(f"{len(missing)} missing: run with --open to download them in the browser")
    print(f"{len(list(args.out.glob('*.dem')))} demos in {args.out}")


if __name__ == "__main__":
    main()
