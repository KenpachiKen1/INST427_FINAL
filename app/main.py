import pandas as pd
import streamlit as st

import database as db

st.set_page_config(page_title="Spotify Popularity Explorer", layout="wide")


@st.cache_data(ttl=600)
def cached(func_name, *args):
    return getattr(db, func_name)(*args)


def load(func_name, *args):
    try:
        return cached(func_name, *args)
    except db.DatabaseError as exc:
        st.error(str(exc))
        st.stop()


def download(df, filename):
    st.download_button("Download CSV", df.to_csv(index=False), filename, "text/csv",
                       key=f"dl_{filename}")


st.title("Spotify Popularity Explorer")

all_genres = load("get_genres")
min_year, max_year = load("get_year_range")
default_genres = [g for g in ["pop", "hip-hop", "rock", "latin", "electronic"] if g in all_genres]

tab0, tab1, tab2, tab3, tab4 = st.tabs([
    "Song Explorer",
    "Top Artist by Genre",
    "Most-Playlisted Songs",
    "Audio Features",
    "Genre Trends",
])

with tab0:
    st.subheader("Find songs by genre, year, popularity and mood")
    c1, c2 = st.columns(2)
    genres = c1.multiselect("Genres", all_genres, default=all_genres, key="ex_genres")
    years = c2.slider("Release years", min_year, max_year, (min_year, max_year), key="ex_years")
    c3, c4, c5 = st.columns(3)
    min_pop = c3.slider("Minimum popularity", 0, 100, 0, step=5, key="ex_pop")
    energy = c4.slider("Energy", 0.0, 1.0, (0.0, 1.0), step=0.05, key="ex_energy")
    valence = c5.slider("Valence (happiness)", 0.0, 1.0, (0.0, 1.0), step=0.05, key="ex_valence")
    if not genres:
        st.info("Pick at least one genre.")
    else:
        df = load("explore_songs", tuple(genres), years[0], years[1], min_pop, energy, valence)
        if df.empty:
            st.info("No songs match these filters.")
        else:
            st.caption(f"Showing {len(df)} songs, sorted by popularity (up to 200).")
            st.dataframe(df, hide_index=True)
            download(df, "song_explorer.csv")

with tab1:
    st.subheader("Most popular artist in each genre")
    min_tracks = st.slider("Minimum songs per artist", 1, 10, 3)
    df = load("top_artist_by_genre", min_tracks)
    if df.empty:
        st.info("No artists match this filter.")
    else:
        df["avg_popularity"] = df["avg_popularity"].astype(float)
        df["label"] = df["genre_name"] + ": " + df["artist_name"]
        st.bar_chart(df, x="label", y="avg_popularity", horizontal=True,
                     x_label="Average popularity", y_label="")
        df = df.drop(columns="label")
        st.dataframe(df, hide_index=True)
        download(df, "top_artist_by_genre.csv")

with tab2:
    st.subheader("Songs that appear in the most playlists")
    min_pop = st.slider("Minimum track popularity", 0, 100, 0, step=5)
    df = load("most_playlisted_songs", min_pop)
    if df.empty:
        st.info("No songs match this filter.")
    else:
        st.dataframe(df, hide_index=True)
        download(df, "most_playlisted_songs.csv")

with tab3:
    st.subheader("Audio features of high vs. low popularity songs")
    threshold = st.slider("High-popularity threshold", 40, 90, 68)
    df = load("audio_feature_gap", threshold)
    if df.empty or df["avg_high_popularity"].isna().all():
        st.info("No songs reach this threshold.")
    else:
        long = df.melt(id_vars="feature",
                       value_vars=["avg_high_popularity", "avg_low_popularity"],
                       var_name="group", value_name="average")
        long["average"] = long["average"].astype(float)
        st.bar_chart(long, x="feature", y="average", color="group", stack=False,
                     x_label="", y_label="Average value")
        st.dataframe(df, hide_index=True)
        download(df, "audio_feature_gap.csv")

with tab4:
    st.subheader("Genre popularity over time")
    genres = st.multiselect("Genres", all_genres, default=default_genres, key="tr_genres")
    year_from, year_to = st.slider("Release years", min_year, max_year,
                                   (max(min_year, max_year - 10), max_year), key="tr_years")
    if not genres:
        st.info("Pick at least one genre.")
    else:
        df = load("genre_trends", tuple(genres), year_from, year_to)
        if df.empty:
            st.info("No songs match these filters.")
        else:
            df["avg_popularity"] = pd.to_numeric(df["avg_popularity"])
            wide = df.pivot(index="release_year", columns="genre_name", values="avg_popularity")
            st.line_chart(wide, x_label="Release year", y_label="Average popularity")
            st.dataframe(df, hide_index=True)
            download(df, "genre_trends.csv")
