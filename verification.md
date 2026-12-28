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

### Full-history boundary check

Through 27 December 2026 the 22 published xEquation months contained 971 rated standard rapid games. The [November archive](https://api.chess.com/pub/player/xequation/games/2026/11) included games 188430259942 and 188430305232 with end times of 07:03:35 and 07:07:38 UTC on 1 December. The reader retains the source month for predecessor lookup and uses UTC for ordering. It flags such a one-day boundary spill. A wider mismatch stops that page. The first observed post was 565. With no assumed opening this gives one recorded anchor plus 970 later changes, ending at 833 in this sample.

A 28 December refresh added four rapid games, so the same browser build processed 975 recorded games and plotted 974 changes. The test served recorded API responses to a Chromium worker with a 23-request forward cap and 15 extra ancestry requests. As expected, the root timeline was complete, the holder timeline paused on the first unknown recipient and one earlier donor history expanded. This is a coverage check, not a claim to have mapped the whole transfer graph.
