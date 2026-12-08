# ATP Tour Analytics: Malloy model

A Malloy model of ATP tour-level singles matches (2000 to now), built to be served from my own malloyyo server so anyone can ask questions about it in Claude.

Data: [Jeff Sackmann / Tennis Abstract](https://github.com/JeffSackmann/tennis_atp), licensed CC BY-NC-SA 4.0.

## Build the data

```bash
pip install duckdb
python fetch_atp.py            # downloads seasons 2000 to now, writes data/*.parquet
```

Check the last line it prints ("Latest match in the data: ..."). If that date is well behind the real tour, the source hasn't been updated yet.

| File | Rows | Use it for |
|---|---|---|
| `matches.parquet` | one per match | upsets, champions, tournaments |
| `player_matches.parquet` | two per match, one per player | win rate, records, serve/return stats |
| `players.parquet` | one per player | hand, country, height, age |
| `rankings.parquet` | one per player per week (2020 to now) | rank history, weeks at No. 1 |

## Try it

Open `atp.malloy` in VS Code with the Malloy extension and run the examples at the bottom, e.g.

```malloy
run: player_matches -> leaderboard + { where: season = 2026, surface = 'Hard' }
run: player_matches -> vs_ranking_band + { where: player_name = 'Carlos Alcaraz' }
run: matches -> biggest_upsets + { where: is_australian_swing }
```

## Notes

- **Season** comes from the tournament id, not the date, because the United Cup often starts in late December of the previous year.
- Serve/return stats are missing for some matches (mostly Davis Cup and older years). Those matches count toward win rate but not toward serve percentages.
- `minutes` is a reserved word in Malloy, so the model writes it as `` `minutes` ``.
