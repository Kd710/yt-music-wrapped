# cli.py — Spotify-only version (NO yt-dlp)

import argparse
from pathlib import Path
import sqlite3

from tracker_core import (
    init_db,
    parse_takeout_file,
    insert_plays,
    enrich_missing_durations,   # <-- this is your Spotify enrichment function
    monthly_wrapped,
    yearly_wrapped,
    export_json_report
)

DB = Path("db/ytmusic.db")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--import", dest="imp", help="Path to takeout/MyActivity JSON file")
    p.add_argument("--fix-durations", action="store_true", help="Enrich missing durations & album/artist via Spotify")
    p.add_argument("--stats", action="store_true", help="Show general stats")
    p.add_argument("--monthly", nargs=2, metavar=("YEAR", "MONTH"), help="Generate monthly wrapped")
    p.add_argument("--yearly", type=int, help="Generate yearly wrapped")
    args = p.parse_args()

    init_db()
    conn = sqlite3.connect(DB)

    # IMPORT
    if args.imp:
        plays = parse_takeout_file(args.imp)
        print(f"Parsed {len(plays)} plays from {args.imp}")

        added = insert_plays(conn, plays)
        print(f"Inserted {added} new plays.")

    # SPOTIFY ENRICHMENT
    if args.fix_durations:
        print("Enriching using Spotify…")
        updated = enrich_missing_durations(conn)
        print(f"Updated {updated} rows.")

    # STATS
    if args.stats:
        from tracker_core import total_minutes_listened, top_songs, top_artists, top_albums
        print("Total minutes listened:", total_minutes_listened(conn))
        print("Top songs:", top_songs(conn, limit=10))
        print("Top artists:", top_artists(conn, limit=10))
        print("Top albums:", top_albums(conn, limit=10))

    # MONTHLY REPORT
    if args.monthly:
        year, month = map(int, args.monthly)
        report = monthly_wrapped(conn, year, month)
        out = Path("reports") / f"monthly_{year}_{month:02d}.json"
        export_json_report(report, out)
        print("Saved monthly report →", out)

    # YEARLY REPORT
    if args.yearly:
        year = args.yearly
        report = yearly_wrapped(conn, year)
        out = Path("reports") / f"yearly_{year}.json"
        export_json_report(report, out)
        print("Saved yearly report →", out)

    conn.close()
