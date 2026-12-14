import altair as alt
import pandas as pd
import streamlit as st

import database as db

st.set_page_config(page_title="Spotify Popularity Explorer", layout="wide")


# results are cached so moving a slider back to an old value doesn't re-run the query
@st.cache_data(ttl=600)
def run(name, *args):
    return getattr(db, name)(*args)


def get(name, *args):
    try:
        return run(name, *args)
    except db.DatabaseError as e:
        st.error(str(e))
        st.stop()


def csv_button(df, filename):
    st.download_button("Download CSV", df.to_csv(index=False), filename, "text/csv", key=filename)


st.title("Spotify Popularity Explorer")
st.caption("INST427 Group 9: Kenneth Fadojutimi, Duale Hussein, Krishna Desai")

genre_list = get("get_genres")
first_year, last_year = get("get_year_range")

explorer, artists, playlists, features, trends = st.tabs(
    ["Song Explorer", "Top Artist by Genre", "Most-Playlisted Songs", "Audio Features", "Genre Trends"]
)

with explorer:
    st.subheader("Find songs for a mood")
    st.write("Want upbeat songs for the gym? Push energy and valence up. Something calmer? Bring them down.")
    left, right = st.columns(2)
    picked = left.multiselect("Genres", genre_list, placeholder="All genres", key="ex_genres")
    years = right.slider("Release years", first_year, last_year, (first_year, last_year), key="ex_years")
    a, b, c = st.columns(3)
    min_pop = a.slider("Minimum popularity", 0, 100, 0, step=5, key="ex_pop")
    energy = b.slider("Energy", 0.0, 1.0, (0.0, 1.0), step=0.05, key="ex_energy")
    valence = c.slider("Valence (how happy it sounds)", 0.0, 1.0, (0.0, 1.0), step=0.05, key="ex_valence")

    songs = get("explore_songs", tuple(picked or genre_list), years[0], years[1], min_pop, energy, valence)
    if songs.empty:
        st.info("Nothing matches those filters, try loosening them.")
    else:
        st.caption(f"{len(songs)} songs (top 200 by popularity)")
        songs.columns = ["Song", "Artists", "Genres", "Year", "Popularity", "Energy", "Valence", "Danceability"]
        st.dataframe(songs, hide_index=True)
        csv_button(songs, "song_explorer.csv")

with artists:
    st.subheader("Who's the most popular artist in each genre?")
    min_songs = st.slider("Only count artists with at least this many songs", 1, 10, 3)
    top = get("top_artist_by_genre", min_songs)
    if top.empty:
        st.info("No artists have that many songs in one genre.")
    else:
        top["avg_popularity"] = top["avg_popularity"].astype(float)
        top["label"] = top["genre_name"] + ": " + top["artist_name"]
        bars = alt.Chart(top).mark_bar().encode(
            x=alt.X("avg_popularity", title="Average popularity", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("label", sort="-x", title=None, axis=alt.Axis(labelLimit=300)),
            tooltip=["genre_name", "artist_name", "n_tracks", "avg_popularity"],
        )
        st.altair_chart(bars, width="stretch")
        top = top.drop(columns="label")
        top.columns = ["Genre", "Artist", "Songs", "Avg popularity"]
        st.dataframe(top, hide_index=True)
        csv_button(top, "top_artist_by_genre.csv")

with playlists:
    st.subheader("Which songs show up in the most playlists?")
    floor = st.slider("Minimum popularity", 0, 100, 0, step=5)
    most = get("most_playlisted_songs", floor)
    if most.empty:
        st.info("No songs at that popularity.")
    else:
        most.columns = ["Song", "Popularity", "Playlists"]
        st.dataframe(most, hide_index=True)
        csv_button(most, "most_playlisted_songs.csv")

with features:
    st.subheader("What do popular songs sound like compared to the rest?")
    cutoff = st.slider("Songs at or above this popularity count as popular", 40, 90, 68)
    gap = get("audio_feature_gap", cutoff)
    if gap.empty or gap["avg_high_popularity"].isna().all():
        st.info("No songs are that popular, lower the cutoff.")
    else:
        plot = gap.melt(id_vars="feature", value_vars=["avg_high_popularity", "avg_low_popularity"],
                        var_name="group", value_name="average")
        plot["average"] = plot["average"].astype(float)
        plot["group"] = plot["group"].map({
            "avg_high_popularity": f"Popularity {cutoff}+",
            "avg_low_popularity": f"Under {cutoff}",
        })
        st.bar_chart(plot, x="feature", y="average", color="group", stack=False,
                     x_label="", y_label="Average (0 to 1)")
        gap.columns = ["Feature", "Popular avg", "Less popular avg", "Difference", "Rank"]
        st.dataframe(gap, hide_index=True)
        csv_button(gap, "audio_features.csv")

with trends:
    st.subheader("How has each genre's popularity changed over time?")
    start = [g for g in ["pop", "hip-hop", "rock", "latin", "electronic"] if g in genre_list]
    chosen = st.multiselect("Genres", genre_list, default=start, key="tr_genres")
    span = st.slider("Release years", first_year, last_year,
                     (max(first_year, last_year - 10), last_year), key="tr_years")
    if not chosen:
        st.info("Pick at least one genre.")
    else:
        trend = get("genre_trends", tuple(chosen), span[0], span[1])
        if trend.empty:
            st.info("No songs from those genres in those years.")
        else:
            trend["avg_popularity"] = pd.to_numeric(trend["avg_popularity"])
            lines = trend.pivot(index="release_year", columns="genre_name", values="avg_popularity")
            lines.index = lines.index.astype(str)
            st.line_chart(lines, x_label="Release year", y_label="Average popularity")
            st.caption("A gap in a line means that genre has no songs from that year in our data.")
            trend.columns = ["Genre", "Year", "Songs", "Avg popularity", "Change from last year",
                             "3-year moving avg", "Running song total"]
            st.dataframe(trend, hide_index=True)
            csv_button(trend, "genre_trends.csv")
