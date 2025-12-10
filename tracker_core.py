# tracker_core_spotify_only.py
# Spotify-only enrichment (loose search). No yt-dlp used.
import sqlite3
from pathlib import Path
import json
import re
import datetime
import time
from dateutil import parser as dateparser
from typing import List, Dict, Any, Optional
import requests
import base64
import threading

# ------------------------
# Config (replace placeholders)
# ------------------------
DB_PATH = Path("db/ytmusic.db")
DB_PATH.parent.mkdir(exist_ok=True)

SPOTIFY_CLIENT_ID = "dde1977cd8244f2798a3992b4679826b"
SPOTIFY_CLIENT_SECRET = "b5ae42203c3e4b2c9bd66d5721352c74"
ENABLE_SPOTIFY_LOOKUP = True  # set False to skip Spotify enrichment

CACHE_PATH = Path("db/metadata_cache.json")
_CACHE: Dict[str, Any] = {}
_CACHE_LOCK = threading.Lock()

if CACHE_PATH.exists():
    try:
        _CACHE = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        _CACHE = {}

def _save_cache():
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(_CACHE, f)
    except Exception:
        pass

# ------------------------
# DB initialization
# ------------------------
def init_db(conn: Optional[sqlite3.Connection] = None):
    close_after = False
    if conn is None:
        conn = sqlite3.connect(DB_PATH)
        close_after = True
    cur = conn.cursor()
    cur.execute('''
    CREATE TABLE IF NOT EXISTS plays (
        id INTEGER PRIMARY KEY,
        video_id TEXT,
        title TEXT,
        artist TEXT,
        album TEXT,
        play_ts TEXT,
        duration_seconds INTEGER,
        source TEXT,
        year INTEGER
    );
    ''')
    cur.execute('CREATE INDEX IF NOT EXISTS idx_year_vid ON plays(year, video_id);')
    cur.execute('CREATE INDEX IF NOT EXISTS idx_year_artist ON plays(year, artist);')
    conn.commit()
    if close_after:
        conn.close()

# ------------------------
# Utilities
# ------------------------
def extract_video_id_from_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    url = str(url).replace("\\u003d", "=")
    patterns = [
        r'(?:v=|watch\?v=|youtu\.be/|/shorts/)([A-Za-z0-9_\-]{6,})',
        r'([A-Za-z0-9_\-]{11})'
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None

# ------------------------
# Spotify helpers (Client Credentials)
# ------------------------
_SPOTIFY_TOKEN_CACHE: Dict[str, Any] = {}

def get_spotify_token() -> Optional[str]:
    if (not SPOTIFY_CLIENT_ID) or (not SPOTIFY_CLIENT_SECRET) or (not ENABLE_SPOTIFY_LOOKUP):
        return None

    now = int(time.time())
    token_info = _SPOTIFY_TOKEN_CACHE.get("token_info")
    if token_info and token_info.get("expires_at", 0) > now + 10:
        return token_info.get("access_token")

    auth = f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}"
    b64 = base64.b64encode(auth.encode()).decode()
    headers = {"Authorization": f"Basic {b64}", "Content-Type": "application/x-www-form-urlencoded"}
    data = {"grant_type": "client_credentials"}

    try:
        r = requests.post("https://accounts.spotify.com/api/token", headers=headers, data=data, timeout=10)
        r.raise_for_status()
        payload = r.json()
        token = payload.get("access_token")
        expires_in = payload.get("expires_in", 3600)
        if token:
            _SPOTIFY_TOKEN_CACHE["token_info"] = {"access_token": token, "expires_at": now + int(expires_in)}
            return token
    except Exception:
        return None
    return None

def spotify_search_loose(title: str, artist: Optional[str]) -> Optional[dict]:
    """
    Loose Spotify search: 'TITLE ARTIST' — returns first track match or None.
    """
    token = get_spotify_token()
    if not token:
        return None

    q = title or ""
    if artist:
        q = f"{q} {artist}"

    # sanitize and quote
    query = requests.utils.quote(q)
    url = f"https://api.spotify.com/v1/search?q={query}&type=track&limit=3"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        r = requests.get(url, headers=headers, timeout=10)
        r.raise_for_status()
        data = r.json()
        items = data.get("tracks", {}).get("items", [])
        if not items:
            return None
        # pick best candidate heuristically: prefer exact title contains, else first
        title_norm = (title or "").lower().strip()
        for it in items:
            it_title = (it.get("name") or "").lower()
            if title_norm and title_norm in it_title:
                return it
        return items[0]
    except Exception:
        return None

