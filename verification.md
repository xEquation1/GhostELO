# PubAPI verification

These are observations from real serial GETs on 27 December 2026 UTC, before
building the tracer. They are a sample. The client also validates each new page.

* [Published Data API](https://www.chess.com/news/view/published-data-api#pubapi-endpoint-games-archive)
  calls the monthly side ratings post-game, specifies end-of-game months,
  and documents conditional GET, serial access and 429 handling.
* [erik archive index](https://api.chess.com/pub/player/erik/games/archives)
  returned HTTP 200, 234 monthly URLs and a weak ETag. Sending that exact value
  as If-None-Match returned HTTP 304 with an empty body.
* [January 2024](https://api.chess.com/pub/player/erik/games/2024/01) returned a
  games array of 81 entries. Filtering left 62 bullet and 14 daily. For this
  player's 61 + 13 within-class changes the PGN Elo was the JSON post-rating
  every time. Example [97878561855](https://www.chess.com/game/live/97878561855)
  followed 1699, and both BlackElo and black.rating were 1705. Each side had
  a username, rating, result, @id and uuid.
* [xEquation archive index](https://api.chess.com/pub/player/xequation/games/archives)
  returned 22 URLs. [December 2026](https://api.chess.com/pub/player/xequation/games/2026/12)
  returned 256 games, 253 rated standard rapid and 3 unrated odds. For rapid,
  after the first record in the sample, 243 tags matched only the post value
  and 9 matched both. The [last game](https://www.chess.com/game/live/191011638222)
  and [stats](https://api.chess.com/pub/player/xequation/stats) agreed on
  rating 833 and timestamp 1798405361. Running the packaged verifier returned
  HTTP 200, 200, 304. Public archives and stats can change.
* Check it independently with the command in the README. A first-in-month game
  has no comparison in that command. The actual tracer crosses month boundaries.
  These checks do not establish that every PGN generator, rating correction or
  historic account behaves this way. Never backfill a prior using Elo tags.
  Rate limiting, disappearing records and redirects are tested by simulation.
  We did not deliberately cause a rate limit.
