# Offline catalogue and local search workload

From the repository root, run the benchmark and its tests with Python 3.11 or 3.12.

```sh
python3 tools/benchmark_catalogue.py
python3 tools/run_tests.py --pattern test_catalogue_benchmark.py
```

The benchmark uses Development Video's dispatcher, directory renderer and search
dialogs with simulated Kodi controls, a temporary profile and fabricated GET
responses. Each open uses a fresh session and library against the same saved
choices. Setup and the initial catalogue folder picker are outside the counts.

Two 101-entry lists share 41 titles. Adjacent movies and shows have the same
numeric ID to check that both survive the merge. The local search uses different
capitalization and literal punctuation. Its 81 matches span five dialog pages.

| Sample | Expected rows |
|---|---:|
| All titles, first open and reopen | 161 |
| Shared titles | 41 |
| First and last catalogue pages (1 and 9) | 20 and 1 |
| Local search, first open and reopen | 81 |
| Final list page unavailable, directory and search | 0 each |
| Explicit retry after recovery, directory and search | 161 and 81 |

The JSON contains aggregate counts only. `rows` counts media tiles without
navigation folders, matching titles across the search dialogs or current titles
shown in a detail dialog. Each sample
makes seven simulated GET attempts (`gets`). Four are list item reads
(`item_reads`), two per list. The other three fetch account settings and the
personal and liked list indexes. The benchmark checks all request paths and
parameters against those expected reads. A history request, remote search or
extra query parameter fails the check. Failure samples interrupt the second
page of the second list. The failed attempt counts toward the seven GETs.

Direct catalogue pages still require complete list reads. Moving through the
loaded search dialogs makes no additional requests. These counts apply to the
fabricated inputs. Live service latency, skin navigation and restart behavior
remain [TV checks](testing-on-tv.md).

## Movie releases and show premieres