def spotify_track_to_meta(item: dict) -> Dict[str, Any]:
    """
    Converts Spotify track item to the meta dict we use:
    {'duration': seconds, 'album': str, 'artist': str, 'title': str}
    """
    duration_ms = item.get("duration_ms")
    duration = int(duration_ms / 1000) if duration_ms else None
    album = (item.get("album") or {}).get("name")
    artists = item.get("artists", [])
    artist_name = ", ".join(a.get("name") for a in artists if a.get("name"))
    title = item.get("name")
    return {"duration": duration, "album": album, "artist": artist_name, "title": title}

def fetch_spotify_meta(title: str, artist: Optional[str]) -> Optional[dict]:
    if not ENABLE_SPOTIFY_LOOKUP:
        return None
    if not title:
        return None
    key = f"spotify::{title}::{artist or ''}"
    with _CACHE_LOCK:
        if _CACHE.get("spotify", {}).get(key):
            return _CACHE["spotify"][key]
    item = spotify_search_loose(title, artist)
    if not item:
        return None
    meta = spotify_track_to_meta(item)
    with _CACHE_LOCK:
        _CACHE.setdefault("spotify", {})[key] = meta
        _save_cache()
    return meta

# ------------------------
# Fast streaming Takeout parser + helper
# ------------------------
def process_takeout_object(o: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    try:
        s = json.dumps(o).lower()
    except Exception:
        s = str(o)

    valid = False
    if isinstance(o.get("header"), str) and "youtube music" in o.get("header", "").lower():
        valid = True
    for k in ("titleUrl", "url", "originUrl"):
        if k in o and isinstance(o[k], str) and "music.youtube.com" in o[k].lower():
            valid = True
    if "products" in o:
        if "music" in json.dumps(o["products"]).lower():
            valid = True
    if "subtitles" in o and "topic" in json.dumps(o["subtitles"]).lower():
        valid = True
    if "details" in o and "youtube music" in json.dumps(o["details"]).lower():
        valid = True
    if not valid:
        return None

    url = None
    for key in ("titleUrl", "url", "originUrl"):
        if key in o and isinstance(o[key], str):
            url = o[key]
            break
    if not url:
        m = re.search(r'https?://[\w\-/\.\?=_%&]+', json.dumps(o))
        url = m.group(0) if m else None

    video_id = extract_video_id_from_url(url)

    play_ts = None
    for key in ("time", "timestamp", "ts", "date", "titleTime"):
        if key in o:
            raw = o[key]
            try:
                if isinstance(raw, (int, float)):
                    ts = int(raw)
                    if ts > 1e12:
                        dt = datetime.datetime.fromtimestamp(ts / 1_000_000)
                    elif ts > 1e10:
                        dt = datetime.datetime.fromtimestamp(ts / 1000)
                    else:
                        dt = datetime.datetime.fromtimestamp(ts)
                else:
                    dt = dateparser.parse(str(raw))
                play_ts = dt.isoformat()
            except Exception:
                play_ts = None
            break
    if not play_ts:
        m = re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", json.dumps(o))
        if m:
            try:
                play_ts = dateparser.parse(m.group(0)).isoformat()
            except:
                play_ts = None

    title = None
    artist = None
    album = None

    if "subtitles" in o and isinstance(o["subtitles"], list) and len(o["subtitles"]) > 0:
        try:
            sub_name = o["subtitles"][0].get("name", "").strip()
            if " - " in sub_name:
                artist = sub_name.split(" - ")[0].strip()
            else:
                artist = sub_name.strip()
        except Exception:
            artist = None

    for key in ("title", "header", "activityTitle", "entry"):
        if key in o and isinstance(o[key], str) and o[key].strip():
            raw = o[key].strip()
            raw = re.sub(r"^Watched\s+", "", raw, flags=re.IGNORECASE)
            title = raw
            break

    if title and not artist and (" - " in title or "–" in title or "—" in title):
        parts = re.split(r"\s[-—–]\s", title)
        if len(parts) >= 2:
            if len(parts[0]) <= len(parts[-1]):
                artist = parts[0].strip()
                title = " - ".join(parts[1:]).strip()
            else:
                artist = parts[-1].strip()
                title = " - ".join(parts[:-1]).strip()

    if not artist and "details" in o:
        try:
            details_text = json.dumps(o["details"])
            m = re.search(r'by\s+([^,"]+)', details_text, re.IGNORECASE)
            if m:
                artist = m.group(1).strip()
        except Exception:
            pass

    return {
        "video_id": video_id,
        "title": title,
        "artist": artist,
        "album": album,
        "play_ts": play_ts,
        "duration_seconds": None,
        "source": "takeout"
    }

def parse_takeout_file(filepath: str) -> List[Dict[str, Any]]:
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Takeout file not found: {filepath}")

    plays: List[Dict[str, Any]] = []
    print("Streaming and parsing Takeout file:", filepath)

    # Small-file fast path
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:2000]
        if head.strip().startswith("[") and len(head) < 100000:
            data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(data, list):
                objs = data
            elif isinstance(data, dict) and "events" in data:
                objs = data["events"]
            else:
                objs = [data]
            for o in objs:
                p = process_takeout_object(o)
                if p:
                    plays.append(p)
            print(f"Finished parsing (loaded whole JSON). Extracted {len(plays)} plays.")
            return plays
    except Exception:
        pass

    # streaming mode
    with path.open("r", encoding="utf-8", errors="ignore") as f:
        buffer = ""
        depth = 0
        in_string = False
        escape = False
        for chunk in f:
            for ch in chunk:
                buffer += ch
                if ch == '"' and not escape:
                    in_string = not in_string
                if ch == "\\" and not escape:
                    escape = True
                    continue
                escape = False
                if not in_string:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                    if depth == 0 and buffer.strip():
                        try:
                            obj_text = buffer.strip().lstrip(",[] \n\r\t")
                            if not obj_text:
                                buffer = ""
                                continue
                            if obj_text.startswith("{"):
                                # find matching brace
                                open_count = 0
                                idx = 0
                                for i, c in enumerate(obj_text):
                                    if c == "{":
                                        open_count += 1
                                    elif c == "}":
                                        open_count -= 1
                                    if open_count == 0:
                                        idx = i
                                        break
                                candidate = obj_text[:idx+1]
                                parsed_obj = json.loads(candidate)
                                buffer = obj_text[idx+1:]
                            else:
                                buffer = ""
                                continue
                            p = process_takeout_object(parsed_obj)
                            if p:
                                plays.append(p)
                        except Exception:
                            buffer = ""
                            depth = 0
                            in_string = False
                            escape = False
                            continue
    print(f"Finished streaming. Extracted {len(plays)} plays.")
    return plays

