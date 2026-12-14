# Spotify Popularity Explorer
A PostgreSQL database and Streamlit dashboard for exploring how a song's audio features, genre, artists and release date relate to its popularity on Spotify.


## Why this exists
Two songs can have similar energy, tempo and genre, but one could reach millions of listeners while the other goes unnoticed. This project turns a flat Kaggle export of Spotify track data into a normalized relational database and puts a read-only Streamlit dashboard on top of it.


## Audience
Our target audience covers a wide range of people. Music enthusiasts and playlist makers use the application to find tracks that match a certain mood or energy level, like high-valence, danceable songs for a workout playlist, and to see what genres and subgenres a track belongs to. Aspiring and independent artists can compare the audio characteristics of their genre's most popular songs with its least popular ones, to understand what popular music in their niche tends to have in common. Music industry and marketing analysts can look for popularity trends by genre, artist and release date to support decisions about promotions and playlist building. Students and data analysts get a structured, queryable dataset for research into various topics.

## Features
This app is query-only. Users can filter and analyze the data, but cannot add, edit or delete records. Every page sends parameterized SQL and shows the results as tables and charts.


## Pages
There are 5 pages. Every page has a button to download its results as a CSV file.

- Song Explorer -> Filter songs by genre, release year, popularity, energy and valence to find songs for a specific mood
- Top Artist by Genre -> The most popular artist in each genre. You can set the minimum number of songs an artist needs to be counted.
- Most-Playlisted Songs -> The songs that show up in the most playlists, filtered by minimum popularity
- Audio Features -> Compares high and low popularity songs on danceability, energy, valence, acousticness and instrumentalness. The popularity cutoff is adjustable (68 by default).
- Genre Trends -> Average popularity for each genre by release year


## Project files
```
README.md
requirements.txt
schema_and_queries.sql   # tables, indexes, triggers and the 4 queries
database_backup.sql      # full database backup
app/main.py              # Streamlit app
app/database.py          # database connection and queries
report.pdf
```


# Quick Start

You need Python 3.10 or newer and PostgreSQL installed and running.

## Install Python dependencies
Run these from the project folder.
```
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Set up the database
```
createdb -U postgres spotify
psql -U postgres -d spotify -f database_backup.sql
```

## Connect the app to your database
By default the app connects as `postgres` with no password on `localhost:5432`. If your setup is different, set these before running the app:
```
export DB_HOST=localhost
export DB_PORT=5432
export DB_NAME=spotify
export DB_USER=postgres
export DB_PASSWORD=your_password
```
On Windows Command Prompt, use `set` instead of `export`.

## Run the application
```
streamlit run app/main.py
```
It opens in your browser at http://localhost:8501.


## Data source
Spotify Music Dataset from Kaggle, which comes as two files: about 1,680 high-popularity tracks and 3,140 low-popularity tracks.
