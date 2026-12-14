SET search_path = public, pg_catalog;
BEGIN;
SET LOCAL search_path = public, pg_catalog;
CREATE TABLE IF NOT EXISTS genre (
 genre_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 genre_name text UNIQUE NOT NULL CHECK (btrim(genre_name) <> '')
);
CREATE TABLE IF NOT EXISTS subgenre (
 subgenre_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 genre_id integer NOT NULL REFERENCES genre,
 subgenre_name text NOT NULL CHECK (btrim(subgenre_name) <> ''),
 UNIQUE (genre_id, subgenre_name)
);
CREATE TABLE IF NOT EXISTS playlist (
 playlist_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 spotify_playlist_id varchar(22) UNIQUE NOT NULL CHECK(length(spotify_playlist_id)=22),
 playlist_name text NOT NULL CHECK (btrim(playlist_name) <> ''),
 subgenre_id integer NOT NULL REFERENCES subgenre
);
CREATE TABLE IF NOT EXISTS album (
 album_id varchar(22) PRIMARY KEY CHECK(length(album_id)=22),
 album_name text NOT NULL CHECK(btrim(album_name)<>''),
 release_date date NOT NULL CHECK(release_date BETWEEN DATE '1800-01-01' AND DATE '9999-12-31'),
 date_precision text NOT NULL DEFAULT 'day' CHECK(date_precision IN ('year','month','day'))
);
CREATE TABLE IF NOT EXISTS artist (
 artist_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 artist_name text UNIQUE NOT NULL CHECK(btrim(artist_name)<>'')
);
CREATE TABLE IF NOT EXISTS musical_key (
 key_id smallint PRIMARY KEY CHECK(key_id BETWEEN 0 AND 11),
 key_name text UNIQUE NOT NULL
);
INSERT INTO musical_key VALUES (0,'C'),(1,'C#'),(2,'D'),(3,'D#'),(4,'E'),(5,'F'),
 (6,'F#'),(7,'G'),(8,'G#'),(9,'A'),(10,'A#'),(11,'B') ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS track (
 track_id varchar(22) PRIMARY KEY CHECK(length(track_id)=22),
 album_id varchar(22) NOT NULL REFERENCES album,
 key_id smallint REFERENCES musical_key,
 track_name text NOT NULL CHECK(btrim(track_name)<>''),
 track_popularity smallint NOT NULL CHECK(track_popularity BETWEEN 0 AND 100),
 duration_ms integer CHECK(duration_ms>0),
 danceability numeric CHECK(danceability BETWEEN 0 AND 1),
 energy numeric CHECK(energy BETWEEN 0 AND 1),
 loudness numeric CHECK(loudness BETWEEN -200 AND 100),
 speechiness numeric CHECK(speechiness BETWEEN 0 AND 1),
 acousticness numeric CHECK(acousticness BETWEEN 0 AND 1),
 instrumentalness numeric CHECK(instrumentalness BETWEEN 0 AND 1),
 liveness numeric CHECK(liveness BETWEEN 0 AND 1),
 valence numeric CHECK(valence BETWEEN 0 AND 1),
 tempo numeric CHECK(tempo BETWEEN 0 AND 500),
 mode smallint CHECK(mode IN (0,1)),
 time_signature smallint CHECK(time_signature BETWEEN 0 AND 7),
 audio_features jsonb NOT NULL CHECK(jsonb_typeof(audio_features)='object')
);
CREATE TABLE IF NOT EXISTS playlist_track (
 playlist_id integer REFERENCES playlist ON DELETE CASCADE,
 track_id varchar(22) REFERENCES track ON DELETE CASCADE,
 PRIMARY KEY(playlist_id,track_id)
);
CREATE TABLE IF NOT EXISTS track_artist (
 track_id varchar(22) REFERENCES track ON DELETE CASCADE,
 artist_id integer REFERENCES artist,
 artist_position integer NOT NULL CHECK(artist_position>0),
 PRIMARY KEY(track_id,artist_id), UNIQUE(track_id,artist_position)
);

CREATE OR REPLACE FUNCTION public.sync_features() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 NEW.audio_features := jsonb_strip_nulls(jsonb_build_object(
  'danceability',NEW.danceability,'energy',NEW.energy,'valence',NEW.valence,
  'acousticness',NEW.acousticness,'instrumentalness',NEW.instrumentalness));
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER sync_track_audio BEFORE INSERT OR UPDATE ON track
 FOR EACH ROW EXECUTE FUNCTION public.sync_features();