# ------------------------
# Insert plays
# ------------------------
def insert_plays(conn: sqlite3.Connection, plays: List[Dict[str, Any]]) -> int:
    cur = conn.cursor()
    added = 0
    for p in plays:
        if not p.get("play_ts"):
            continue
        year = None
        try:
            year = int(p["play_ts"][:4])
        except Exception:
            year = None
        if p.get("video_id"):
            cur.execute("SELECT 1 FROM plays WHERE video_id=? AND play_ts=?", (p["video_id"], p["play_ts"]))
        else:
            cur.execute("SELECT 1 FROM plays WHERE title=? AND play_ts=?", (p["title"], p["play_ts"]))
        if cur.fetchone():
            continue
        cur.execute(
            '''INSERT INTO plays
            (video_id, title, artist, album, play_ts, duration_seconds, source, year)
            VALUES (?,?,?,?,?,?,?,?)''',
            (
                p.get("video_id"),
                p.get("title"),
                p.get("artist"),
                p.get("album"),
                p.get("play_ts"),
                p.get("duration_seconds"),
                p.get("source"),
                year
            )
        )
        added += 1
    conn.commit()
    return added

# ------------------------
# Enrich using Spotify only
# ------------------------
def enrich_missing_durations(conn: sqlite3.Connection, limit: Optional[int] = None, sleep_between: float = 0.08) -> int:
    """
    Enrich missing metadata using Spotify. Duration comes from Spotify (duration_ms).
    Works on unique keys only and caches results.
    """
    if not ENABLE_SPOTIFY_LOOKUP:
        return 0

    cur = conn.cursor()
    cur.execute("SELECT id, video_id, title, artist, album FROM plays WHERE duration_seconds IS NULL")
    rows = cur.fetchall()
    if not rows:
        return 0

    # Map unique keys to rows
    enrich_map: Dict[str, List[int]] = {}
    for row_id, video_id, title, artist, album in rows:
        # Prefer title+artist as key (since we don't use yt-dlp)
        key = None
        if title:
            # normalize key to reduce duplicates
            title_norm = re.sub(r'\s+', ' ', (title or "").strip().lower())
            artist_norm = re.sub(r'\s+', ' ', (artist or "").strip().lower()) if artist else ""
            key = f"search::{title_norm}::{artist_norm}"
        else:
            # fallback to video id
            key = f"video::{video_id}" if video_id else None
        if not key:
            continue
        enrich_map.setdefault(key, []).append(row_id)

    updated = 0
    keys = list(enrich_map.keys())

    for idx, key in enumerate(keys):
        # skip limit if present
        if limit and idx >= limit:
            break

        # check cache
        with _CACHE_LOCK:
            cached = _CACHE.get("spotify_meta", {}).get(key)
        meta = cached
        if not meta:
            # parse key into title & artist if possible
            if key.startswith("search::"):
                parts = key.split("::", 2)
                _, tnorm, anorm = parts
                t = tnorm
                a = anorm if anorm else None
                meta = fetch_spotify_meta(t, a)
            else:
                # video id fallback: no title info — nothing to search
                meta = None

            if meta:
                with _CACHE_LOCK:
                    _CACHE.setdefault("spotify_meta", {})[key] = meta
                    _save_cache()

        # update DB rows for this key
        for row_id in enrich_map[key]:
            cur.execute("SELECT title, artist, album FROM plays WHERE id = ?", (row_id,))
            cur_title, cur_artist, cur_album = cur.fetchone()
            # If Spotify returned canonical title/artist/album/duration — update DB
            if meta:
                # meta fields: duration (secs), album, artist, title
                duration = meta.get("duration")
                album = meta.get("album")
                artist_name = meta.get("artist")
                canonical_title = meta.get("title")
                if canonical_title:
                    cur.execute("UPDATE plays SET title = COALESCE(title, ?) WHERE id = ?", (canonical_title, row_id))
                if artist_name:
                    cur.execute("UPDATE plays SET artist = COALESCE(artist, ?) WHERE id = ?", (artist_name, row_id))
                if duration is not None:
                    cur.execute("UPDATE plays SET duration_seconds = ? WHERE id = ?", (duration, row_id))
                if album:
                    cur.execute("UPDATE plays SET album = COALESCE(album, ?) WHERE id = ?", (album, row_id))

            conn.commit()
            updated += 1

        # polite sleep to avoid Spotify rate issues
        if sleep_between:
            time.sleep(sleep_between)

    return updated

