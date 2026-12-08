"""
Download Jeff Sackmann's ATP data and convert it to Parquet for Malloy.

Data: https://github.com/JeffSackmann/tennis_atp
License: CC BY-NC-SA 4.0 -- credit Jeff Sackmann / Tennis Abstract on your site.

Usage:
    pip install duckdb
    python fetch_atp.py                 # seasons 2000 through this year
    python fetch_atp.py --start 1990    # more history
    python fetch_atp.py --raw-dir raw   # use CSVs you already downloaded

Writes to ./data:
    matches.parquet         one row per match (tour-level singles)
    player_matches.parquet  two rows per match: one from each player's side
    players.parquet         one row per player
    rankings.parquet        weekly rankings, 2020 to now
"""

import argparse
import datetime
import pathlib
import urllib.error
import urllib.request

import duckdb

BASE = "https://raw.githubusercontent.com/JeffSackmann/tennis_atp/master/"
RANKING_FILES = ["atp_rankings_20s.csv", "atp_rankings_current.csv"]


def download(name: str, raw_dir: pathlib.Path) -> pathlib.Path | None:
    """Download one file into raw_dir. Returns None if it doesn't exist (404)."""
    dest = raw_dir / name
    try:
        with urllib.request.urlopen(BASE + name, timeout=60) as resp:
            dest.write_bytes(resp.read())
        print(f"  downloaded {name}")
        return dest
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"  skipped {name} (not published yet)")
            return None
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, default=2000)
    parser.add_argument("--end", type=int, default=datetime.date.today().year)
    parser.add_argument("--raw-dir", default="raw")
    parser.add_argument("--out-dir", default="data")
    parser.add_argument("--no-download", action="store_true",
                        help="only convert CSVs already in --raw-dir")
    args = parser.parse_args()

    raw = pathlib.Path(args.raw_dir)
    out = pathlib.Path(args.out_dir)
    raw.mkdir(exist_ok=True)
    out.mkdir(exist_ok=True)

    if not args.no_download:
        print("Downloading from GitHub...")
        names = [f"atp_matches_{y}.csv" for y in range(args.start, args.end + 1)]
        names += ["atp_players.csv"] + RANKING_FILES
        for n in names:
            download(n, raw)

    match_files = sorted(str(p) for p in raw.glob("atp_matches_[0-9][0-9][0-9][0-9].csv"))
    if not match_files:
        raise SystemExit("No match files found -- check your internet connection or --raw-dir.")
    print(f"Converting {len(match_files)} season files...")

    con = duckdb.connect()

    # Read every column as text, then cast on purpose. Column types drift
    # between seasons (e.g. seeds like "WC"), and this keeps one bad file
    # from breaking the whole load.
    con.execute(f"""
        CREATE TABLE raw_matches AS
        SELECT * FROM read_csv({match_files!r}, union_by_name = true,
                               all_varchar = true, header = true)
    """)

    con.execute("""
        CREATE TABLE matches AS
        SELECT
            tourney_id || '-' || match_num                     AS match_id,
            tourney_id,
            -- The season comes from the tournament id ("2026-0580"), not the
            -- date: the United Cup often starts in late December of the year before.
            TRY_CAST(split_part(tourney_id, '-', 1) AS INTEGER) AS season,
            tourney_name,
            surface,
            tourney_level,
            TRY_CAST(draw_size AS INTEGER)                      AS draw_size,
            TRY_STRPTIME(tourney_date, '%Y%m%d')::DATE          AS tourney_date,
            TRY_CAST(match_num AS INTEGER)                      AS match_num,
            round,
            TRY_CAST(best_of AS INTEGER)                        AS best_of,
            score,
            TRY_CAST(minutes AS INTEGER)                        AS minutes,

            TRY_CAST(winner_id AS INTEGER)    AS winner_id,
            winner_name,
            winner_seed,
            winner_entry,
            winner_ioc,
            TRY_CAST(winner_age AS DOUBLE)    AS winner_age,
            TRY_CAST(winner_rank AS INTEGER)  AS winner_rank,
            TRY_CAST(winner_rank_points AS INTEGER) AS winner_rank_points,

            TRY_CAST(loser_id AS INTEGER)     AS loser_id,
            loser_name,
            loser_seed,
            loser_entry,
            loser_ioc,
            TRY_CAST(loser_age AS DOUBLE)     AS loser_age,
            TRY_CAST(loser_rank AS INTEGER)   AS loser_rank,
            TRY_CAST(loser_rank_points AS INTEGER) AS loser_rank_points,

            TRY_CAST(w_ace AS INTEGER) AS w_ace,       TRY_CAST(l_ace AS INTEGER) AS l_ace,
            TRY_CAST(w_df AS INTEGER) AS w_df,         TRY_CAST(l_df AS INTEGER) AS l_df,
            TRY_CAST(w_svpt AS INTEGER) AS w_svpt,     TRY_CAST(l_svpt AS INTEGER) AS l_svpt,
            TRY_CAST(w_1stIn AS INTEGER) AS w_1st_in,  TRY_CAST(l_1stIn AS INTEGER) AS l_1st_in,
            TRY_CAST(w_1stWon AS INTEGER) AS w_1st_won, TRY_CAST(l_1stWon AS INTEGER) AS l_1st_won,
            TRY_CAST(w_2ndWon AS INTEGER) AS w_2nd_won, TRY_CAST(l_2ndWon AS INTEGER) AS l_2nd_won,
            TRY_CAST(w_SvGms AS INTEGER) AS w_sv_gms,  TRY_CAST(l_SvGms AS INTEGER) AS l_sv_gms,
            TRY_CAST(w_bpSaved AS INTEGER) AS w_bp_saved, TRY_CAST(l_bpSaved AS INTEGER) AS l_bp_saved,
            TRY_CAST(w_bpFaced AS INTEGER) AS w_bp_faced, TRY_CAST(l_bpFaced AS INTEGER) AS l_bp_faced
        FROM raw_matches
        WHERE winner_id IS NOT NULL AND loser_id IS NOT NULL
    """)

    # Two rows per match, one from each player's point of view. This is what
    # makes "win rate by player" a simple count instead of a self-join.
    side = """
        SELECT
            match_id || '-' || {p}_id AS player_match_id,
            match_id, tourney_id, season, tourney_name, surface, tourney_level,
            tourney_date, round, best_of, score, minutes,
            {won}                AS won,
            {p}_id               AS player_id,
            {p}_name             AS player_name,
            {p}_rank             AS player_rank,
            {p}_seed             AS player_seed,
            {p}_entry            AS player_entry,
            {p}_age              AS player_age,
            {o}_id               AS opponent_id,
            {o}_name             AS opponent_name,
            {o}_rank             AS opponent_rank,
            {ps}_ace AS aces, {ps}_df AS double_faults, {ps}_svpt AS serve_points,
            {ps}_1st_in AS first_serves_in, {ps}_1st_won AS first_serve_points_won,
            {ps}_2nd_won AS second_serve_points_won,
            {ps}_bp_saved AS break_points_saved, {ps}_bp_faced AS break_points_faced,
            {os}_svpt AS return_points,
            {os}_svpt - {os}_1st_won - {os}_2nd_won AS return_points_won
        FROM matches
    """
    con.execute(f"""
        CREATE TABLE player_matches AS
        {side.format(won='true',  p='winner', o='loser',  ps='w', os='l')}
        UNION ALL
        {side.format(won='false', p='loser',  o='winner', ps='l', os='w')}
    """)

    con.execute(f"""
        CREATE TABLE players AS
        SELECT
            TRY_CAST(player_id AS INTEGER)            AS player_id,
            trim(name_first || ' ' || name_last)       AS player_name,
            name_first, name_last, hand, ioc,
            TRY_STRPTIME(dob, '%Y%m%d')::DATE         AS birth_date,
            TRY_CAST(height AS INTEGER)               AS height_cm
        FROM read_csv('{raw / "atp_players.csv"}', all_varchar = true, header = true)
        WHERE TRY_CAST(player_id AS INTEGER) IS NOT NULL
    """)

    ranking_files = [str(raw / f) for f in RANKING_FILES if (raw / f).exists()]
    if ranking_files:
        con.execute(f"""
            CREATE TABLE rankings AS
            SELECT DISTINCT
                TRY_STRPTIME(ranking_date, '%Y%m%d')::DATE AS ranking_date,
                TRY_CAST(rank AS INTEGER)                  AS rank,
                TRY_CAST(player AS INTEGER)                AS player_id,
                TRY_CAST(points AS INTEGER)                AS points
            FROM read_csv({ranking_files!r}, union_by_name = true,
                          all_varchar = true, header = true)
        """)
        # Flag the most recent week so the model can show "current" rankings.
        con.execute("""
            ALTER TABLE rankings ADD COLUMN is_latest_week BOOLEAN;
            UPDATE rankings SET is_latest_week = (ranking_date = (SELECT max(ranking_date) FROM rankings));
        """)

    for table in ["matches", "player_matches", "players", "rankings"]:
        if con.execute(f"SELECT count(*) FROM information_schema.tables WHERE table_name = '{table}'").fetchone()[0]:
            path = out / f"{table}.parquet"
            con.execute(f"COPY {table} TO '{path}' (FORMAT parquet, COMPRESSION zstd)")
            n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            print(f"  wrote {path} ({n:,} rows)")

    latest = con.execute("SELECT max(tourney_date), max(season) FROM matches").fetchone()
    print(f"Latest match in the data: {latest[0]} (season {latest[1]})")
    print("If that date is weeks behind the real tour, the source hasn't caught up yet.")


if __name__ == "__main__":
    main()
