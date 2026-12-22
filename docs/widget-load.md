# Several widget rows loading together

With the [development dependencies](development.md) installed, run these
commands from the repository root.

```sh
python3 tools/benchmark_widget_load.py
python3 tools/run_tests.py --pattern test_widget_load.py
```

The benchmark reports aggregate counts. It uses a temporary Development Video
profile, a fabricated login and saved widget links. Each refresh runs the
Development Video entry function with a fresh runtime, Kodi screen double and
HTTP connections backed by memory. The three rows share credentials, selections
and the Trakt request limiter on disk. Login and picking the folders are outside
the measured requests.

## Normal reads

One personal and one liked list have 101 entries each. They share 41 movies.
The personal list also contains a show. The two lists therefore contain 161
distinct titles, including 160 movies.

| Row | Tiles | Total GETs | List item GETs | History GETs |
|---|---:|---:|---:|---:|
| Personal list | 101 | 5 | 2 | 0 |
| All titles across selected lists | 161 | 7 | 4 | 0 |
| All movies with progress across selected lists | 160 | 9 | 4 | 2 |
| All three rows | 422 | 21 | 10 | 2 |

Each total includes account settings and both list indexes. Movie progress also
reads watched movies and paused playback. Tiles count appearances across rows.
The serial and concurrent samples make the same number of requests because each
invocation fetches its own data. A shared cooldown does not combine identical
reads. No numeric Trakt quota is assumed.

## Three saved rows sharing an expired login

The `expired` sample advances the clock by one hour. The catalogue opens
first and holds the reply to its single token refresh POST. The personal
and movie rows each open while that reply is pending. Each reports a busy
directory with zero connections and zero tiles. Neither opens a dialog or
tries to refresh again. When the reply arrives, the catalogue makes seven
GETs and displays its 161 titles.

An explicit reopen of the three saved links uses the rotated login. The
rows return all 422 tile appearances in 21 GETs with no further POST. This
case uses a fixed order to exercise overlapping invocations. It does not
predict which skin row will start first.

A separate test replaces the account before releasing the delayed reply.
All three original invocations fail without tiles. The old links still fail
on reopen before reading any list items or history. The new account can
select its own lists and load all three rows using fresh links.

## When the provider asks HomeFX to wait

Three workers send their settings requests before any worker consumes the
reply. The limited sample holds two responses while the catalogue reads both
lists. The final page returns HTTP 429 with a 17-second Retry-After. The movie
row's delayed settings response then returns a shorter three-second delay.
The personal row receives a successful settings response but its next request
is blocked locally.

- The interrupted refreshes issue nine GETs in total, including both 429s.
  No row publishes partial titles, opens a dialog or requests disk caching.
- At 16 seconds, explicit new refreshes open zero connections. The late shorter
  delay cannot shorten the first cooldown.
- At 17 seconds, an explicit concurrent refresh returns all three rows. Blocked
  opens did not extend the wait. No automatic retry occurs.

Additional tests cover a malformed delay, the 60-second fallback, an independent
profile and rejected Kodi directory submission. The checks inspect generated
links and the request-limit database for private fixture text. The JSON contains
no titles, account identifiers, links, profile paths or credentials.

The clock advances synthetically. These counts do not measure Kodi responsiveness,
service latency, real quotas or how the skin schedules its rows. For the
[TV check](testing-on-tv.md), compare first open after restart and immediate
reopen for one row, then add a second. Record each outcome, approximate loading
time and whether focus stays responsive. Never try to provoke a live rate limit.