# ------------------------
# Stats queries (same as before)
# ------------------------
def total_minutes_listened(conn: sqlite3.Connection, year: Optional[int] = None) -> float:
    cur = conn.cursor()
    if year:
        cur.execute("SELECT SUM(COALESCE(duration_seconds,0)) FROM plays WHERE year=?", (year,))
    else:
        cur.execute("SELECT SUM(COALESCE(duration_seconds,0)) FROM plays")
    sec = cur.fetchone()[0] or 0
    return sec / 60.0

def top_songs(conn, limit=20, year=None):
    cur = conn.cursor()
    if year:
        cur.execute("SELECT title, COUNT(*) FROM plays WHERE year=? GROUP BY title ORDER BY COUNT(*) DESC LIMIT ?", (year, limit))
    else:
        cur.execute("SELECT title, COUNT(*) FROM plays GROUP BY title ORDER BY COUNT(*) DESC LIMIT ?", (limit,))
    return cur.fetchall()

def top_artists(conn, limit=20, year=None):
    cur = conn.cursor()
    if year:
        cur.execute("SELECT artist, COUNT(*) FROM plays WHERE year=? GROUP BY artist ORDER BY COUNT(*) DESC LIMIT ?", (year, limit))
    else:
        cur.execute("SELECT artist, COUNT(*) FROM plays GROUP BY artist ORDER BY COUNT(*) DESC LIMIT ?", (limit,))
    return cur.fetchall()