COMMIT;

BEGIN;
CREATE TABLE IF NOT EXISTS public.track_audit (
 audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 track_id varchar(22) NOT NULL,
 operation text NOT NULL CHECK(operation IN ('INSERT','UPDATE','DELETE')),
 changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 changed_by text NOT NULL DEFAULT current_user,
 old_row jsonb, new_row jsonb,
 CHECK ((old_row IS NULL) = (operation='INSERT') AND
        (new_row IS NULL) = (operation='DELETE'))
);
CREATE OR REPLACE FUNCTION public.log_track() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO public.track_audit(track_id,operation,old_row,new_row)
 VALUES (COALESCE(NEW.track_id,OLD.track_id), TG_OP,to_jsonb(OLD),to_jsonb(NEW));
 RETURN NULL;
END $$;
CREATE OR REPLACE TRIGGER track_history AFTER INSERT OR UPDATE OR DELETE ON public.track
 FOR EACH ROW EXECUTE FUNCTION public.log_track();
CREATE INDEX IF NOT EXISTS idx_track_album ON album(release_date,album_id);
CREATE INDEX IF NOT EXISTS idx_tracks_by_album ON track(album_id);
CREATE INDEX IF NOT EXISTS idx_artist_tracks ON track_artist(artist_id,track_id);
CREATE INDEX IF NOT EXISTS idx_playlist_subgenre ON playlist(subgenre_id);
CREATE INDEX IF NOT EXISTS idx_track_playlists ON playlist_track(track_id,playlist_id);
CREATE INDEX IF NOT EXISTS idx_track_history ON track_audit(track_id,audit_id);
COMMIT;
CREATE INDEX IF NOT EXISTS idx_pop_tracks ON track(track_popularity,track_id);



WITH membership AS (
    SELECT DISTINCT pt.track_id, g.genre_name
    FROM playlist_track pt
    JOIN playlist p USING (playlist_id)
    JOIN subgenre s USING (subgenre_id)
    JOIN genre g USING (genre_id)
), artist_genre AS (
    SELECT g.genre_name, ar.artist_name,
           AVG(t.track_popularity) AS avg_pop,
           COUNT(*) AS n_tracks
    FROM artist ar
    JOIN track_artist ta ON ta.artist_id = ar.artist_id
    JOIN track t ON t.track_id = ta.track_id
    JOIN membership g ON g.track_id = t.track_id
    GROUP BY g.genre_name, ar.artist_name
    HAVING COUNT(*) >= 3
)
SELECT genre_name, artist_name, n_tracks,
       ROUND(avg_pop, 1) AS avg_popularity
FROM (
    SELECT *, RANK() OVER (PARTITION BY genre_name ORDER BY avg_pop DESC) AS genre_rank
    FROM artist_genre
) ranked
WHERE genre_rank = 1
ORDER BY avg_popularity DESC, genre_name, artist_name;


WITH playlist_counts AS (
    SELECT pt.track_id, COUNT(*) AS playlist_count
    FROM playlist_track pt JOIN track t USING (track_id)
    WHERE t.track_popularity >= 0
    GROUP BY pt.track_id
)
SELECT track_name, track_popularity, playlist_count
FROM playlist_counts pc JOIN track t USING (track_id)
WHERE playlist_count = (SELECT MAX(playlist_count) FROM playlist_counts)
ORDER BY track_popularity DESC, track_name;

-- Extra Credit: Semi-Structured Data Mastery (JSONB)

WITH labeled AS (
    SELECT CASE WHEN track_popularity >= 68 THEN 'high' ELSE 'low' END AS pop_group,
           audio_features
    FROM track
    WHERE audio_features ?& ARRAY['danceability','energy','valence','acousticness','instrumentalness']::text[]
), group_avgs AS (
    SELECT f.feature,
           AVG(f.value::numeric) FILTER (WHERE l.pop_group='high') AS avg_high,
           AVG(f.value::numeric) FILTER (WHERE l.pop_group='low') AS avg_low
    FROM labeled l
    CROSS JOIN LATERAL jsonb_each_text(l.audio_features) AS f(feature,value)
    WHERE f.feature = ANY(ARRAY['danceability','energy','valence','acousticness','instrumentalness']::text[])
    GROUP BY f.feature
)
SELECT feature,
       ROUND(avg_high::numeric, 3) AS avg_high_popularity,
       ROUND(avg_low::numeric, 3) AS avg_low_popularity,
       ROUND((avg_high - avg_low)::numeric, 3) AS difference,
       RANK() OVER (ORDER BY ABS(avg_high - avg_low) DESC) AS difference_rank
