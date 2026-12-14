import os
from contextlib import closing

import pandas as pd
import psycopg2

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "spotify"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", ""),
}


class DatabaseError(Exception):
    pass


def run_query(sql, params=None):
    # params are passed separately so user input never goes into the SQL string
    try:
        with closing(psycopg2.connect(connect_timeout=5, **DB_CONFIG)) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params or {})
                columns = [col.name for col in cur.description]
                rows = cur.fetchall()
        return pd.DataFrame(rows, columns=columns)
    except psycopg2.OperationalError as exc:
        raise DatabaseError("Could not connect to the database. Check the DB settings in the README.") from exc
    except psycopg2.Error as exc:
        raise DatabaseError("The query could not be completed.") from exc


def get_genres():
    df = run_query("SELECT genre_name FROM genre ORDER BY genre_name;")
    return df["genre_name"].tolist()


def get_year_range():
    df = run_query("""
        SELECT MIN(EXTRACT(YEAR FROM release_date))::int AS min_year,
               MAX(EXTRACT(YEAR FROM release_date))::int AS max_year
        FROM album;
    """)
    return int(df.at[0, "min_year"]), int(df.at[0, "max_year"])


TOP_ARTIST_BY_GENRE_SQL = """
WITH artist_genre AS (
    SELECT g.genre_name, ar.artist_name,
           AVG(t.track_popularity) AS avg_pop,
           COUNT(DISTINCT t.track_id) AS n_tracks
    FROM artist ar
    JOIN track_artist ta ON ta.artist_id = ar.artist_id
    JOIN track t ON t.track_id = ta.track_id
    JOIN playlist_track pt ON pt.track_id = t.track_id
    JOIN playlist p ON p.playlist_id = pt.playlist_id
    JOIN subgenre s ON s.subgenre_id = p.subgenre_id
    JOIN genre g ON g.genre_id = s.genre_id
    GROUP BY g.genre_name, ar.artist_name
    HAVING COUNT(DISTINCT t.track_id) >= %(min_tracks)s
)
SELECT genre_name, artist_name, n_tracks,
       ROUND(avg_pop, 1) AS avg_popularity
FROM (
    SELECT *, RANK() OVER (PARTITION BY genre_name ORDER BY avg_pop DESC) AS genre_rank
    FROM artist_genre
) ranked
WHERE genre_rank = 1
ORDER BY avg_popularity DESC;
"""

MOST_PLAYLISTED_SQL = """
WITH playlist_counts AS (
    SELECT t.track_id, t.track_name, t.track_popularity,
           COUNT(DISTINCT pt.playlist_id) AS playlist_count
    FROM track AS t
    JOIN playlist_track AS pt ON t.track_id = pt.track_id
    WHERE t.track_popularity >= %(min_popularity)s
    GROUP BY t.track_id, t.track_name, t.track_popularity
)
SELECT track_name, track_popularity, playlist_count
FROM playlist_counts
WHERE playlist_count = (SELECT MAX(playlist_count) FROM playlist_counts)
ORDER BY track_popularity DESC, track_name;
"""

FEATURE_GAP_SQL = """
WITH labeled AS (
    SELECT CASE WHEN track_popularity >= %(threshold)s THEN 'high' ELSE 'low' END AS pop_group,
           danceability, energy, valence, acousticness, instrumentalness
    FROM track
    WHERE energy IS NOT NULL
),
group_avgs AS (
    SELECT f.feature,
           AVG(f.value) FILTER (WHERE l.pop_group = 'high') AS avg_high,
           AVG(f.value) FILTER (WHERE l.pop_group = 'low') AS avg_low
    FROM labeled l
    CROSS JOIN LATERAL (VALUES
        ('danceability', l.danceability),
        ('energy', l.energy),
        ('valence', l.valence),
        ('acousticness', l.acousticness),
        ('instrumentalness', l.instrumentalness)
    ) AS f(feature, value)
    GROUP BY f.feature
)
SELECT feature,
       ROUND(avg_high::numeric, 3) AS avg_high_popularity,
       ROUND(avg_low::numeric, 3) AS avg_low_popularity,
       ROUND((avg_high - avg_low)::numeric, 3) AS difference,
       RANK() OVER (ORDER BY ABS(avg_high - avg_low) DESC) AS difference_rank
FROM group_avgs
ORDER BY difference_rank;
"""

