# monthly_tracker.py — YT-DLP ENRICHED VERSION
import sqlite3
from pathlib import Path
import sys

from tracker_core import (
    init_db,
    monthly_wrapped,
    export_json_report,
    enrich_with_ytdlp
)

DB = Path("db/ytmusic.db")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python monthly_tracker.py YEAR MONTH [--enrich]")
        sys.exit(1)

    year = int(sys.argv[1])
    month = int(sys.argv[2])
    enrich_flag = "--enrich" in sys.argv

    init_db()
    conn = sqlite3.connect(DB)

    # Optional enrichment of missing durations for this month's songs
    if enrich_flag:
        print("Enriching missing durations for this month via yt-dlp…")
        cur = conn.cursor()

        # Get all rows for this month where duration_seconds is NULL
        cur.execute("""
            SELECT id, video_id, title, artist
            FROM plays
            WHERE duration_seconds IS NULL
              AND strftime('%Y', play_ts) = ?
              AND strftime('%m', play_ts) = ?
        """, (str(year), f"{month:02d}"))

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

            if idx % 10 == 0:
                print(f"Enriched {idx}/{len(rows)} entries...")

    # Generate wrapped report
    report = monthly_wrapped(conn, year, month)
    out = Path("reports") / f"monthly_{year}_{month:02d}.json"
    export_json_report(report, out)

    print("Monthly report saved →", out)

    conn.close()
