"""Steam playtime, read from the Steam Web API and logged so play can be counted per day.

Steam only reports running totals (minutes per game, forever and over the last two weeks), not
sessions. Run hourly, this script appends a line to records/gaming/steam_playtime.jsonl whenever
any total has moved, so the difference between two lines is play inside that hour or so.
records/gaming/steam_library.json holds the current library.

The API key is personal: it comes from the STEAM_API_KEY environment variable (a GitHub secret
in the hourly workflow) or records/gaming/private/steam_api.json on Liam's computer, and is
never written anywhere else. Standard library only, so the workflow needs no installs.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any
from urllib import parse, request

__all__ = ["LIBRARY", "PLAYTIME", "STEAM_ID", "apply_snapshot", "fetch_owned_games", "read_key"]

STEAM_ID = "76561199575615754"
LIBRARY = Path("records/gaming/steam_library.json")
PLAYTIME = Path("records/gaming/steam_playtime.jsonl")
KEY_FILE = Path("records/gaming/private/steam_api.json")
OWNED = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"


def read_key(root: Path) -> tuple[str, str]:
    key, steam_id = os.environ.get("STEAM_API_KEY", "").strip(), os.environ.get("STEAM_ID", "").strip() or STEAM_ID
    if not key and (root / KEY_FILE).is_file():
        stored = json.loads((root / KEY_FILE).read_text(encoding="utf-8"))
        key, steam_id = str(stored.get("apiKey", "")).strip(), str(stored.get("steamId") or steam_id)
    return key, steam_id


def fetch_owned_games(key: str, steam_id: str) -> list[dict[str, Any]]:
    query = parse.urlencode({"key": key, "steamid": steam_id, "include_appinfo": 1, "include_played_free_games": 1, "format": "json"})
    with request.urlopen(f"{OWNED}?{query}", timeout=20) as reply:
        games = json.load(reply).get("response", {}).get("games", [])
    return [{"appid": int(g["appid"]), "name": str(g.get("name", g["appid"])), "minutes": int(g.get("playtime_forever", 0)),
             "twoWeeks": int(g.get("playtime_2weeks", 0)), "lastPlayed": int(g.get("rtime_last_played", 0))} for g in games]


def apply_snapshot(root: Path, games: list[dict[str, Any]], now: datetime) -> bool:
    """Record the totals if any changed since the last line. True when something was written."""
    log = root / PLAYTIME
    lines = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()] if log.is_file() else []
    totals: dict[str, int] = {}
    for line in lines:
        totals.update(line["minutes"])
    current = {str(g["appid"]): g["minutes"] for g in games}
    changed = {appid: minutes for appid, minutes in current.items() if totals.get(appid) != minutes}
    if lines and not changed:
        return False
    entry: dict[str, Any] = {"at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "minutes": changed if lines else current}
    if not lines:
        entry["twoWeeks"] = {str(g["appid"]): g["twoWeeks"] for g in games if g["twoWeeks"]}
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(entry, separators=(",", ":"), sort_keys=True) + "\n")
    library = {"steamId": STEAM_ID, "updatedAt": entry["at"],
               "games": sorted(({k: g[k] for k in ("appid", "name", "minutes", "lastPlayed")} for g in games),
                               key=lambda g: (-g["minutes"], g["name"]))}
    (root / LIBRARY).write_text(json.dumps(library, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    key, steam_id = read_key(args.root)
    if not key:
        print("Steam: no STEAM_API_KEY secret and no private key file; nothing recorded.")
        return 0
    try:
        games = fetch_owned_games(key, steam_id)
    except OSError as error:  # a Steam outage should not fail the hourly job
        print(f"Steam: the API did not answer ({type(error).__name__}); trying again next hour.")
        return 0
    wrote = apply_snapshot(args.root, games, datetime.now(timezone.utc))
    played = sum(g["minutes"] for g in games) / 60
    print(f"Steam: {len(games)} games, {played:,.0f} h in total; " + ("playtime moved, logged." if wrote else "no change."))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
