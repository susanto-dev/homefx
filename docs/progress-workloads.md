# Offline progress widget workload

From the repository root, run the workload and its regression checks with Python 3.11 or 3.12.

```sh
python3 tools/benchmark_progress.py
python3 tools/run_tests.py --pattern test_progress_benchmark.py
```

The workload drives HomeFX's Development directory renderer through the shared
Kodi test doubles. It uses a temporary account profile and fabricated GET
responses. Most samples use noon UTC on 14 November 2026. The four episode
date folders also test how results change across midnight. Each render opens
a fresh library and session against the same temporary stores. The workload
reuses saved folder URLs and excludes setup and source picker calls from the
counts.

The [multi-widget workload](widget-load.md) compares three sequential and
overlapping refreshes using the same Development Video profile. It also checks
how rows recover from a shared Trakt cooldown.

## Recover across midnight

Run `python3 -m tools.benchmark_midnight_recovery` separately. Eleven
Development Video opens reuse a temporary profile and saved links.
A fabricated 429 on the sixth Continue GET at 23:55:01 UTC on 31 December
sets a ten-minute wait. Calendar at midnight and a saved detail one second
before expiry submit no requests. Calendar reopens at 00:05:01 UTC.

Both folders still show two tiles. The workload compares ordered media
types and IDs. A rescheduled episode keeps its link and shows the revised
date. The old link for the episode that aired at midnight expires. Its new
Continue entry requires independent pause data. The watched movie with
the same numeric ID disappears and its saved detail stays unavailable.

| Invocation | GET attempts | Median ms |
|---|---:|---:|
| Initial Calendar | 2 | 25.5 |
| Initial Continue | 6 | 39.5 |
| Limited Continue | 6 | 32.0 |
| Blocked Calendar | 0 | 11.6 |
| Blocked detail | 0 | 12.7 |
| Reopened Calendar | 2 | 24.7 |
| Reopened Continue | 6 | 53.8 |

The four other detail opens account for 11 of the 33 GETs across the
journey. These are per-invocation wall time medians from nine local runs
in one Python 3.12.14 process. They include temporary storage and doubles,
exclude setup and the virtual wait, and cannot predict network or TV latency.
The JSON reports counts, success, virtual seconds and elapsed nanoseconds.

## Reading the JSON

Each sample reports total GET attempts and submitted media rows. Separate counters
cover list items, personal calendar, pauses, per-show watched progress
(`history_reads`), movie watch history (`movie_history_reads`) and individual
movie and episode details (`movie_detail_reads` and `episode_detail_reads`).
The total also includes account settings and other metadata requests. These
budgets apply only to the fabricated inputs.

| Feed | Fabricated input | Expected rows per open | GET ceiling per open |
|---|---|---:|---:|
| Continue Watching baseline (`continue`) | Five paused episodes in different shows | 5 | 12 |
| Upcoming (`calendar`) | Twelve future episodes in the personal calendar | 12 | 2 |
| Personal calendar filtered to selected shows (`calendar_selected`) | Same twelve future episodes, ten matching shows | 10 | 6 |
| Next aired | Two seven-show lists with four shows in common, twelve aired episodes per show | 10 | 36 |
| Selected Continue watching | Five paused episodes across ten shows | 5 | 36 |
| Selected Next aired | Same shows as the existing Next aired widget | 10 | 36 |
| Selected Upcoming | One future episode per selected show | 10 | 36 |
| Selected Aired unwatched | Eleven aired episodes per show after excluding the watched premiere | 110 | 36 |
| Aired unwatched, first page | Direct open of page 1 | 20 | 36 |
| Aired unwatched, last page | Direct open of page 6 | 10 | 36 |
| Dashboard, all shows | Seven started, two caught up and one untouched | 10 | 36 |
| Dashboard, started shows | Same ten shows filtered by progress | 7 | 36 |

The two seven-show lists overlap on four shows. Selected episode progress
feeds read both lists and request watched progress once per distinct show.
Episode widgets check parent identities and terminal media rows on both opens.
Account-wide Continue Watching and the unfiltered personal calendar request
no list items.

The dashboard fixture gives seven shows a watched premiere, marks all aired
episodes watched for two more and leaves one untouched. Five of the started
shows also have paused episodes. Each open checks all ten shows individually
and shares one pause snapshot across them. The started filter changes which
shows appear while keeping the full history read budget.

The workload also opens two pages directly, once each. It checks the episode
order against the corresponding slice of the full widget and excludes the
navigation folder from the row count. Both pages still read the full selection.
The JSON contains only aggregate counts.

## Memory for selected episode pages

Each page still reads every selected show and validates all episode IDs,
including episodes outside the page. HomeFX counts every eligible episode
but keeps only those that could reach the requested page. For example,
on page 2 it needs at most the first 40 episodes per show in the combined
feed's order. An episode behind 40 others in its own show cannot move
into the first 40 when other shows join the results.

In the [selected series fixture](../tests/test_selected_series.py), two lists
of five shows each supplied 500 aired, unwatched episodes per show. All
5,000 had the same air time. Each open made 34 simulated reads after setup
with caching disabled. The first and last pages both reported 250 pages.

| Aired unwatched across selected shows | Rows returned | Peak MB before | Peak MB after |
|---|---:|---:|---:|
| Page 1 | 20 | 4.61 | 1.24 |
| Page 2 | 20 | 4.61 | 1.35 |
| Page 250 | 20 | 4.62 | 4.04 |
| Unpaged | 5,000 | 5.39 | 4.58 |

These Python 3.12.14 measurements use `tracemalloc` in decimal MB and
include building the simulated responses. They exclude network activity
and Kodi rendering. Later pages can require retaining every eligible episode.

### Reopening a saved episode

HomeFX still checks every eligible episode in one reference lookup. For
multiple shows it keeps each candidate's values with a shared set of field
names until it finds the match. A season or episode folder also keeps the rest of each
show in that format, so it can restore the matched show's full story order
without fetching it again. This includes watched episodes that were absent
from the unwatched feed.

Opening the last episode of page 250 in the same fixture gave these peaks.
All three paths still made 34 simulated reads per open.

| Saved episode path | Rows returned | Peak MB before | Peak MB after |
|---|---:|---:|---:|
| Episode detail | 1 | 4.43 | 3.14 |
| Seasons | 1 | 4.47 | 3.19 |
| Episodes in season 1 | 500 | 4.48 | 3.18 |

The saving comes from retaining less data across shows. Each individual
show still needs its full metadata and progress checks before filtering.
With one show, HomeFX skips this extra step. A single show with 5,000
episodes still peaked near 7.57 MB.

## Saved list widgets with many available lists

A separate offline measurement used the [widget identity fixture](../tests/test_trakt_widget_identity.py)
with 2,000 personal lists in 20 pages, no liked lists and two titles in the
saved list. Each open ran `Library.widget_list` and its final guard. A cold
open cleared the invocation cache first. A repeat open reused it before expiry.

| Open | Simulated GETs | Peak Python allocations before → after | CPU time before → after |
|---|---:|---:|---:|
| Cold | 23 | 2.08 → 1.14 MB | 35.1 → 22.2 ms |
| Repeat | 0 | 1.26 → 0.51 MB | 15.8 → 7.1 ms |