GENRE_TRENDS_SQL = """
WITH RECURSIVE years AS (
    SELECT %(start_year)s::int AS yr
    UNION ALL
    SELECT yr + 1 FROM years
    WHERE yr < %(end_year)s::int
),
genre_year AS (
    SELECT g.genre_name,
           EXTRACT(YEAR FROM al.release_date)::int AS yr,
           COUNT(DISTINCT t.track_id) AS n_tracks,
           AVG(t.track_popularity) AS avg_pop
    FROM track t
    JOIN album al ON al.album_id = t.album_id
    JOIN playlist_track pt ON pt.track_id = t.track_id
    JOIN playlist p ON p.playlist_id = pt.playlist_id
    JOIN subgenre s ON s.subgenre_id = p.subgenre_id
    JOIN genre g ON g.genre_id = s.genre_id
    WHERE g.genre_name = ANY(%(genres)s)
    GROUP BY g.genre_name, yr
),
grid AS (
    SELECT gn.genre_name, y.yr,
           COALESCE(gy.n_tracks, 0) AS n_tracks,
           gy.avg_pop
    FROM (SELECT DISTINCT genre_name FROM genre_year) gn
    CROSS JOIN years y
    LEFT JOIN genre_year gy ON gy.genre_name = gn.genre_name AND gy.yr = y.yr
)
SELECT genre_name,
       yr AS release_year,
       n_tracks,
       ROUND(avg_pop, 1) AS avg_popularity,
       ROUND(avg_pop - LAG(avg_pop) OVER w, 1) AS change_vs_prev_year,
       ROUND(AVG(avg_pop) OVER (w ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 1) AS moving_avg_3yr,
       SUM(n_tracks) OVER (w ROWS UNBOUNDED PRECEDING) AS running_track_total
FROM grid
WINDOW w AS (PARTITION BY genre_name ORDER BY yr)
ORDER BY genre_name, release_year;
"""


SONG_EXPLORER_SQL = """
SELECT t.track_name,
       STRING_AGG(DISTINCT ar.artist_name, ', ') AS artists,
       STRING_AGG(DISTINCT g.genre_name, ', ') AS genres,
       EXTRACT(YEAR FROM al.release_date)::int AS release_year,
       t.track_popularity,
       ROUND(t.energy::numeric, 2) AS energy,
       ROUND(t.valence::numeric, 2) AS valence,
       ROUND(t.danceability::numeric, 2) AS danceability
FROM track t
JOIN album al ON al.album_id = t.album_id
JOIN track_artist ta ON ta.track_id = t.track_id
JOIN artist ar ON ar.artist_id = ta.artist_id
JOIN playlist_track pt ON pt.track_id = t.track_id
JOIN playlist p ON p.playlist_id = pt.playlist_id
JOIN subgenre s ON s.subgenre_id = p.subgenre_id
JOIN genre g ON g.genre_id = s.genre_id
WHERE g.genre_name = ANY(%(genres)s)
  AND EXTRACT(YEAR FROM al.release_date) BETWEEN %(start_year)s AND %(end_year)s
  AND t.track_popularity >= %(min_popularity)s
  AND t.energy BETWEEN %(energy_min)s AND %(energy_max)s
  AND t.valence BETWEEN %(valence_min)s AND %(valence_max)s
GROUP BY t.track_id, t.track_name, al.release_date, t.track_popularity,
         t.energy, t.valence, t.danceability
ORDER BY t.track_popularity DESC, t.track_name
LIMIT 200;
"""


def explore_songs(genres, start_year, end_year, min_popularity, energy, valence):
    if not genres:
        return pd.DataFrame()
    return run_query(SONG_EXPLORER_SQL, {
        "genres": list(genres),
        "start_year": int(start_year),
        "end_year": int(end_year),
        "min_popularity": int(min_popularity),
        "energy_min": float(energy[0]),
        "energy_max": float(energy[1]),
        "valence_min": float(valence[0]),
        "valence_max": float(valence[1]),
    })


def top_artist_by_genre(min_tracks):
    return run_query(TOP_ARTIST_BY_GENRE_SQL, {"min_tracks": int(min_tracks)})


def most_playlisted_songs(min_popularity):
    return run_query(MOST_PLAYLISTED_SQL, {"min_popularity": int(min_popularity)})


def audio_feature_gap(threshold):
    return run_query(FEATURE_GAP_SQL, {"threshold": int(threshold)})


def genre_trends(genres, start_year, end_year):
    if not genres:
        return pd.DataFrame()
    return run_query(GENRE_TRENDS_SQL, {
        "genres": list(genres),
        "start_year": int(start_year),
        "end_year": int(end_year),
    })
