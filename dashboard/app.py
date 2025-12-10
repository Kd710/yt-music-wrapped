from flask import Flask, render_template, request
import sqlite3
from pathlib import Path

DB = Path("../db/ytmusic.db")

app = Flask(__name__, template_folder="templates", static_folder="static")


# ------------------------------------------------------------
# Helper: run SQL query safely
# ------------------------------------------------------------
def query(sql, params=()):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute(sql, params)
    rows = c.fetchall()
    conn.close()
    return rows


# ------------------------------------------------------------
# Helper: fetch available years & months
# ------------------------------------------------------------
def get_available_years():
    years = query("SELECT DISTINCT strftime('%Y', play_ts) FROM plays ORDER BY 1")
    return [y[0] for y in years if y[0]]


def get_available_months(year):
    months = query("""
        SELECT DISTINCT strftime('%m', play_ts)
        FROM plays
        WHERE strftime('%Y', play_ts)=?
        ORDER BY 1
    """, (year,))
    return [m[0] for m in months if m[0]]


# ------------------------------------------------------------
# HOME DASHBOARD
# ------------------------------------------------------------
@app.route("/")
def home():

    years = get_available_years()

    total_minutes = query("SELECT SUM(duration_seconds)/60 FROM plays")[0][0] or 0
    total_plays = query("SELECT COUNT(*) FROM plays")[0][0]
    unique_songs = query("SELECT COUNT(DISTINCT title) FROM plays")[0][0]
    unique_artists = query("SELECT COUNT(DISTINCT artist) FROM plays")[0][0]
    unique_albums = query("SELECT COUNT(DISTINCT album) FROM plays")[0][0]

    top_songs = query("""
        SELECT title, COUNT(*)
        FROM plays
        GROUP BY title
        ORDER BY COUNT(*) DESC
        LIMIT 10
    """)

    top_artists = query("""
        SELECT artist, COUNT(*)
        FROM plays
        GROUP BY artist
        ORDER BY COUNT(*) DESC
        LIMIT 10
    """)

    top_albums = query("""
        SELECT album, COUNT(*)
        FROM plays
        GROUP BY album
        ORDER BY COUNT(*) DESC
        LIMIT 10
    """)

    monthly = query("""
        SELECT strftime('%Y-%m', play_ts),
               SUM(duration_seconds)/60
        FROM plays
        GROUP BY 1
        ORDER BY 1
    """)

    return render_template(
        "dashboard.html",
        total_minutes=round(total_minutes, 1),
        total_plays=total_plays,
        unique_songs=unique_songs,
        unique_artists=unique_artists,
        unique_albums=unique_albums,
        top_songs=top_songs,
        top_artists=top_artists,
        top_albums=top_albums,
        monthly=monthly,
        years=years
    )


# ------------------------------------------------------------
# YEARLY WRAPPED
# ------------------------------------------------------------
@app.route("/wrapped/year")
def wrapped_year():

    years = get_available_years()
    if not years:
        return "No data available."

    year = request.args.get("y", years[-1])  # default = latest year

    yearly_songs = query("""
        SELECT title, COUNT(*)
        FROM plays
        WHERE strftime('%Y', play_ts)=?
        GROUP BY title
        ORDER BY COUNT(*) DESC
        LIMIT 20
    """, (year,))

    yearly_artists = query("""
        SELECT artist, COUNT(*)
        FROM plays
        WHERE strftime('%Y', play_ts)=?
        GROUP BY artist
        ORDER BY COUNT(*) DESC
        LIMIT 20
    """, (year,))

    yearly_albums = query("""
        SELECT album, COUNT(*)
        FROM plays
        WHERE strftime('%Y', play_ts)=?
        GROUP BY album
        ORDER BY COUNT(*) DESC
        LIMIT 20
    """, (year,))

    minutes = query("""
        SELECT SUM(duration_seconds)/60
        FROM plays
        WHERE strftime('%Y', play_ts)=?
    """, (year,))[0][0] or 0

    return render_template(
        "yearly.html",
        year=year,
        minutes=round(minutes, 1),
        songs=yearly_songs,
        artists=yearly_artists,
        albums=yearly_albums,
        years=years
    )


# ------------------------------------------------------------
# MONTHLY WRAPPED
# ------------------------------------------------------------
@app.route("/wrapped/month")
def wrapped_month():

    years = get_available_years()
    if not years:
        return "No data available."

    y = request.args.get("y", years[-1])
    months = get_available_months(y)

    if not months:
        return f"No months found for year {y}"

    m = request.args.get("m", months[-1])
    ym = f"{y}-{m}"

    songs = query("""
        SELECT title, COUNT(*)
        FROM plays
        WHERE strftime('%Y-%m', play_ts)=?
        GROUP BY title
        ORDER BY COUNT(*) DESC
        LIMIT 20
    """, (ym,))

    artists = query("""
        SELECT artist, COUNT(*)
        FROM plays
        WHERE strftime('%Y-%m', play_ts)=?
        GROUP BY artist
        ORDER BY COUNT(*) DESC
        LIMIT 20
    """, (ym,))

    albums = query("""
        SELECT album, COUNT(*)
        FROM plays
        WHERE strftime('%Y-%m', play_ts)=?
        GROUP BY album
        ORDER BY COUNT(*) DESC
        LIMIT 20
    """, (ym,))

    minutes = query("""
        SELECT SUM(duration_seconds)/60
        FROM plays
        WHERE strftime('%Y-%m', play_ts)=?
    """, (ym,))[0][0] or 0

    return render_template(
        "monthly.html",
        year=y,
        month=m,
        months=months,
        years=years,
        minutes=round(minutes, 1),
        songs=songs,
        artists=artists,
        albums=albums
    )


# ------------------------------------------------------------
# RUN SERVER
# ------------------------------------------------------------
if __name__ == "__main__":
    print("Dashboard running at http://127.0.0.1:5000")
    app.run(debug=True)