Both versions returned the same rows and charged 163,943 serialized bytes
to the cache. Copying flat list records directly avoids recursive field
copies. The [cache tests](../tests/test_trakt_library.py) cover isolation,
the byte limit with Unicode names and fallback for nested data.
These local Python 3.12 measurements use separate `tracemalloc` samples
and median process time per open across seven groups of three opens.
They exclude network and TV rendering time.

## Cache sizing for large saved lists

Using the same fixture and timing method, a separate cold open of
`Library.widget_list_page` loaded 2,000 fabricated movies from one saved
list. Each movie had identifiers, title, year, release date, genres, rating,
votes and an ASCII overview. All three cases read 23 simulated GETs and
returned the same first 20 titles as before, with the same final guard.

| Overview length | Cache result for titles | Peak Python allocations before → after | CPU time before → after |
|---|---|---:|---:|
| 80 | Retained | 2.04 → 2.04 MB | 35.1 → 32.0 ms |
| 700 | Over budget | 1.93 → 0.21 MB | 29.7 → 26.5 ms |
| 3,000 | Over budget | 6.99 → 0.41 MB | 43.2 → 25.9 ms |

The cache sizes 100 rows at a time and stops counting once the serialized
payload exceeds its budget. [Page validation](../tests/test_paged_titles.py)
still checks every title, including duplicates past the cutoff. No partial
entry survives. The main benefit is lower peak allocation for oversized
results. Timings for lists that fit varied between runs.

## Mixed lists in show and movie views

The [selected show test](../tests/test_selected_series.py) uses five lists of
2,000 entries each. Each list has 1,998 movies and two distinct shows. Show
progress and the selected-show calendar still validate all 10,000 titles,
including duplicate IDs within each kind and list. They now build display
rows and parse release dates for just the ten shows. Movie views likewise
skip display work for shows. The [combined movie tests](../tests/test_combined_movies.py)
check that an invalid show still blocks a movie view before history reads.

In a Python 3.12.14 sample, selecting those ten shows from prepared lists took
about 10 ms, down from 41 ms (median of seven runs of three calls, per call).
Peak Python allocations measured separately with `tracemalloc` fell from
1.79 MB to 0.17 MB. Both samples read all five lists. These figures exclude
transport, cache copies, history joins and Kodi rendering.

## Combined movie filters

Run this separate workload for the eight [combined movie views](combined-movies.md).

```sh
python3 tools/benchmark_movies.py
python3 tools/run_tests.py --pattern test_movie_benchmark.py
```

Two fabricated lists contain 101 movies each and share 42. The combined
row shows 160 distinct movies. Each filter takes ten GETs after setup and
folder selection. Three check account settings and list indexes, four fetch
list items, one reads watched movies (`history_reads` in this report) and
two fetch pauses.

| Filter | Tiles |
|---|---:|
| All movies with progress | 160 |
| Unwatched movies | 120 |
| Released unwatched movies | 80 |
| Unfinished released movies | 40 |
| Upcoming movies | 30 |
| Watched movies | 40 |
| Released unwatched without a partial pause | 40 |
| Undated unwatched movies | 20 |

The two 40-tile released unwatched groups cover the same movies as the
80-tile row. Opening both separately takes 20 GETs here. Upcoming includes
ten watched movies, so the eight counts overlap.

The second pause page adds a partial pause for one released movie and
replaces another movie's partial pause with 0%. The two titles swap groups
without changing either total. The workload checks movie IDs as well as
counts. When that page fails (`offline`), the row without a partial pause
reports failure and submits no tiles. It stops after nine GET attempts,
before requesting watched movies. Reopening the same folder after recovery
(`retry`) takes ten GETs and restores all 40 qualifying movies.