FROM group_avgs
ORDER BY difference_rank, feature;


WITH RECURSIVE years AS (
    SELECT 2015::int AS yr
    UNION ALL
    SELECT yr + 1 FROM years
    WHERE yr < 2024::int
),
membership AS (
    SELECT DISTINCT g.genre_name, pt.track_id
    FROM playlist_track pt
    JOIN playlist p USING (playlist_id)
    JOIN subgenre s USING (subgenre_id)
    JOIN genre g USING (genre_id)
    WHERE g.genre_name = ANY(ARRAY['pop','hip-hop','rock','latin','electronic'])
),
genre_year AS (
    SELECT m.genre_name, EXTRACT(YEAR FROM al.release_date)::int AS yr,
           COUNT(*) AS n_tracks, AVG(t.track_popularity) AS avg_pop
    FROM membership m
    JOIN track t USING (track_id)
    JOIN album al USING (album_id)
    WHERE al.release_date >= make_date(2015,1,1)
      AND al.release_date < make_date(2024+1,1,1)
    GROUP BY m.genre_name, yr
),
grid AS (
    SELECT gn.genre_name, y.yr,
           COALESCE(gy.n_tracks, 0) AS n_tracks,
           gy.avg_pop
    FROM (SELECT genre_name FROM genre WHERE genre_name = ANY(ARRAY['pop','hip-hop','rock','latin','electronic'])) gn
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

BEGIN;
INSERT INTO album(album_id,album_name,release_date)
VALUES ('TEST000000000000000001','Audit test',DATE '2024-01-01');
INSERT INTO track(track_id,album_id,track_name,track_popularity,energy)
VALUES ('TEST000000000000000002','TEST000000000000000001','Audit test',45,0.3);
UPDATE track SET track_popularity=80,energy=0.9 WHERE track_id='TEST000000000000000002';
DELETE FROM track WHERE track_id='TEST000000000000000002';
SELECT operation,old_row->>'track_popularity' AS before_score,
 new_row->>'track_popularity' AS after_score,changed_at,changed_by
FROM track_audit WHERE track_id='TEST000000000000000002' ORDER BY audit_id;
DO $$
BEGIN
 IF (SELECT array_agg(operation ORDER BY audit_id) FROM track_audit
     WHERE track_id='TEST000000000000000002') IS DISTINCT FROM ARRAY['INSERT','UPDATE','DELETE']
 OR NOT EXISTS (SELECT FROM track_audit WHERE track_id='TEST000000000000000002'
   AND operation='UPDATE' AND old_row->>'track_popularity'='45'
   AND new_row->>'track_popularity'='80' AND new_row @> '{"audio_features":{"energy":0.9}}')
 THEN RAISE EXCEPTION 'Audit verification failed'; END IF;
END $$;
ROLLBACK;

BEGIN;
DROP INDEX IF EXISTS public.idx_track_playlists, public.idx_pop_tracks;
EXPLAIN (ANALYZE, BUFFERS)
WITH playlist_counts AS (
    SELECT t.track_id, t.track_name, t.track_popularity,
           COUNT(DISTINCT pt.playlist_id) AS playlist_count
    FROM track AS t
    JOIN playlist_track AS pt ON t.track_id = pt.track_id
    WHERE t.track_popularity >= 0
    GROUP BY t.track_id, t.track_name, t.track_popularity
)
SELECT track_name, track_popularity, playlist_count
FROM playlist_counts
WHERE playlist_count = (SELECT MAX(playlist_count) FROM playlist_counts)
ORDER BY track_popularity DESC, track_name;
ROLLBACK;
EXPLAIN (ANALYZE, BUFFERS)
WITH playlist_counts AS (
    SELECT pt.track_id, COUNT(*) AS playlist_count
    FROM playlist_track pt JOIN track t USING (track_id)
    WHERE t.track_popularity >= 0
    GROUP BY pt.track_id
)
SELECT track_name, track_popularity, playlist_count
FROM playlist_counts pc JOIN track t USING (track_id)
WHERE playlist_count = (SELECT MAX(playlist_count) FROM playlist_counts)
ORDER BY track_popularity DESC, track_name;