def top_albums(conn, limit=20, year=None):
    cur = conn.cursor()
    if year:
        cur.execute("SELECT album, COUNT(*) FROM plays WHERE year=? GROUP BY album ORDER BY COUNT(*) DESC LIMIT ?", (year, limit))
    else:
        cur.execute("SELECT album, COUNT(*) FROM plays GROUP BY album ORDER BY COUNT(*) DESC LIMIT ?", (limit,))
    return cur.fetchall()

# ------------------------
# Monthly & Yearly reports
# ------------------------
def monthly_wrapped(conn, year, month):
    start = datetime.datetime(year, month, 1)
    end = datetime.datetime(year + (month == 12), (month % 12) + 1, 1)
    cur = conn.cursor()
    cur.execute("SELECT SUM(COALESCE(duration_seconds,0)) FROM plays WHERE play_ts>=? AND play_ts<?", (start.isoformat(), end.isoformat()))
    total = (cur.fetchone()[0] or 0) / 60.0
    cur.execute("SELECT title, COUNT(*) FROM plays WHERE play_ts>=? AND play_ts<? GROUP BY title ORDER BY COUNT(*) DESC LIMIT 20", (start.isoformat(), end.isoformat()))
    songs = cur.fetchall()
    cur.execute("SELECT artist, COUNT(*) FROM plays WHERE play_ts>=? AND play_ts<? GROUP BY artist ORDER BY COUNT(*) DESC LIMIT 20", (start.isoformat(), end.isoformat()))
    artists = cur.fetchall()
    cur.execute("SELECT album, COUNT(*) FROM plays WHERE play_ts>=? AND play_ts<? GROUP BY album ORDER BY COUNT(*) DESC LIMIT 20", (start.isoformat(), end.isoformat()))
    albums = cur.fetchall()
    return {"year": year, "month": month, "total_minutes": total, "top_songs": songs, "top_artists": artists, "top_albums": albums}

def yearly_wrapped(conn, year):
    start = datetime.datetime(year, 1, 1)
    end = datetime.datetime(year + 1, 1, 1)
    cur = conn.cursor()
    cur.execute("SELECT SUM(COALESCE(duration_seconds,0)) FROM plays WHERE play_ts>=? AND play_ts<?", (start.isoformat(), end.isoformat()))
    total = (cur.fetchone()[0] or 0) / 60.0
    cur.execute("SELECT title, COUNT(*) FROM plays WHERE play_ts>=? AND play_ts<? GROUP BY title ORDER BY COUNT(*) DESC LIMIT 50", (start.isoformat(), end.isoformat()))
    songs = cur.fetchall()
    cur.execute("SELECT artist, COUNT(*) FROM plays WHERE play_ts>=? AND play_ts<? GROUP BY artist ORDER BY COUNT(*) DESC LIMIT 50", (start.isoformat(), end.isoformat()))
    artists = cur.fetchall()
    cur.execute("SELECT album, COUNT(*) FROM plays WHERE play_ts>=? AND play_ts<? GROUP BY album ORDER BY COUNT(*) DESC LIMIT 50", (start.isoformat(), end.isoformat()))
    albums = cur.fetchall()
    return {"year": year, "total_minutes": total, "top_songs": songs, "top_artists": artists, "top_albums": albums}

# ------------------------
# Export helper
# ------------------------
def export_json_report(data, outpath: Path):
    outpath.parent.mkdir(parents=True, exist_ok=True)
    outpath.write_text(json.dumps(data, indent=2), encoding="utf-8")