For the interactive [movie comparison](combined-movies.md#offline-comparison),
run `python3 tools/benchmark_movie_comparison.py`. It checks all eight
groups after a single load of five lists. The search starts on page 89
of **Undated unwatched movies** and returns to that page after opening a
match. The [workload test](../tests/test_movie_comparison_benchmark.py)
checks the order of all 180 matches, including the exclusion of watched
titles that also contain the search text.

### Memory for large combined movie lists

Combined movie folders check every list, watched ID and pause before
filtering. They keep compact title records while filtering and sorting.
Only the requested titles become display rows. A saved detail still checks
every eligible reference and requires one unique match.

A Python 3.12.14 sample used the [combined movie fixture](../tests/test_combined_movies.py)
with five prepared lists of 2,000 distinct movies each, IDs 1 through 10,000,
all released on January 1, 2020. Movie 1 was watched and movie 2 had a 42%
pause. Each call made eight simulated reads after account setup with caching
disabled. These included the list index, five lists, pauses and watched movies.

| Library view | Display rows | Peak MB before | Peak MB after |
|---|---:|---:|---:|
| Unfinished | 1 | 6.08 | 1.82 |
| All, page 1 | 20 | 7.24 | 3.70 |
| Saved detail from page 1 | 1 | 7.57 | 3.24 |
| All, unpaged | 10,000 | 7.77 | 7.76 |

The sample measures peak Python allocations with `tracemalloc` in decimal MB.
It excludes response preparation, transport, Kodi rendering and TV memory use.

### Memory for movies in one saved list

Single-list movie views now use the same compact records and progress rules.
The [paging tests](../tests/test_paged_titles.py) check that a title which
leaves a filtered list cannot open from an old detail link. Each link still
belongs to its original list.

A separate run placed the same 10,000 movies above in one prepared list.
Each view required four simulated reads after setup for the list index,
list contents, pauses and watched movies. The same Python allocation
measurement and exclusions apply.

| Single-list widget | Display rows | Peak MB before | Peak MB after |
|---|---:|---:|---:|
| Unfinished | 1 | 5.86 | 1.98 |
| All, page 1 | 20 | 7.32 | 3.48 |
| Saved detail from page 1 | 1 | 7.57 | 3.24 |
| All, unpaged | 10,000 | 7.76 | 7.76 |

## Saved episode rows across midnight

The workload opens the four [date folders](selected-series.md#which-row-to-use)
at noon UTC on 14 November 2026 (`first`) and reopens the same URLs at
midnight starting 15 November (`reopen`). Only the clock changes. Each of
the ten shows has episodes at the window boundaries.

| Folder | Tiles at noon | Tiles at midnight |
|---|---:|---:|
| Last 7 days (`selected_recent_7`) | 20 | 30 |
| Last 30 days (`selected_recent_30`) | 40 | 50 |
| Next 7 days (`selected_upcoming_7`) | 40 | 20 |
| Today UTC (`selected_today`) | 30 | 10 |

An episode airing at midnight moves from Next 7 days to Today and both
recent rows. An episode airing at 18:00 with unknown watch status qualifies
as upcoming at noon but stays out of the recent rows after it airs.

Choose Today for the UTC day or Next 7 days for a rolling look ahead. Each
open here takes 36 GETs, including ten watched progress reads and one pause
snapshot. Opening both rows takes 72 GETs. A shorter row still checks all
ten shows. The personal calendar below uses a different source.

## Personal calendar choices

Both [calendar rows](calendar-widget.md) read settings and the same seven UTC
dates from the personal calendar. Filtering to selected shows adds four GETs
here. HomeFX enumerates owned and liked lists, then reads both selected lists.
The calendar fixture adds two movies and an eleventh distinct show to the
overlapping lists. The movies share numeric IDs with two unselected calendar
shows. Neither movie admits an episode, and the extra show has no calendar
entry. The four shows in both lists contribute one episode each.

Use the filtered calendar to narrow personal results. A selected show missing
from Trakt’s personal calendar can still have upcoming episodes. The separate
[Selected Upcoming](selected-series.md) workload reads season metadata, history
and pauses without a seven-day cutoff. Neither calendar row makes those requests.

The workload checks the exact GET sequence on each fresh open. A failure on
the second list (`list_offline`) stops the filtered row before the calendar
request and submits zero tiles. The unfiltered row still returns twelve.
A failed calendar request (`calendar_offline`) leaves both rows empty.
Reopening each saved link after recovery (`retry`) restores its original
counts and episode order.

## Local work during rendering

`preference_transactions` counts calls to the preference store's SQLite
transaction helper during a render, including any selection changes.
`session_checks` counts calls to `Session.assert_current`, including checks
made inside the session. These measure calls, not elapsed time or disk I/O.

| Ten-show render | Preference transactions | Session checks | GETs |
|---|---:|---:|---:|
| Separate feed and selection checks | 195 | 534 | 36 |
| One snapshot per guard | 99 | 346 | 36 |

These counts apply to each selected episode progress and dashboard sample above,
including both direct pages and fresh reopens. Every guard reads the ordered
selection, list references, clear epoch and account feed reference together.
Session generation and data revision checks surround that read. The same
guard protects combined movies and the catalogue. No preference snapshot
is reused across guards. A change during staging still discards the result.

## Account-wide Continue Watching

The original five-episode baseline stays in the report. A second workload
opens all three folders against the same twelve pause records. Each open
reads settings and one complete pause snapshot. The combined row checks
movies and episodes separately even when they share a numeric Trakt ID.

| Folder | Movie history | Movie details | Show progress | Episode details | Total GETs | Tiles |
|---|---:|---:|---:|---:|---:|---:|
| Both (`continue_mixed`) | 1 | 2 | 5 | 6 | 16 | 8 |
| Movies only (`continue_movies`) | 1 | 2 | 0 | 0 | 5 | 2 |
| Episodes only (`continue_episodes`) | 0 | 0 | 5 | 6 | 13 | 6 |

A repeated movie pause results in one detail read. A more recent completed
record removes another movie before enrichment. Of three remaining movies,
one is already watched, leaving two detail requests and two tiles.
Six paused episodes span five shows, so two episodes share a progress
read. Each widget preserves latest-pause order.

Skipping the watched movie reduced the mixed row from 17 GETs to 16
and the movie row from six to five. Each saved one preference transaction
and six session checks per open. Tile identities and order stayed the same.
The episode row saw no change. A feed with no watched movies saves no requests.

Opening **both separate rows** takes 18 GETs here because each reads its own
settings and pauses. A single mixed row takes 16. Choosing just one media type
avoids the other type's metadata and history requests.

The `movie_offline` and `episode_offline` samples interrupt one detail read.
The mixed row and the affected single-media row fail silently with zero tiles.
The unaffected row still loads within its normal budget. Reopening each saved
URL after recovery (`retry`) restores the same counts as `first` and `reopen`.

## Recovery cases

- **offline / retry** interrupts the tenth show's watched progress request.
  The failed directory must submit zero rows. Reopening the same link with
  the failure removed restores all ten shows.
- **stale / reselected** changes the selection to the first list during item
  construction. The old directory must submit zero rows. The next open of
  that link must show only the seven remaining shows. The stale sample
  includes the selection change's own list enumeration requests.

Every sample checks directory completion. Widgets stay silent and direct pages
show only the loading indicator. The workload
uses no live account or service. Request counts cannot establish provider
latency, Kodi startup, skin responsiveness or device acceptance. Keep the
[TV checks](testing-on-tv.md) separate.

For mixed movie and show lists without history reads, see the
[offline catalogue and local search workload](catalogue-workloads.md).

## Visible cards and saved Next

[Compare visible rows and saved Next](validation-history.md#visible-cards-and-saved-next).

## Tagged rewinds and personal sources

[Check rewind and source timing](validation-history.md#tagged-rewinds-and-personal-sources).

## Earlier playback and rights checks

[Review playback and rights evidence](validation-history.md#earlier-playback-and-rights-checks).

## Remote list and source choices

In [My List or local playlist matches](../tests/test_skin_header_jump.py),
use Jump to focus a header by range and name. For 100 lists, the journey
from header one to 100 used two dialog replies, excluding movement within
the dialogs. The jump used six local profile probes and reused the opening
header scan. Only Select opened a preview. Back restored header 100. Search
also restored the exact local result without contacting Trakt. Arrow keys
remain available for shorter moves. A withdrawal invalidates the old ranges.

For [compact source selection](../tests/test_skin_compact_sources.py),
offer a range first only when more than ten choices are available. Keep
source check times and failure notices on both dialogs. Recheck access
before showing a second dialog and again before dispatch. A range with
only one item still requires explicit selection.

With 20 local files and 20 supplied links, start on the first choice and
use Down and Select without wrapping. The final link took 12 Down and
two Select presses in compact mode, versus 39 Down and one Select in
the default menu. Early choices can take an extra press. Both routes
used one read per group. The first simulated match arrived at 4 ms and
the menu at 100 ms, including the failed Cloud check. Choosing Supplied
alone used one 6 ms fixture read. No dialog time entered these totals.
These counts do not establish a Kodi key binding or network latency.

## Fewer prompts on long lists

In Settings → Display, combine a name or creator filter with Mixed,
Movies only or Series only. All includes empty lists. Show matches adds
to the checked rows, Only matches replaces them and Hide matches removes
them. Review the count and Apply, then Save separately. The saved layout
contains the choices in pin order. Future list changes never run the filter.

The [100-pin rehearsal](../tests/test_skin_display_composition.py) uses
25 lists of each type with deliberately similar labels. Selecting only
mixed lists took three dialog replies and seven profile probes, down from
36 replies and 40 probes for clearing, paging, checking and applying.
Both paths read two sets of headers and zero title previews. These are
dialog replies, not physical button counts.

In [local Search](../tests/test_skin_search_boundary.py), hold Right on
the final card of a full page. An empty next page leaves the card selected.
One integer remembers the result count for this local query and filter.
Each press still checks profile access and list withdrawal. A miss several
pages ahead cannot establish the end. Editing or leaving Search drops the
count. No title history is saved.

For each of 101 fresh searches for “night”, use 9,980 distinct matching
movies split into lists of 2,000 with a shorter last list. Time five Right
events starting on page 499, slot 20. The median fell from 23.32 to 1.19 ms
on the development host, with one title scan instead of ten. Separately,
cancel the first page prompt five times from page one. The median fell
from 8.78 to 1.31 ms with one count instead of five. Neither case reads
Trakt. Timings exclude setup, rendering and human input.

For [saved Next](../tests/test_skin_saved_next.py), confirm S2E1 after
S1E2 completes. The original Search pin survives the confirmation. The
first journey uses one pin choice, three guarded list reads and one source
read. Stop at 1:23, reopen via an explicit Trakt fixture alias and check
the independent resume landing. Return to the alias, then Back to Search
Trakt and Up to the local card. A manual episode choice needs its own
pin even for S2E1. This uses a recording player and fabricated titles.

## Find a title and choose a track

From an open [My List or Search preview](../tests/test_skin_preview_find.py),
find a title within the filtered list. Submit the same text to advance
and wrap. A miss keeps the page and slot. Back restores the header and
then the original Search card. This does not pin the list or start Video.

Finding “Night 1983” in a mixed list of 1,983 items took one submission
after typing. It scanned that list once, read one preview and checked
the profile six times. The match was the third card on page 100. Reaching
the same page with Right took 99 presses, 99 previews and 396 checks.
Typing cost depends on the controller.

On Home or Search, show the text immediately. Queue the current
[visible strip](../tests/test_skin_visible_artwork.py) for the next idle
turn. Only the latest ticket can request swatches. An edit releases the
old Search view even when the caller has yet to deliver a ticket. Stop
on cancellation or loss of access. There is no background loader.

With card five focused among 20 movies, slide a five-card viewport
from start index zero through four in one turn. Compare immediate
requests against flushing the last ticket with a constant profile,
no cancellation and synthetic swatches equal to the title number.
Across 101 alternating trials per path, median host time fell from
362 to 76 µs on Home and 207 to 41 µs on local Search. Both paths
finished with cards five through nine. Swatch reads fell from 25 to
five and profile probes from 120 to 24. This excludes rendering and
does not measure actual images or a Kodi event loop.

For [embedded subtitles](../tests/test_skin_track_menu.py), try 64
synthetic tracks with the last two matching the preferred code. The
optional compact menu focuses the range and the first match. Select the
range, move Down once and confirm the second match. A flat menu from
the first slot needs 64 presses without wrap. Both use six guarded
stream reads. Earlier tracks may need an extra confirmation. With a
measured resume at 40 minutes, the recorder stays paused during selection.
A stop during the range dialog blocks the next prompt. No language
preference selects a track automatically.

## Five-hour sprint through #317

The [#305 baseline](https://github.com/susanto-dev/homefx/pull/305) averaged
60.98% across 41 items. The revised estimate is 62.47%, up 1.49 percentage
points. The earlier updates recorded evidence without revising the scores.
Nine top-level items advanced directly. B10 also advanced through S06.
No item reached final acceptance. The remaining estimate fell from 154–272
to 152–268 engineer-hours.

| Work | Estimate change | Evidence and remaining work |
|---|---|---|
| Owned lists and history | B05 50→60%, B06 50→55%, T06 45→50% | [Recovery](https://github.com/susanto-dev/homefx/pull/310) and [fresh list access](https://github.com/susanto-dev/homefx/pull/316) cover lost replies and changed ownership. Live changes still require consent. |
| Provider and source selection | D05 50→55%, P01 55→60% | [Provider grants](https://github.com/susanto-dev/homefx/pull/312) and [personal discovery](https://github.com/susanto-dev/homefx/pull/317) now survive additional offline checks. Real handoff remains untested. |
| Native controls | P03 and P04 each 50→55% | [Callback identity](https://github.com/susanto-dev/homefx/pull/308) and [subtitle checks](https://github.com/susanto-dev/homefx/pull/313) protect the selected recording. Verify playback on hardware. |
| Resume and Next | P05 45→55%, P06 50→60% | [Resume](https://github.com/susanto-dev/homefx/pull/314), [completion](https://github.com/susanto-dev/homefx/pull/315) and [Next](https://github.com/susanto-dev/homefx/pull/316) retain the original recording. Real reporting remains disabled. |
| Home search | S06 30→40%, B10 40→41% | [Search](https://github.com/susanto-dev/homefx/pull/307) and [preview](skin-plan.md#preview-a-title-shared-by-many-lists) use less memory. Device timing and artwork rights remain open. |

The revised forecast removes one hour at both ends for B05 and P05
after the recovery rehearsals. P06 and S06 each lose one hour at the
high end because selection and preview regressions now have repeatable
checks. Other effort ranges and dependencies remain unchanged. T02 and
T04 take equal time before T06, so either branch can determine the finish.

[Final validation](https://github.com/susanto-dev/homefx/actions/runs/52701941075)
passed on both Python versions. The added profile checks cost about 2 ms
of local CPU time before the source picker in the saved-movie fixture.
The skin preview speedup concerns a separate operation.

## Returning to a saved Video list

B02 and Q04 still need on-device timing. The current reader indexes
existing canonical IDs once and compares every ordered row again after
callbacks. Five view checks and two owner checks remain.

| Saved movie lookup against `0980812` | Median CPU before → after | Peak traced bytes before → after |
|---|---:|---:|
| 10,000 rows | 37.855 → 25.694 ms | 2,335,622 → 1,222,022 |
| 20 rows on page two | 0.0633 → 0.0487 ms | 8,614 → 4,286 |

For each version use the [full row fixture](../tests/test_list_origin.py)
with a no-op guard. Select the last movie, reverse the list and require
index zero with a positive owner check. For 20 rows use page two of two
with 40 total items. In CPython 3.12.14 run eight cycles of old, new,
new, old. Collect garbage before each batch. Time only the lookup with
`process_time_ns`, once per batch for the long list and 100 times per
batch for the short one. Trace one call separately for peak allocation.
These host results exclude fetching and rendering. The device milestone,
dependencies and remaining hours are unchanged.

Earlier measurements used a different baseline. In ten alternating offline runs
against `d9b0196`, median [focus lookup](../tests/test_list_origin.py) on
10,000 fabricated items fell from 101.6 to 47.3 ms. Peak traced allocations
fell from 2,932,074 to 2,095,494 bytes. The 20-item page took 0.071 ms
versus 0.115 ms. These measurements cover local identity checks after a
refresh, excluding network and rendering.

On 5,000 synthetic aired, unwatched episodes, median [episode focus
lookup](../tests/test_episode_origin.py) fell from 32.2 to 25.6 ms over ten
alternating runs against `33ebf51`. Peak traced allocations fell from
905,048 to 463,168 bytes. Both owner checks still run and every row
must remain eligible for the filter.

## Validation through the first roadmap review

The section links below lead to the detailed tests, prior results and
acceptance criteria. [#301](https://github.com/susanto-dev/homefx/pull/301)
covers stale media progress, [#302](https://github.com/susanto-dev/homefx/pull/302)
covers search cancellation and [#303](https://github.com/susanto-dev/homefx/pull/303)
covers uncertain list changes. [#304](https://github.com/susanto-dev/homefx/pull/304)
checks history records and Home subtitle identity. [#307](https://github.com/susanto-dev/homefx/pull/307)
reduces search allocations. [#308](https://github.com/susanto-dev/homefx/pull/308)
and [#309](https://github.com/susanto-dev/homefx/pull/309) protect recording identity,
resume, Next and personal discovery.
[Pages](https://github.com/susanto-dev/homefx/actions/runs/52701941092)
verified 466 files. There were 112 of 128 retained package slots in use.
The [security run](https://github.com/susanto-dev/homefx/actions/runs/52701941070)
covered 32 tooling dependencies. Private alerts were inaccessible.

## Reopen Continue Watching after a reorder

The [50-item mixed feed](../tests/test_continue_origin_cost.py) uses
two synthetic sessions and one temporary account profile. Move the first
episode to last place by changing its pause timestamp before reopening.
Both opens use 58 simulated reads each. Binding the original selection
and locating it again add zero reads. The viewer returns to the episode
in slot 50. A changed identity on an unselected row during either
ownership check blocks the return.

Compare with 14ea7a8 on the same preloaded views. Alternate old and new
calls, with a positive owner check on return. After 11 warmup pairs,
101 pairs timed with perf_counter_ns gave these host medians.

| Step | Identity builds before → after | Local time before → after |
|---|---:|---:|
| Select | 100 → 50 | 666 → 563 µs |
| Return | 150 → 50 | 1,740 → 1,488 µs |

Each snapshot builds its identity and uniqueness indexes once. After
each guard the reader still compares every typed identity in order.
These savings cover local work only. Network waits and device rendering
remain separate checks.

## Observe a saved completion

Use the [offline completion review](../tests/test_skin_completion.py)
with a manually selected recording and an exact prior local pause. Bind
one reporter before dispatch. Observe AV start and measured play from
zero, excluding time paused. The episode fixture reached 7,000 seconds
of 7,200. Only the simulated scrobble reply retired the 127-second
bookmark. There is no local percentage threshold. A simulated pause
keeps resume available. A lost response blocks replay after restart.

Restart Home before confirming the next episode. Verify that confirmation
alone records nothing. Choose another file explicitly and check the
original card on return. This covers one transition. See the
[successor check](#complete-the-chosen-successor) for the second.
Mid-file resumed completion, live service behavior and device callback
attribution remain open.

## Return from local title details

Keep just the current local result page in the typing session. Select
and Back still check the profile. The catalogue cannot add or replace a
list in place. If a list disappears, recompute the page because a duplicate
title may move or use another name. A new edit, explicit Trakt action or
exit releases the old projection. No query or title is saved to disk.

For the [large Search rehearsal](../tests/test_skin_search_remote.py),
build five lists of 2,000 distinct movies named Night 1 through Night
10000. Search for “night” in Movies. Open details on the first card
and press Back. Time just those two commands with perf_counter_ns,
excluding typing and the jump. Repeat on page 500. Use two batches of
101 fresh searches per version in baseline, new, new, baseline order.

| Page | Median per batch at d4aaa11 | With one active projection |
|---|---:|---:|
| 1 | 0.155 and 0.133 ms | 0.042 and 0.042 ms |
| 500 | 9.29 and 9.08 ms | 0.118 and 0.104 ms |

Select and Back no longer rescan all titles three times. In the same
fixture, opening details again, selecting an explicit local fixture,
stopping and returning to the same card added one local source read,
zero title scans and zero Trakt requests. Hardware rendering and real
controller input are outside these host timings.

## Complete the chosen successor

On [Home episode details](../tests/test_skin_home_episode_actions.py),
choose an aired episode. Refresh details after selection and check the
episode number before asking for sources. One redraw and three keys
produce four local series checks, no saved-list reads and no source
requests. Changing the episode retires its previous progress label.
Back forgets the choice. A corrected Next offer loses its action.

The [two-episode rehearsal](../tests/test_skin_successor_completion.py)
starts with separate pauses on two files. Finish S1E2, reopen Search,
confirm S2E1 and choose another authorized local fixture. Observe from
zero to 6,900 seconds, then deliver the end event and a separate synthetic
scrobble reply. Neither elapsed time nor the end event decides completion.

The original Next offer expires when reporting starts. Only the terminal
review follows its own pending and cleared checkpoint replacements.
Reopen the profile and check both completions independently. On Home,
confirm S2E2 with fresh series evidence. This does not start a recording.

## Open one row among 100 pins

Home checks every pin for withdrawals, including hidden pins. It returns
only the filtered rows on screen and one more header to support Next.
Opening Movies at pin 91 with pin 92 hidden returns 91 and 93, with 94
as the continuation. The [window tests](../tests/test_skin_window.py)
also distinguish a lost selection from a tab with no matching rows.

The [synthetic sampler](../tools/skin_performance.py) opens one row of 20
cards from 100 lists with 10,000 titles. Compare `d646f23` with the bounded
window. Each row below gives warm medians from 101 host timings and five
separate allocation samples per version.

| Pins visible out of 100 | Headers returned | Time in µs | Peak bytes |
|---|---:|---:|---:|
| 100 | 100 → 2 | 67.0 → 63.4 | 4,218 → 3,338 |
| 3 | 3 → 2 | 57.8 → 59.4 | 3,378 → 3,338 |

Both layouts read one title page with six warm profile checks. A cold
restore still reads all 100 headers for Settings, then two for Home,
with eight checks. The sparse run was slightly slower. The repeatable
benefit is the limit on headers, irrespective of how many lists are
visible. These samples exclude Kodi, artwork and network latency.

## Open a match and retry one reader

In [Search matching lists](../tests/test_skin_preview_details.py), Find
lands on the third movie of page 50 among 983 movies. Select opens that
list’s details, even if another list gives the same ID a different
description. Back or a recording stop restores the filtered preview.
Select and Back together required one preview read and nine profile
checks, with no global title scan or source request. A missed Find cannot
open the previous match.

With [retry enabled](../tests/test_skin_source_retry.py), a viewer may
ask Video to recheck one failed group. The first synthetic local,
supplied and cloud reads took 4, 6 and 90 ms. The new supplied read
took 7 ms. Total reader wait was 107 ms, excluding time in the dialogs.
The other groups were read once each. The new menu drops all previous
choices. Back cancels, and a fresh choice is required even for one
result. No external search or automatic retry occurs.

## Choose a visible title without typing

[Pick a title](../tests/test_skin_preview_title_picker.py) from the current
Search list preview. One prompt covers up to ten titles. On a full page
the viewer can reach item 20 with two replies including the range.
That path took one preview read and 13 profile checks, with no Find,
catalogue search or source read. Cancelling retains the Find position
without reading another page. Details still require an explicit Video
action. Back and recording stop restore the chosen preview slot.

When leaving matching lists, [return to local results](../tests/test_skin_list_return.py)
checks the profile and the surviving list count. A stable snapshot can
reuse its page while retiring the old selection. A withdrawal forces a
fresh search because it may change the title, order or visible aliases.
In the 100-list sampler, rename the first list to Title, search for Title,
move one slot right on page 500 and open matching lists. Timing only Back,
two batches of 101 host trials gave medians of 2.58 and 2.83 ms on
`d2033bb` and 0.014 and 0.013 ms with reuse. Neither path contacted Trakt.

## Restart a recording from zero

A [saved landing](../tests/test_skin_completion_landing.py) verifies the
chosen offset using the recording timer. Resuming at 127 seconds earns
no coverage for those seconds. The viewer can rewind to zero and earn
fresh continuous coverage in this session. Rewinding to one second,
skipping ahead or omitting the prefix still leaves the recording
unverified. A confirmed synthetic reply is required to retire the pause.
No elapsed time carries across restarts.

## Share the focused poster

The [featured strip](../tests/test_skin_featured.py) in the Home and
Search rehearsal uses the current remote focus. Set `featured=True` on
`SkinTabs.flush_artwork` to receive the featured title and visible
posters in one guarded pass. Pass `read=None` to show only captions.
A failed swatch keeps its label. Cancellation or access loss discards
the entire strip. A feature never opens details or requests a source.

Queue the visible five slots on entry and after ten Right presses. Flush
in order. Only the last ticket reads swatches, starting with title 11.
The five reads also serve the feature. They take 24 profile probes and
no extra title pages. Text only takes four probes and no swatch reads.

With all 100 fixture lists pinned, median time for 501 settled deliveries
of slots 9–13 was 76.5 µs for swatches alone on `7a3634d`, 82.4 µs
including the featured labels and 21.9 µs for text alone. The roughly
6 µs host cost for labels excludes image decoding and Kodi rendering.
Measure both on a device before accepting the design.

## Review just the rows on Home

In Settings → Display, choose `checked_only` to review staged rows in
Home order. This clears the text and composition filters. Unchecking a
row removes it from the review. Choose `all_pins` to restore the whole
inventory for editing. Apply stages the change and Save persists it.
Back discards the dialog changes.

The [sparse fixture](../tests/test_skin_checked_rows.py) has 100 pins and
five checked rows. The fourth checked row sits on page nine. Reaching it
with eight Next replies, Keep through here and Apply took ten replies.
Checked only, Keep through here and Apply took three. The shorter trip
read headers twice and no previews. Reopening after Save retained all
100 pins with the first four checked in their custom order.

In a [Search list preview](../tests/test_skin_preview_featured.py),
Find or an explicit title choice establishes focus. The last three cards
needed three swatches and 16 profile probes. A single caption with
artwork off needed four probes. Neither display reread a page or repeated
a search. A miss, new query, withdrawal or cancellation drops the feature.

## Return to one Continue detail

After a tagged recording stops, request [just the original detail](../tests/test_widget_continue_details.py)
instead of reopening the entire mixed folder. The caller must check the
returned view before display. A reordered episode and a movie each took
four synthetic reads instead of six for the whole folder. A removed pause
took two and cleared preferences took none. A failed read spends the same
return opportunity, without a second request through the folder.

The [native recording adapter](../tests/test_native_adapter_timing.py)
checks the original timer pair through delivery. A replacement reader
cannot validate a resume even when the file matches. A pause captured
during a seek landing requires a fresh observation. A stop during the
last probe cannot save the unconfirmed position. Live Kodi attribution
still needs separate verification.

## Reorder visible Home rows

In Display, choose `visible_only` before picking a row. First, Last and
position now refer to rows shown on Home. Pick `another` to keep editing
or `all_pins` between selections to return to absolute positions. Apply
stages the combined order. Back cancels the whole review. Save separately.

With [five visible pins among 100](../tests/test_skin_visible_order.py),
move the last visible row first, then move the old first row last. Seven
replies took two header reads and zero title previews. On restart, all
95 hidden pins retained their original positions.

## Page through a mixed list

The [preview](../tests/test_skin_preview_traversal.py) slices unfiltered
and single-kind rows directly. In mixed rows the movie and series filters
share one incremental index. Each visited title costs one additional
reference, up to 10,000 across the snapshot. Withdrawal drops the list’s
index. Profile loss clears every index.

Select a list of 2,000 alternating titles, then move 49 pages right and
49 left with Movies selected. Visiting 50 pages and returning took
1,999 title visits instead of the calculated 99,901 for restarting each
scan. The 396 profile checks remained. In 61 alternating host trials
median time fell from 9.29 to 4.88 ms and p95 from 10.83 to 5.58 ms.
These measurements exclude remote input and rendering.

## Return to a saved movie detail

After a tagged stop on an unpaged saved list, explicitly request
[one movie detail](../tests/test_widget_list_details.py) instead of the
full list. Reversing 2,000 movies still required 23 fixture requests
including 20 list pages to verify membership. The detail route built one
description and one identity instead of 2,000 of each. Median host times
were 105.13 ms for full focus and 57.34 ms for detail in just three
trials each. The stable benefit is less display work. A page-bound
selection still requires the original page.

## Choose a native subtitle range

The [recording adapter](../tests/test_native_compact_tracks.py) accepts
an optional compact manual picker after AV start. For 64 tracks with a
preferred language at 63 and 64, the first prompt focuses the final range
and the second focuses track 63. Selecting track 64 takes two confirmations
and one Down press if the remote honors focus. The adapter reads the
stream list eight times instead of six to recheck it between prompts.
A changed stream cancels the choice even if its displayed label matches.
A verified 25-second resume survived selection while paused and a stop.
No real stream or device was used.

## Choose how much artwork to load

While Display is active, [set a limit](../tests/test_skin_artwork_limit.py)
on synthetic swatch reads per settled strip with `SkinTabs.set_artwork_limit`.
Zero keeps captions alone, one decorates the focused title and the default
allows all visible cards. A miss uses one read. The choice covers Home
and Search for this tab session and changes no saved pin or file.

On the 100-list sampler, move ten titles right and queue five slots
around title 11. Across 501 deliveries per setting, median host time
was 87.7 µs for the full strip, 37.3 µs for focus only and 22.2 µs
for text. The three settings used five, one and zero reads respectively.
All five captions remained and the same title kept focus. Measurements
exclude Kodi rendering, image decoding and network work.

## Keep the selected episode filter

After a tagged stop, [return directly to one episode](../tests/test_widget_episode_details.py)
under its original filter. Episode 500 in a 500-episode season took four
identity checks on the returned detail instead of 2,000 checks across the
folder. Both paths made seven fixture reads and validated the full season.
A completed episode could still appear in All but could no longer return
under the aired and unwatched filter. An unavailable detail does not
trigger a second folder request.

## Show the current source check

The [personal source rehearsal](../tests/test_skin_source_loading.py)
can show which group is about to run and distinguish an explicit retry.
The label contains no title, account or file. Cancelling on the supplied
links notice left the original Search details open, with just the local
reader called. No later reader or picker ran. Cancellation can stop the
next request but cannot interrupt a reader already blocked.

In the combined fixture, four display callbacks each advanced the fake
clock five seconds. Reader waits still totaled 107 ms across three checks
and one supplied retry. That figure excludes 20 seconds of simulated
display work. Measure total user wait separately on hardware.

## Browse a local query

[Repeated page moves](../tests/test_skin_browse_order.py) in multi-list
Search reuse the current order of matching titles. The first jump still
requests just its page. Dense result sets grow in sections as needed.
A later matching alias still respects the title’s first appearance.
Changing text or filter, leaving Search or starting an explicit Trakt
lookup drops the order. No query history is saved.

With 100 lists and 10,000 titles, search All for Title, flush once and
jump from page 481 through 500 and back to 481. Across 21 host timings
per version, median time fell from 116.38 ms to 8.47 ms. Title scans fell
from 40 to three with all 80 profile checks. Five separate allocation
traces showed retained memory rising from 3,756 to 83,880 bytes and
peak memory from 397,026 to 468,962 bytes. The current order holds at
most 10,000 references. Measure device memory separately before rollout.

## Review rows and artwork together

The [Display review](../tests/test_skin_display_budget.py) offers an
artwork limit in the same dialog as row visibility. With 100 pins, keep
through the third visible row, choose text only and apply. Three replies
reduced 99 rows to three. Text mode made zero artwork reads, even
with [five visible cards](../tests/test_skin_artwork_limit.py).
The dialog read headers twice and no previews. Back discarded both edits.
Save retained the three rows. The artwork limit lasted only until restart.

## Open a visible Search result

From the first card of page two, [choose title 20](../tests/test_skin_result_picker.py)
by range and label. Two replies used 11 profile probes. Nineteen Right
presses and Select used 43. Neither scanned local titles again. Dialog
replies exclude navigation inside each prompt. In the Trakt fixture,
one explicit lookup sufficed through a separate local source choice,
recording stop, return to card 20 and Back to the original local search.
A series still requires episode selection.

## Reuse a restored Video page

[Page 100](../tests/test_widget_returned_page.py) reversed after a measured
75-second stop among 2,000 movies. The selected movie moved from the last
slot to the first. Restoring the page took 20 synthetic membership reads.
Displaying it, selecting that movie again, requesting another recording,
landing at 75 seconds and saving at 120 seconds took no further library
reads. Moving to a different page or losing access prevented selection.

## Choose a source for Next

After a separate Next confirmation, [compact source choice](../tests/test_native_compact_sources.py)
showed two ranges and then ten local choices for 20 files. Picking the
last file took two replies and four series reads instead of one reply
and three reads with the full menu. The extra read checks for corrections
before showing the second prompt. Choosing a range alone never dispatched
a file, even when only one file remained in that range.

## Read Settings and choose a Home title

The [static Settings sample](../skin/1080i/Home.xml) compares three
visible rows out of 100 pins with text-only artwork for this session.
Privacy replaces both columns without adding a focus stop. The
[layout checks](../tests/test_skin_home.py) cover bounds and navigation.
Kodi font metrics and readability at TV distance remain untested.

On the [second Home row](../tests/test_skin_home_title_picker.py), moving
from title one to title 20 took two dialog replies and 15 profile checks.
Nineteen Right presses and Select took 47 checks. Both paths revalidated
two previews. Back restored the row and title. Cancelling on a filtered
last page read no previews. Include movement within dialogs when comparing
physical button counts on a device.

## Switch titles after a saved stop

Two recordings held separate pauses of 75 and 143 seconds. Restoring
[Continue or a filtered season](../tests/test_widget_returned_folder.py)
after a reorder took six or seven synthetic reads respectively. Focus
returned to the stopped title. Explicitly choosing another row and
requesting its own recording restored the 143-second pause and checked
the landing without another library read. A changed order after display,
withdrawal or a lost filter match prevented selection.

## Reuse an episode index for saved Next

For a [5,000-episode series](../tests/test_skin_saved_next_index.py),
the mutable reader and the replace-only index each took seven freshness
reads from Home confirmation through a separate local recording choice.
Full series validations fell from 18 to one, including initial publication.
The indexed path still checks the current revision, original episode and
first unwatched successor. An earlier unwatched episode vetoes the offer.
Withdrawal or a correction during the picker blocks dispatch. Only use
the index when changes replace the complete snapshot.

## Choose a title across tabs

The [remote rehearsal](../tests/test_skin_tab_title.py) uses the same
title command on Home, My List and Search. In each case, choosing title
20 took two replies. Home and Search opened details and Back restored
the selected card. My List moved focus within the preview without another
preview read or a pin change. Search needed no new scan. Cancelling in
My List preserved Find and its next match. Changing accounts while
choosing a public reference removed the preview. No physical button has
been assigned. Choosing a title never starts playback.

## Recheck a restored season

For [500 aired, unwatched episodes](../tests/test_widget_returned_season_cost.py),
redrawing and choosing the last row reduced identity checks from 10,000
to 7,000 and series map builds from four to one. Neither path reread
the library. Across 21 alternating trials per version the host median
fell from 44.78 to 39.42 ms. Five separate samples per version put
median peak allocation for redraw alone at 46,184 and 7,083 bytes.
Selection still validates its own origin and rechecks the current order.

## Recheck the native Next offer

After a [tagged recording ended](../tests/test_native_series_index.py),
choosing the twentieth source for the proposed successor took four
series reads. A replace-only reader validated the 5,000 rows once at
publication instead of four times. The reader binds the pair to the ended
attempt. Refreshing even identical rows retires that offer. Corrections
between prompts or withdrawal at dispatch prevented the next recording.
Mutable input still requires a full check with every read.
Across seven host runs, median time including publication dropped
from 40.43 ms to 8.55 ms.

## Narrow a local title search

[Typing Northern Glass](../tests/test_skin_query_refinement.py) with
a flush after every letter on 100 lists and 10,000 fabricated movies
took three catalogue scans instead of 14, with all 28 profile probes.
Across two batches of 41 host runs per version, median time fell from
11.87–12.22 ms to 2.18–2.21 ms. The catalogue was already loaded.
Lighthouse missed in three scans instead of ten. Signal took two
instead of six. A narrower first page can reuse matching titles when
none drops out. A lost match can require another scan for a later alias.
A withdrawal during a profile probe adds two probes for a fresh search.
Editing starts no Trakt request and stores no search history.

## Jump within Display

[Settings page selection](../tests/test_skin_display_pages.py) counts
from one within the current filter. With 100 pins, hiding the final row
took three replies instead of eleven with successive Next actions. Both
routes need a separate Save. The direct route read headers twice and
loaded no previews. Reordering visible rows kept hidden slots intact.
Removal review still visits every checked page in order. Back discards
pending edits. Count button presses inside the dialog on hardware.

## Choose available personal sources

With the [optional early menu](../tests/test_skin_source_ready.py), a
viewer on Home can see local choices after one 4 ms fixture read.
Continuing through supplied links and Cloud took three reads and
100 ms. Both figures exclude prompt time. The default still completes
all checks. Opening the menu early skips later readers without selecting
a source. Skipped groups stay distinct from failed and unconfigured
ones. Only failed configured groups offer retry. Back or withdrawal
prevents dispatch. No unchecked result proves absence.

## Choose from a long show

[Compact episode menus](../tests/test_skin_compact_episodes.py) keep
each prompt to ten rows or fewer. For 50 seasons of 24 episodes, the
default showed 50 seasons then 24 episodes. Compact mode showed 5, 10,
3 and 4 choices with five local reads instead of three. The explicit
Trakt fixture was queried once through selection, separate local source
choice and recording return. A 5,000-episode rehearsal kept five reads
and reduced the largest menu from 25 entries to ten.

## Choose again from a mixed list

Ten [explicit selections](../tests/test_widget_saved_choices.py) from a
2,000-title list validated 2,000 canonical IDs and locators instead of
20,000. Both routes rechecked order and access. Across 21 alternating
trials per version with a no-op guard, median host CPU time including
setup fell from 42.92 to 19.44 ms. No library requests were needed
after loading. Choosing a whole show still requires a separate episode.
Page-bound returns keep the original page.

## Pause during a subtitle dialog

In the [tagged subtitle rehearsal](../tests/test_native_adapter_subtitle_pause.py)
a 100-second episode paused ten seconds in. Three scheduled polls
during the minute-long pause returned busy without reading either
timer. Cancelling the dialog and watching another 85 measured seconds
produced one Next offer. The earlier busy poll had invalidated the
entire observation. Paused time still earns no coverage. A seek,
an untimed pause, a backwards poll or a resume during a timer read
left completion unverified. Actual Kodi callback timing remains open.

## Recheck saved progress on Home and Search

A [saved list read](../tests/test_skin_saved_membership_cost.py) now
builds one ordered identity index for repeated progress checks. On a
fabricated 2,000-item Home view, one Video read, six access checks and
two activity probes remained. Across 25 alternating samples, median
process CPU time fell from 22.12 to 15.42 ms compared with `bf4b40d`.
Median peak traced memory across five cold samples fell from 316,046
to 277,341 bytes. These figures exclude device rendering and network
latency. The index expires with the read.

## Explain a failed Video return

The [return rehearsal](../tests/test_widget_return_notice.py) uses the
original callback tag to explain a spent return once. An interrupted
refresh calls for waiting, an expired claim or disconnect needs account
setup, and a replacement needs a fresh view. Those four cases made
zero fixture requests. A rate limit at the account check stopped after
one request. Opening the explanation never retries the original action.

## Estimate the first Home window in Display

[Settings](../tests/test_skin_display_load.py) now reports how many
title cards appear on opening Home and how many nonempty rows wait
until navigation. The count includes repeated cards across rows.
Filtering the editor alone leaves the estimate unchanged. With 99
checked pins including empty lists, Home opened with three cards in
two rows and 72 more rows on demand. Keeping only series-only lists
changed that to two cards and 23 later rows. Save and reopen confirmed
the two cards. The dialog used two header reads and zero previews,
with no extra prompt. This measures local work, not startup time.

## Return from explicit Trakt search

The keyboard retains one local page while the explicit fixture results
are open. Back checks access and the catalogue revision. If nothing
has changed, it restores the page without scanning local titles again.
A withdrawal still requires a fresh projection. No query goes online.

| Back and Up | Before | After | Restored focus |
|---|---:|---:|---|
| [Search through Video](../tests/test_benchmark_skin_journey.py) | 0.156 ms | 0.084 ms | Local result two after fixture result nine on page two |
| [Deep local page](../tests/test_skin_search_remote.py) | 3.194 ms | 0.032 ms | Second card on page 500 |

Each figure is the median of three alternating runs of 31 synthetic
visits per revision against `3a5636a`. The first workload uses
`python3 -m tools.benchmark_skin_journey`. The second uses five
2,000-movie lists matching a single query and 2,000 fixture results.
The first workload went from one local scan to zero during Back and
Up. Both exclude device input, rendering and network latency.

## Resume from a saved result

[Home and Search](../tests/test_skin_saved_startup_cost.py) check the
recording and account once after reading the two halves of a resume
choice. Confirmation retains its own check. Across 17 alternating
samples with 2,000 fabricated entries, a 127-second local stop and a
40-second Trakt stop, median Home decision CPU time fell from 56.01
to 47.60 ms. Through landing, activity probes fell from 17 to 14.
The decision still reads the list twice and landing once. Back uses
one list read and five activity probes, with no landing.

## Wait for a captured pause

[Two delayed pauses](../tests/test_native_adapter_waiting_pause.py)
interrupted a 100-second episode for 120 seconds. Six intervening
polls read no position. After both tagged callbacks arrived, 95
measured seconds of play led to one Next offer. An undelivered pause
alone cannot confirm a stop or add time. Disordered polls and an
ambiguous queue still prevent completion credit.

## Decorate a My List preview

After Find or an explicit title choice, [My List](../tests/test_skin_list_artwork.py)
can use the same Display allowance as Home and Search. Focus alone
reads no artwork. Only the latest queued view may spend its allowance.
On page two, a five-card strip with three remaining captions and a
limit of two read the focused series first and a movie second. Both
had ID 21. The pass used 12 profile probes and no further Find scans
or preview reads. Captions alone used four probes and zero swatches.
These are synthetic colors. Device decoding and artwork rights remain open.

## Change titles on the restored page

In the [page 100 rehearsal](../tests/test_widget_browse_returned_page.py),
the stopped movie moved from slot 20 to slot one among 2,000 titles.
Refreshing took 20 membership reads. Explicit browsing could then
choose a show with the same numeric ID, return to the original movie
with its 75-second stop or resume another movie at 143 seconds. Those
choices added no membership reads. The default still restores only the
original movie. Losing that movie from the page cancels the return.

## Recheck Next after confirmation

[Home and Search](../tests/test_skin_next_recheck.py) show the viewer
one confirmation panel. Later checks before the recording still
read the series and verify the same episode pair. With 5,000 mutable
episodes the path kept seven fresh reads and 18 full series
comparisons while reducing panel builds from seven to one. A later
callback cannot restore a previously invalid series to gain approval. A new earlier gap during the final check
blocked the source reader and the recording. The indexed version
still depends on the reader replacing the index after each change.

## Preview the first local Search match

The [static Search layout](../tests/test_skin_home.py) keeps the query
above the first local match. Switching to Series replaces the movie
with the episode, remaining time and synopsis shown on Home. The
separate Trakt explanation stays visible. The XML has no actions or
readers and still has 17 focus stops across four tabs.

Against `9dbd123`, controls rose from 81 to 87. Across 501 alternating
in-memory ElementTree parses per revision on CPython 3.12, median CPU
time rose from 0.561 to 0.597 ms. Median traced peak over five parses
with garbage collection before each rose from 243,519 to 258,035 bytes.
These costs exclude drawing and font metrics. Check that both lines
beside the filters fit on Kodi before accepting the layout.

## Finish the remaining personal checks

[Finish checking](../tests/test_skin_source_finish.py) lets a viewer
who opened available results early check the remaining groups without
closing the picker. In the 40-choice rehearsal, the first local choice
was available at 4 ms. Finishing used three fixture reads and 100 ms
total reader time. Back and reopen took four reads and 104 ms. Both
exclude viewer time and still require choosing the final source.
A failed reader stays failed until explicitly retried. A restricted
scope cannot expand and no external search starts.

## Refresh and open Home

With 100 lists and a saved hidden pin in slot two, [refresh](../tests/test_skin_refresh_cost.py)
derived two storage keys instead of 200. It checked every creator and
privacy flag. Reopening restored the renamed hidden pin without saving
pending edits. Missing keys may require a full scan. Across 64 alternating
trials against ff71dbb, median CPU with the first five pins saved fell
from 1.525 to 0.912 ms. With all pins it fell from 1.608 to 1.254 ms.

On [page 100](../tests/test_skin_home_card_cost.py), open the last show,
choose S2E3, a local file and subtitles. Label formatting fell from 1,386
calls to 63 with 454 profile checks, seven series reads and one file read.
Median CPU fell from 30.62 to 9.30 ms across 16 alternating pairs with
long Unicode labels. Stop restored all 20 cards and both header fields.
Device timing remains open.
