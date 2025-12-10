# live_server.py — YT-DLP ENRICHED VERSION
from flask import Flask, request, jsonify
import sqlite3
from pathlib import Path
import datetime
import sys

from tracker_core import (
    init_db,
    insert_plays,
    enrich_with_ytdlp
)

DB = Path("db/ytmusic.db")
init_db()

app = Flask(__name__)

# Should we enrich live plays?
ENRICH_LIVE = ("--enrich" in sys.argv)

def enrich_play(play):
    """
    Enriches a single play dict using yt-dlp.
    Adds duration_seconds, and fills missing artist from uploader.
    """
    vid = play.get("video_id") or play.get("title")
    meta = enrich_with_ytdlp(vid)

    if meta:
        # assign duration
        play["duration_seconds"] = meta.get("duration")

        # if no artist from YouTube Music, use uploader
        if not play.get("artist") and meta.get("uploader"):
            play["artist"] = meta["uploader"]

        # canonical title
        if meta.get("title"):
            play["title"] = meta["title"]

    return play


@app.route("/health")
def health():
    return "ok"


@app.route("/webhook/play", methods=["POST"])
def receive_play():
    data = request.get_json()
    if not data:
        return jsonify({"error": "invalid json"}), 400

    # Normalize timestamp
    play_ts = data.get("play_ts")
    if isinstance(play_ts, (int, float)):
        dt = datetime.datetime.fromtimestamp(int(play_ts))
        data["play_ts"] = dt.isoformat()

    # Build play row
    play = {
        "video_id": data.get("video_id"),
        "title": data.get("title"),
        "artist": data.get("artist"),
        "album": data.get("album"),
        "play_ts": data.get("play_ts"),
        "duration_seconds": data.get("duration_seconds"),
        "source": "extension"
    }

    # ---------- Optional yt-dlp enrichment ----------
    if ENRICH_LIVE:
        play = enrich_play(play)

    # Insert into DB
    conn = sqlite3.connect(DB)
    added = insert_plays(conn, [play])
    conn.close()

    return jsonify({"status": "ok", "inserted": added})


if __name__ == "__main__":
    # Run server on localhost:5000
    print("Live tracking server started!")
    print("YT-DLP enrichment =", "ON" if ENRICH_LIVE else "OFF")
    print("Send extension plays to http://127.0.0.1:5000/webhook/play")

    app.run(host="127.0.0.1", port=5000)
