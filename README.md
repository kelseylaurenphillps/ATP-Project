# 🎾 ATP Tennis, but you can just ask it questions

I've been playing tennis for about 15 years and play in college now, so I spend a lot of time thinking about the pro game. I'm always wondering things like *"wait, how good is Alcaraz against top-10 guys, really?"* or *"who's actually the best on hard courts this year?"* The answers are out there, but they're scattered across a dozen sites, and none of them let you ask your own question.

So I built this: a data model of every tour-level ATP singles match since 2000 (about 79,000 of them), which I'm hosting on my own server so anyone can plug it into Claude and just *ask*.

## What can it answer?

Stuff like:

- Who had the best win rate in 2025? (Sinner, 58–6. Alcaraz was right behind at 71–9.)
- How does a player do against top-10 opponents vs. everyone else?
- What were the biggest upsets of the Australian swing?
- Who's the best server? Best returner? Who saves the most break points?
- What's the head-to-head between any two players?

## Where the data comes from

All the match data was collected by **Jeff Sackmann** (Tennis Abstract), who's been doing this for years and is basically the reason tennis analytics exists outside the ATP itself. His data is shared under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), so this project is non-commercial and credits him.

Fun twist: partway through this project, his original GitHub repo started returning 404. Luckily someone had made an [archive copy](https://github.com/Aneeshers/tennis-sackmann-archive), so that's what I use now. The archive was frozen in June 2026, so **the data runs through the 2026 French Open**. Hooking up a live source for the 2027 season is next on my list.

## How it works

1. **`fetch_atp.py`** downloads the raw CSVs, cleans them up, and saves them as Parquet files in `data/`.
2. **`atp.malloy`** is the model. It defines things like "win rate" and "upset" once, so every question uses the same definitions.
3. The model runs on a **malloyyo server on Google Cloud Run**. Add the server as a connector in Claude, and Claude can query the model directly.

A couple of things I had to figure out along the way:

- **Every match is stored twice**, once from each player's side. Sounds weird, but it turns "what's this player's record?" into a simple count instead of a messy join.
- **The season comes from the tournament ID, not the date.** The United Cup often starts in late December, and I didn't want it counted in the wrong year.
- **Column types change from season to season** in the raw files (seeds can be numbers or things like "WC"), so the script reads everything as text first and converts it on purpose.

## Run it yourself

```bash
pip install duckdb
python fetch_atp.py
```

Then open `atp.malloy` in VS Code (with the Malloy extension) and try one of the example queries at the bottom:

```malloy
run: player_matches -> leaderboard + { where: season = 2025 }
```

**Note:** the model reads its data from public Parquet files on Google Cloud Storage, so it works as-is with no download. To use your own copy instead, run `fetch_atp.py` as above, then change each `https://storage.googleapis.com/atp-analytics-data-kelsey/<name>.parquet` in `atp.malloy` to `data/<name>.parquet`.

---

*Built as my final project for [course name] with Dr. Olsen.*
