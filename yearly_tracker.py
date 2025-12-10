# yearly_tracker.py — YT-DLP ENRICHED VERSION
import sqlite3
from pathlib import Path
import sys

from tracker_core import (
    init_db,
    yearly_wrapped,
    export_json_report,
    enrich_with_ytdlp
)

DB = Path("db/ytmusic.db")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python yearly_tracker.py YEAR [--enrich]")
        sys.exit(1)

    year = int(sys.argv[1])
    enrich_flag = "--enrich" in sys.argv

    init_db()
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    # ---------- Optional YT-DLP enrichment ----------
    if enrich_flag:
        print(f"Enriching missing durations for YEAR {year} using yt-dlp…")

        cur.execute("""
            SELECT id, video_id, title, artist
            FROM plays
            WHERE duration_seconds IS NULL
              AND strftime('%Y', play_ts) = ?
        """, (str(year),))

        rows = cur.fetchall()

        for idx, (row_id, video_id, title, artist) in enumerate(rows):
            vid = video_id or title
            meta = enrich_with_ytdlp(vid)

            if meta:
                duration = meta.get("duration")
                uploader = meta.get("uploader")

                cur.execute("""
                    UPDATE plays
                    SET duration_seconds = ?, artist = COALESCE(artist, ?)
                    WHERE id = ?
                """, (duration, uploader, row_id))
                conn.commit()

            # progress log
            if idx % 10 == 0:
                print(f"Enriched {idx}/{len(rows)} entries...")

    # ---------- Generate yearly wrapped ----------
    report = yearly_wrapped(conn, year)
    out = Path("reports") / f"yearly_{year}.json"
    export_json_report(report, out)

    print("Yearly report saved →", out)

    conn.close()