The [catalogue date rows](selected-catalogue.md#browse-by-date-01730) use
the same two lists with synthetic dates added. For each paired ID, the movie
arrives at midnight UTC and the show premieres at noon. At 06:00 UTC on
January 1, 2026, movie 40 has been released while show 40 is still upcoming.
Three undated titles stay out of all four rows.

| Saved row | First open, reopen and retry | At midnight UTC on January 2 |
|---|---:|---:|
| Released movies | 40 | 41 |
| Released shows | 39 | 40 |
| Upcoming movies | 39 | 38 |
| Upcoming shows | 40 | 39 |

The benchmark checks every tile's type, ID and chronological position.
When the last list page fails, each row returns zero tiles. Each fresh retry
restores the same ordered results. The first upcoming movie and show each
appear in both lists. Opening either saved detail before midnight confirms
both memberships and unknown watch status. When the clock advances to
January 2, both links become unavailable. The movie enters Released exactly
at midnight and the show premiered the previous noon. Each detail check
and row refresh still makes seven GET attempts without reading history.

## Five large lists and a shared cooldown

Run `python3 tools/benchmark_catalogue_limits.py` to exercise the manual
catalogue timer offline. Four personal lists and one liked list have 2,000
entries each. Even when the liked list shares 1,000 titles with the first
list, the timer reads all 20 pages of each list. Account settings and the
two list indexes add three GETs. Setup and list selection are excluded.

| List contents | Distinct titles | Shared | Only in one list | GETs |
|---|---:|---:|---:|---:|
| No overlap | 10,000 | 0 | 10,000 | 103 |
| 1,000 titles shared | 9,000 | 1,000 | 8,000 | 103 |

Run `python3 tools/benchmark_catalogue_limits.py --selected-list` to pick
the fifth list with all five still saved. This takes 23 GETs
compared with 103 for the catalogue. Three fetch account settings and list
indexes. The other 20 fetch only the liked list's pages. The report shows
1,000 movies, 1,000 shows and no skipped entries. A long pause in the picker
can cause another index lookup even though the timer excludes the pause.

The simulated clock advances 0.25 seconds per GET. The single-list picker
adds a 15-second pause outside the measurement. The benchmark checks the
displayed times against this clock. These are synthetic checks only.

| Timer | Initial lookup | Content load | Total |
|---|---:|---:|---:|
| One selected list | 0.75 s | 5.00 s | 5.75 s |
| All five lists | 0.25 s | 25.50 s | 25.75 s |

The benchmark checks the on-screen date counts separately from the JSON
output. At midnight UTC on January 1, 2026, the 10,000-title sample has
2,500 released movies and 3,000 premiered shows. A show starting one second
later still counts as upcoming. The full read stays at 103 GETs. On the
single list, 500 movies have been released and 600 shows have premiered.
Another 300 movies and 100 shows are upcoming. The remaining 200 movies
and 300 shows have unknown dates.

A simulated HTTP 429 on the final page shows **Content load failed** and
suppresses the title counts after 103 GETs. An immediate attempt in the
same profile shows **Initial lookup failed** and makes zero requests.
Both samples report `null` for title counts, so neither means an empty list.
At the end of the simulated 60-second wait, an explicit retry starts over
and recovers all 9,000 titles in 103 GETs.

Widgets in the same profile [share the cooldown](widget-load.md). The
60 seconds come from the simulated `Retry-After` header. HomeFX assumes
no fixed Trakt quota. These counts cannot predict TV load times.

## Memory while filtering saved titles

HomeFX compares normalized metadata for **every** title, including titles
outside the requested page or filter. Conflicting dates, artwork IDs, overviews
or ratings still stop the catalogue. Only visible titles need display rows.
Looking up a title's containing lists checks membership without building any
title display rows. The [catalogue tests](../tests/test_catalogue.py) cover
these cases and verify that duplicate titles retain their list counts.

A Python 3.12.14 sample used the five distinct 2,000-entry lists from the
[limits benchmark](../tools/benchmark_catalogue_limits.py), with the clock
fixed at midnight UTC on January 1, 2026. The table compares peak Python
allocations in decimal MB measured with `tracemalloc` before and after
delaying display rows until after filtering and paging.

| Library call | Returned titles | Before | After |
|---|---:|---:|---:|
| All titles, page 500 | 20 | 6.34 | 3.93 |
| Local search for `title 9999` | 1 | 5.14 | 2.71 |
| Upcoming shows | 500 | 5.17 | 2.75 |
| All titles, unpaged | 10,000 | 9.37 | 9.35 |
| Local search for `title` | 10,000 | 6.34 | 5.77 |

The [synthetic session](../tests/test_catalogue.py) had already prepared the
responses and loaded the account. Each call read the list index and all five
lists with caching disabled. This measures library work only. Transport, Kodi
rendering and TV memory use are outside the sample.

### Finding the lists that contain a title

A separate measurement on the same five prepared lists opened the last
title on page 500 of **All**. Resolving its one containing folder
took **2.66 MB** of peak Python allocations, down from **4.86 MB** with
separate indexes for counts, first sources and containing lists. Opening
the full 10,000-title directory in this run took 9.06 MB, down from 9.35 MB.

Titles in the same set of lists now share one ordered sequence of list keys.
The folder lookup keeps just the eligible identities while checking private
references. It still reads all five lists and checks the saved selection.
The [membership test](../tests/test_catalogue.py) checks every nonempty
combination of five lists in a custom order, including the first source,
folder positions and counts.

## Trakt title search and related movies

The [client boundary test](../tests/test_trakt_client.py) uses 100 fabricated
pages of 100 movies each, with the client limits explicitly raised for this
test. Both reads preserve the original order and response fields. A duplicate
of the first ID, a zero-width joiner in a title or a Boolean year in the final
entry rejects the whole result.

The client validates every title without building a second set of display
rows. In a Python 3.12 offline sample with responses prepared before starting
`tracemalloc`, peak allocations during one client call fell from about
3.41 MB to 0.74 MB for each path. This measures Python allocations during
validation and page collection only. The library still projects display rows
when requested. The sample excludes transport, Kodi rendering and the local
saved-list search below.

## Local search by date

Run `python3 tools/benchmark_catalogue_limits.py --date-search` to search
the same five synthetic lists without overlap. The query matches all
10,000 titles. The [local search dialog](selected-catalogue.md#search-with-the-keyboard)
loads them in 103 GETs. Switching groups and jumping to the final page in
each group adds no requests.

| Filter | Matches | Last page |
|---|---:|---:|
| Released — newest first | 5,500 | 275 |
| Upcoming — soonest first | 2,000 | 100 |
| Date unknown | 2,500 | 125 |
| Upcoming movies | 1,500 | 75 |
| Upcoming shows | 500 | 25 |
| Released movies | 2,500 | 125 |
| Released shows | 3,000 | 150 |

The last four rows narrow the first two groups. They count the same
titles again. Each pair appears only when that group has both kinds.

The workload checks the request paths and empty bodies, scans the temporary
profile for the query and reports counts only. No history is read. The first
Upcoming page shows premieres one second after midnight UTC. The last shows
movies released the next day. Actual device timing and focus need a TV check.

## Keep Find after details

In [Search](../tests/test_skin_search_picker_return.py), use the compact
picker to confirm the current Find hit. After details or a recording,
Find Next still uses the same query. Choosing a different slot clears it.
In a 2,000-title fixture with one explicit lookup, reaching the third hit
from the second took one action and four profile checks. Re-entering
the query and advancing twice took three actions and twelve checks.

## Return to a long season

After a [tagged Stop](../tests/test_widget_episode_return_index.py), a
reopened season can reuse its validated order for the folder handoff.
A changed guard, order, identity or eligibility cancels the return.
Episode three regained slot 4,998 in a descending 5,000-row fixture.
Full indexes fell from two to one with the same seven simulated reads.
Median CPU time for the handoff with the expanded result already built
fell from 62.94 to 49.33 ms over seven trials per version after warmup.
Measure actual restart and redraw time separately on TV.

## Search one saved list

Run `python3 tools/benchmark_catalogue_limits.py --list-search` with the
same five synthetic lists and mixed-case query. The
[single-list search](selected-catalogue.md#search-one-saved-list) makes
three GETs for the account and list indexes before the picker opens.
Choosing the fifth list (liked) adds 20 item pages for a total of 23 GETs,
compared with 103 for the combined search. All 2,000 titles match.
Jumping to page 100 adds no requests. The workload checks the exact reads
and scans the temporary profile for the query, as in the combined search.

## Repeating a search

[Full-limit scenarios](../tests/test_catalogue_search_journey.py) start with
a miss, search again, jump to the final page, cancel a replacement and
narrow the query to one title. Opening its details keeps the totals at
103 combined GETs or 23 for a single list.

The picker retains display fields for nonmatches until it closes.
In one synthetic Python allocation trace with a single match among
10,000 titles, retained memory at the first picker rose from 5.96 to
8.39 MiB and peak memory from 10.74 to 11.88 MiB. With all titles
matching, the peak rose from 12.19 to 12.56 MiB. The 2,000-title
single-list peak with one match stayed at 3.32 MiB. Check actual TV
memory and time to first display separately. No persistent query cache
is created.

## Find a saved list by name

Run `python3 tools/benchmark_catalogue_limits.py --find-list`. The fixture
saves 99 personal lists and one liked list. After a miss, **Change search** with a mixed-case query matches all
100 names. Choosing **List 100** and **Browse titles (20 per page)** gives
Kodi the same page-one link as the ordinary saved list picker.

The [finder](widgets.md#find-a-saved-list-by-name) makes three GETs in this
fixture, one for the account and one for each list index. The workload checks
the exact requests, scans the temporary profile for the query and stops when
Kodi receives the link. Setup, the reference picker and loading titles in
the destination folder are outside the count.

## Recover a saved folder

Run `python3 -m tools.benchmark_widget_recovery` with the build dependencies.
Each invocation uses a fresh Video runtime on one temporary profile. A
synthetic HTTP 429 on page two hides all 100 earlier titles. The failed
folder has an unknown total. Only a successful empty read shows no entries.

| Step | Simulated GETs | Visible titles |
|---|---:|---:|
| First open | 5 | 101 |
| Limit on second page | 5 | None shown |
| Browse during wait | 0 | None shown |
| Widget with one second left | 0 | None shown |
| First open at expiry | 5 | 101 |
| Reopen | 5 | 101 |
| Empty control | 4 | 0 |

The three local status dialogs show 17 seconds, one second and no active
wait without making a request. Compare `directory_ns` across invocations.
This measures local execution through directory completion. The virtual
wait advances separately. Device rendering and network time are excluded.

## Optional timing check on the TV

Use the **HomeFX Development Video** main menu with your existing Trakt connection
and saved lists. First [time the row on Home](testing-on-tv.md#development-video-on-kodi-212).
If it works but feels slow, choose the check that matches the row. Both checks
can refresh credentials and fetch multiple pages. Neither reads watch history,
starts login or saves measurements.

On newer builds, record the two stages alongside the total. The split
depends on which timer you chose.

| Timer | Initial lookup | Content load |
|---|---|---|
| One selected list | Set up the account and fetch the list names for the picker | Read the chosen list, including any refresh of the list names |
| All selected lists | Set up the account and locate the catalogue | Check the list names, read each list and combine the titles |

If a stage fails, note its name and the message. No partial result is shown.
For a limit, stop and [check the shared wait](widgets.md#check-the-local-connection).
If a selection changed or became unavailable, [check the saved lists](widgets.md#check-which-lists-the-row-uses)
before replacing any choices. Keep the row and login in place.

### One selected list

**Need the list number?** On newer builds, open **Choose personal or liked
lists** first. Find your list under **Personal** or **Liked** and note its
saved number. For example, **List 2 — Liked — Name** means choose **List 2**
in the timer, wherever that entry appears in the chooser. Cancel without
saving. This adds a Trakt lookup before the timer's own requests.

1. Choose **Time one selected list (reads Trakt)**. Decline to leave the
   profile unopened. Confirm to check the account and fetch the list indexes.
2. Pick **List 1**, **List 2** and so on by position in your saved selection.
   With one list, choose **List 1**. The timer supports up to 100 saved
   lists. If unsure, press Back before fetching titles.
   Only the chosen list supplies titles to the timer. Cancel during loading
   to discard the measurement.
3. **List load** includes the account and list lookup and the full read of
   that list. It excludes time choosing the list and drawing the skin. Check
   the movie, show and skipped counts. On newer builds, compare releases
   and premieres with the dates you expect in UTC. Unknown dates count
   separately. Zero supported titles with skipped entries means the list
   contained items HomeFX could not display.

If the read fails, keep the row and [check local status](testing-on-tv.md#if-several-rows-open-together).
If Trakt asks you to wait, stop both checks. To repeat later, confirm again
and pick the same list. Recheck the position if your selection changed.

### All selected lists

Choose **Time one catalogue load (reads Trakt lists)** for a combined row.

1. After restarting Kodi, choose the timing action. Confirm only if you want
   HomeFX to fetch your selected lists from Trakt. Declining leaves the profile
   unopened. The action never starts login. You can cancel while loading.
2. Record the first elapsed time and outcome privately. A successful read shows
   distinct titles, movie and show counts and skipped unsupported entries.
   Empty results have a separate message. Stop on failure and keep the fixed message.
3. A repeat reads all pages again. For large lists, start with one sample.
   If you need a comparison, let other rows finish and keep the selection
   unchanged. Each run needs separate confirmation. HomeFX saves no timing results.
   If you see **Service or account limit reached**, stop and try later.
   The message covers [both 420 and 429](trakt-outcomes.md). Use
   [Local connection status](widgets.md#check-the-local-connection) to
   check for a recorded 429 wait without loading more titles. A 420
   account limit can apply even when no local wait is active.
4. Check normal browsing separately under **Titles across selected lists →
   All**. On earlier builds start in **Widget folders**. Measure time until
   the row appears in the skin and you can move focus. Keep existing widgets
   and login in place.

The [new Development Video ZIP](install.md#development-zip-updates) also
splits distinct titles into **Shared (2+ lists)** and **Only in one list**.
A title in three selected lists counts once under Shared. In the two-list
example at the top, 41 shared plus 120 in just one list gives 161 distinct titles.
Both counts come from the same confirmed read, with no extra requests.

Use the **Movies** and **Shows** lines to
[choose a date folder](selected-catalogue.md#separate-movies-and-shows-01740).
For example, if Shows has upcoming titles, **Upcoming show premieres —
soonest first** lists future series debuts. Dates use UTC. Unknown dates
count separately for each kind. Older reports may omit these counts.
Opening a folder reads the lists again, so results can change.

The timer starts before account setup for this read and stops once the library
has checked the complete catalogue against the account and selection. One run
can make several requests for settings, list indexes and list contents, including
multiple pages. It may refresh existing credentials. It reads no watch history.
The same [catalogue limits](selected-catalogue.md) apply, up to five lists and
10,000 distinct titles.

The elapsed seconds exclude menu navigation, confirmation, result display,
directory submission and skin drawing. Other widgets can run before the first
sample or compete for network time. A repeat can be faster or slower. Share only
the outcome, first and repeat times, and aggregate counts if comfortable. Keep
titles, list names, credentials, profile paths, screenshots and logs private.

## Redraw the current result

In [My List](../tests/test_skin_reference_artwork_cost.py), open a
fabricated public list reference and focus film 11. A 20-poster pass
checked the heading once instead of 42 times. All 84 profile checks
remained. Cancelling after the first swatch stopped further reads.
Withdrawing the list during the last read discarded the entire strip.
Across 501 alternating trials against 399c7dc, median CPU for 20 swatches
fell from 408 to 214 microseconds. At five swatches it fell from 79 to
45 microseconds. Setup was excluded.

In [Search](../tests/test_skin_search_response_labels.py), explicitly
request a fabricated Trakt result and find the last movie on page 100.
Open details, resume the saved title, then stop the recording player.
The same card regains focus. Only the current page can reuse its labels.
Back to local results discards them. The lookup ran once.

After the last page appeared, repeat title formatting calls fell from
125 to zero through Resume and return. Across 12 alternating pairs, five Select and Back cycles with
long labels took a median 0.47 ms instead of 6.45 ms. The full saved
journey improved less, from 69.36 to 68.42 ms including local storage.
These synthetic measurements exclude TV rendering and network delays.

## Return to an alias

In [local Search](../tests/test_skin_alias_order.py), a title can first appear
under a different name. When finding its matching name requires reading
the entire catalogue, keep that order for the current search. A partial
scan still needs more work beyond its last result.

On 100 lists with 10,000 entries, start on page three. Switch filters six
times, cancel each page picker, then find the alias from the last list.
The first movie kept its place on page one. Repeat scans fell from three
to zero and profile checks from 54 to 52. Median CPU time fell from
11.58 to 2.21 ms over seven synthetic trials after one warmup.
Check focus and elapsed time separately on TV.

## Correct a short episode group

In [Home and Search](../tests/test_skin_episode_short_range.py), a wrong
range can end at a single episode. Switch once to the preceding menu's
other group without reopening the show. This uses the same correction
as switching seasons. Confirm the episode before requesting sources.

For 1,001 matches among 2,002 episodes, moving from S2E2001 to S2E1999
took five replies and six series reads. Back and reopen took six and
seven. Stop restored the original Search result with one explicit lookup.
