# viewstats.py — Pretty terminal stats for your YouTube Music Tracker

import sqlite3
from pathlib import Path
from tracker_core import (
    total_minutes_listened,
    top_songs,
    top_artists,
    top_albums
)

DB_PATH = Path("db/ytmusic.db")

# ----------- Helpers for pretty printing -------------
def section(title):
    print("\n" + "═" * 60)
    print(f" 🎧 {title}")
    print("═" * 60)

def show_list(title, items, limit=10):
    section(title)
    if not items:
        print("  No data available yet.\n")
        return
    for i, (name, count) in enumerate(items[:limit], start=1):
        print(f"  {i:2}. {name} — {count} plays")
    print()

# ----------- Main display -------------
def main():
    if not DB_PATH.exists():
        print("❌ Database not found! Run an import first.")
        return

    conn = sqlite3.connect(DB_PATH)

    # Total minutes
    mins = total_minutes_listened(conn)
    section("TOTAL MINUTES LISTENED")
    print(f"  ⏱️  {round(mins, 2)} minutes\n")

    # Top songs
    songs = top_songs(conn, limit=20)
    show_list("TOP SONGS", songs, limit=10)

    # Top artists
    artists = top_artists(conn, limit=20)
    show_list("TOP ARTISTS", artists, limit=10)

    # Top albums
    albums = top_albums(conn, limit=20)
    show_list("TOP ALBUMS", albums, limit=10)

    conn.close()

if __name__ == "__main__":
    main()
