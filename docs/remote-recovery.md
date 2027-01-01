# Recover a position with the remote

These [roadmap checks](progress.md#sprint-evidence) use fabricated data.

## Refine Display and correct a track

In [Display](../tests/test_skin_display_filter_work.py), clear the checks,
choose Mixed and filter by Guest. Show the matches. Repeat for movies
only, then switch the text to viewer and show matching series. Clear
the text and return to Mixed before Apply. The same 38 pins remained
in Home order. Grouping the 100 pins once cut classifications from 700
to 100 across 12 replies. Both runs made 16 profile checks, read two
sets of headers and opened no previews. Text alone needs no grouping.
Across 101 alternating pairs after two warmups, median host CPU time
for the dialog fell from 0.627 to 0.518 ms. Across 500 seeded journeys,
all 12,000 screens and staged choices matched the earlier version.

On a [local recording](../tests/test_skin_track_snapshot.py), open the
first range, switch to the last and choose track 64. The skin checked
the unchanged tuple once instead of 33 times. All six player reads
remained. Stop returned to the same card. Changing a hidden entry in
a mutable list cancelled the correction. If the list grows beyond 64,
manual selection closes the startup Resume window even if the list
later shrinks.

## Keep an interrupted removal pending

During [saved list recovery](../tests/test_widget_readback_withdrawal.py),
unpinning the list during the ownership check saved one item read.
Unpinning after the last page left the removal pending. Selecting
the list again confirmed the result without repeating the change.
Switching accounts after settings skipped one Watchlist read and,
in a separate rehearsal, one history read. A successful check still used four fixture
requests. Checking the pin before and after each widget poll raised
local preference reads from five to nine during manual recovery.

## Measurement limits

A reply is a dialog choice. Keyboard presses, Kodi rendering and storage
on a TV still need separate measurements.

## Retry on a source page

In the [Home recording menu](../tests/test_skin_source_page_retry.py),
open a page of local files after the supplied links check fails.
With compact menus, failed group retries and `retry_on_page` enabled,
choose Retry supplied links. Select the new link explicitly. Compared
with Back and reopening all groups, replies fell from four to three,
reads from six to four and simulated reader wait from 201 to 107 ms.
The original choices expire. A second failure ends the retry.

In Search, change range before retrying. Finish checking covers skipped
groups. Retry covers only the selected failed group. Back on the fresh
menu records nothing. Page retries default off.

## Recheck the same series for Next

In [saved Video](../tests/test_widget_next_shared_series.py), offer and
confirm the next episode in a 5,000-row series. When the same snapshot
returns with unchanged fields, Video verifies the episode relationship
once instead of three times. Each of three reads still supplies its own
copy for native validation. All 15 revision checks remain. Correcting
the successor ID on the second read stops the file picker.

Across 32 alternating offline runs, median CPU time for the offer and
choice fell from 177.09 to 163.93 ms. Peak traced memory stayed at
3.93 MB across three pairs. The viewer still confirms Next and chooses
a file.

## Return to filtered pins

In [Display](../tests/test_skin_display_filter_return.py), filter 100 pins
by “Queue 1” and movies only. Go to page two, review checked pins and
hide the first pin. Return to the filter and hide pin 10. Save and
reopen. Pins 1, 10 and the previously hidden 99 stay hidden.

| Work | Re-enter the filters | Return to the filter |
|---|---:|---:|
| Dialog replies including Apply | 10 | 8 |
| Profile checks | 14 | 12 |
| List previews | 0 | 0 |

The return restores page two and shows 11 of 12 matching pins checked
before the second edit. All pins, a new filter or closing the dialog
clears the return. Losing a hidden pin stops the review before redisplay.

## Format four visible rows

In the [Home window](../tests/test_skin_home_window_labels.py), pin
100 lists of 100 movies. Show rows 97–100 with 20 titles each.
The window reads only those four previews and checks the profile 12
times. Distinct movies that display the same text retain separate IDs.
A final account change discards the window.

Replacing three special characters directly reduced median CPU time
for a window with mixed Unicode and Kodi labels from 385 to 104 µs.
Short English labels took 92 µs instead of 167 µs. These are 31
alternating pairs of 20 calls per version on a development host.
They exclude Kodi rendering, artwork and device storage.

## Filter an open subtitle page

In [saved Video](../tests/test_track_page_language.py), open the first
ten tracks, switch to the last page and filter by Indonesian (`id`).
Compare streams 1 and 64 and select 64. This took six stream reads
instead of eight for Back and reopening with a language filter.
The local, supplied and cloud fixtures kept the original stream numbers.
Changing an unseen stream or withdrawing access stopped the dialog.

On Home and Search, pause at 125 seconds and narrow three tracks to one.
The viewer still selects the track. Back leaves it unchanged. Narrowing
does not restore a spent range correction or accept another language
filter. The recording stays paused.

## Correct a season range

In [saved Video](../tests/test_widget_episode_parent_range.py), find
“chapter” among 5,000 matches. After choosing the wrong hundred,
switch to the last hundred and select episode 10,000. Compared with
Back and reopening the picker, this took five replies instead of seven
and 5,000 title comparisons instead of 10,000. The season order and
parent focus stayed fixed with zero service calls. The correction uses
the one available switch. Even a single remaining episode needs a choice.

## Interrupt a Resume decision

In the [recording adapter](../tests/test_native_resume_interruption.py),
choose Start over on a 100-second episode. Capture an invalid start,
pause or resume timestamp during the prompt, before the landing or
inside the position read. Follow with a sample at 95 seconds and End.

Across those nine combinations, test a boolean, negative integer,
fraction and string. Before the fix, all 36 cases incorrectly reported
watched and offered Next. All 36 now finish unverified with no report
or Next prompt. Confirming a landing can release the Resume hold only
if observations stayed continuous.

## Restore a list-only match

[Search for Queue](../tests/test_skin_search_list_only.py) among 100
matching lists where every movie title starts with Film. Visit Queue 100,
open its preview and press Back twice. Reopening matching lists restores
Queue 100 instead of Queue 1. This saves two Jump replies and reduces
profile checks from eight to two. No preview opens until Select and no Trakt lookup runs.

Remove Queue 55 and the same list moves to the ninth slot on page ten.
Remove Queue 100 and Search reports a lost selection. Select cannot
open a neighbour. Typing the query again starts a new search.

## Keep the surviving show in Search

Open [Show 9982](../tests/test_skin_typing_withdrawal.py) in typed
Search on page 500 of 10,000 shows. Withdraw the list holding the
first result. Back now finds the same show in slot one instead of two.
Reopen it, select S2E3, choose a local source and stop the recording
player. Focus returns to that same card.

Against ff71dbb, catalogue scans fell from 54 to one. Removing the
53 redundant lookups removed 106 profile probes, leaving 132. Each
card access still checks the profile twice. Both runs read the series
eight times and the local source once. Median process CPU including
setup fell from 197.91 to 27.42 ms across 12 alternating pairs.
Another withdrawal requires a fresh lookup. Editing during the lookup
prevents the previous results from replacing the new query.

## Retry one timed-out source

In [saved Video](../tests/test_widget_source_retry.py), the compact fixture
menu can offer a single retry for a measured personal reader timeout.
Enable `compact=True` and `retry_failed=True`. Choose `('retry', index)`
from the first menu's zero-based retry list. This discards the old choices
and checks only that group. Make a fresh selection or press Back.
The action never retries a handoff or starts playback.

After a supplied link timed out, Back and reopen took six reads and
200 ms of fixture time. A scoped retry took four reads and 107 ms across
both passes, excluding dialog time. Stop restored the movie once after
reordering. Check focus and wait labels on TV before acceptance.

## Change focus on one poster strip

With stable color reuse enabled, [new Find queries and My List title picks](../tests/test_skin_refocus_artwork.py)
can move within the same row and page without reading the same colors again.
Moving through cards 1, 5, 2, 4 and 1 on a five-card strip used five color
reads instead of 25. Both paths made 30 cancellation checks. A missed Find,
a cancelled picker, a page change or loss of access prevents further reuse.
Compare visual focus and redraw time separately on TV.

## Skip unmatched titles

With a stable palette and `reuse_adjacent=True`, [Find Next and Previous](../tests/test_skin_sparse_find_artwork.py)
can reuse overlapping poster slots even when the next match is several
cards away. From Night 1, skip to Night 10 and return. With 12 visible
posters the three displays used 12 swatch reads instead of 36. All 39
cancellation checks remained. This held for Home, My List, local Search
and explicit Trakt results. A different row or page starts fresh.

## Move between distant matches

In [My List](../tests/test_skin_list_find_reversal.py), Find the only two
matching movies at positions 1 and 2,000. From the second hit, alternate
Previous and Next ten times each. Reversing a step reuses the two positions
of the previous hit in the full and filtered lists. Each move still checks
access and opens the destination page. A new query discards the shortcut.

| Ten round trips | Before | With reuse |
|---|---:|---:|
| Scans between hits | 20 | 0 |
| Destination page reads | 20 | 20 |
| Profile checks | 120 | 120 |

## Jump inside the matching episodes

Find “chapter” in [saved Video](../tests/test_widget_episode_jump.py).
Of 5,000 matches, the last is episode 10,000. Enter its number at the
range menu and confirm the named episode. This took two replies and
four season checks instead of four replies and six checks. Neither path
requested another library read or moved the parent focus.

A number can also correct an exact entry once. After stopping at episode
500, change 30 to 3 and confirm 3. The folder stays focused on 500.
A miss, a title outside the filter, Back or a second correction ends
the choice. Source and Resume still require separate decisions.

## Finish from a source page

For an early compact menu in [Home or Search](../tests/test_skin_source_page_finish.py),
pass `finish_on_page=True` with a ready prompt to offer Finish checking
inside a range. This also works after correcting the range. It reads
only the skipped groups and requires a new choice in the combined menu.
Back still cancels. Without the option, Finish stays on the first menu.

Reaching the last supplied link after inspecting local files took four
dialog replies either way. Keeping the local result cut group reads from
four to three and scripted reader time from 104 to 100 ms. Only a recording
player and synthetic readers were used.

## Correct a filtered pin before moving it

In [Settings order](../tests/test_skin_order_reselect.py), show visible
pins, filter by creator and go to page five of 49 matches. Pick pin 98
and immediately choose Another. The same page returns, so you can pick
84 and move it first without retyping. After navigating to a destination,
moving a pin or using Undo, Another keeps the newer position instead.

| Across 100 pins, one hidden | Repeat the filter and page | Return directly |
|---|---:|---:|
| Replies through Apply | 10 | 8 |
| Profile checks | 14 | 12 |
| Header reads | 2 | 2 |
| Title previews | 0 | 0 |

Both routes kept the hidden pin in place. Only Save persisted the change.
Withdrawing the hidden pin during Another prevented redisplay. On TV,
check the restored page, cancellation and focus after Save.

## Stop reading after a changed Resume choice

On [saved Video restart](../tests/test_widget_restart_changed_view.py),
the viewer chooses Resume or Start over for one edition and one set of
progress observations. Stop as soon as either changes. A later read cannot
restore the earlier consent.

| Change | Synthetic activity reads | Saved stop reads |
|---|---:|---:|
| Edition during Start over | 3 → 2 | 3 → 2 |
| Corrected pause after the prompt | 3 → 3 | 3 → 2 |
| Duration before checking the landing | 5 → 4 | 5 → 4 |
| Older completion before the landing | 5 → 5 | 5 → 4 |

Reopening after the correction allows a fresh choice. The recording
fixture landed at 900 seconds after three media checks, six activity
reads and six saved stop reads. A failed landing cannot be retried.

## Leave a source menu before recording

In the [discovery rehearsal](../tests/test_source_discovery_selection.py),
close the original view while choosing a local file or supplied direct
link. Reopening the view cannot revive the reply. Start a fresh search
and choose explicitly. Neither cancellation nor a failed view check
starts an external search.

With ordinary recording players, withdrawing the view at each of five
ownership checks before recording cancelled both routes. Closing the
menu after entry to the recorder left the new callbacks intact. Saved
Video still checks the row inside its own recorder. A provider choice
keeps its separate confirmation.

## Recheck a saved Search match

A [local Search result](../tests/test_skin_saved_search_window.py) on
page one points to a movie on page 100 of a mixed saved Video list.
Each of four display checks now projects 20 entries instead of 2,000.
The full identity check still covers all 2,000 entries. A missing title
field offscreen or an invalid visible label prevents the Resume label.
The fixture used one list read, six access checks and two activity reads.

Across 24 paired trials, ten page-100 membership checks took a median
10.19 ms of CPU instead of 11.73 ms. Across 12 paired trials, the full
saved detail including local storage took 15.12 ms instead of 15.51 ms.
Filtered views still scan the list to locate their page.

## Correct the start of a query

In [local Search](../tests/test_skin_query_span.py), enter “Glass”, prepend
“Northern ” and delete the leading word one character at a time. Only
movie 10,000 matches. Across 11 screen updates the card stayed in place.
Search remembers the offsets of the verified text in the current query.
It checks access on every update and scans again if a result drops out,
the verified text disappears or a list is withdrawn.

| 100 lists of 100 movies | Before | After |
|---|---:|---:|
| Catalogue scans | 9 | 1 |
| Profile checks | 22 | 22 |
| Median process CPU | 14.77 ms | 1.91 ms |

These are 61 alternating pairs after four warmups on CPython 3.12.14,
excluding loading and rendering. Typing the full title from left to
right took 1.93 and 1.90 ms respectively. In 3,000 further turns with
mixed case, aliases, filter changes and three list withdrawals, every
page matched a fresh search. None triggered a Trakt lookup.

## Find both episodes in a long series

From [saved Search](../tests/test_skin_saved_next.py), confirm the named
S2E1 and choose a local recording fixture. Put the completed episode and
its successor near the end of a 5,000-row series. After each reconciliation
HomeFX now finds both in a single pass. Across 18 lookups this cut row
visits from 179,982 to 90,000. The journey still needed seven successor
reads and one list read.

Replaying just the 18 lookups took a median 6.25 ms of process CPU
instead of 15.09 ms over 101 alternating pairs after two warmups.
This excludes the full series checks, dialogs and recording. A repeated
episode is rejected before reading saved progress. A later number alone
cannot establish a successor.

## Edit the visible pins

In the [offline Display dialog](../tests/test_skin_display_page_edits.py),
use `hide_page` or `show_page` to change only the pins shown on a nonempty
page. Unlike changing all matches, this leaves other pages alone. In the
checked view, new rows may fill the gaps. Undo reverses the last change.
Back discards the draft. Apply changes the current layout and Save keeps
it for restart.

With 100 pins in custom order, jump to page ten, hide the page and Apply.
This took three replies and seven profile checks versus twelve replies and
sixteen checks for individual edits. Both read the headers twice, loaded
no previews and saved the same order. On TV, check focus after the page
refills and time the separate Save.

## Keep the current choice

In [Home](../tests/test_skin_home_picker_find.py), save only pins 1 and
100 for display. Reopen and find Encore on pin 100. Confirm the second
hit in the title picker. After Back, one Find Next reaches page 100
with ten profile checks. Previously the viewer had to retype the query
and advance twice, costing 30 checks. Picking another card clears Find.

In [Search](../tests/test_skin_list_redraw.py), visit the last matching
list and return to the first title. Refresh or hold Left. Reopening
matching lists keeps the last header without a new Jump. If it disappears,
Select cannot open list 1. Moving away and back starts fresh.

[Saved Video](../tests/test_widget_episode_source_view.py) checks the
selected episode during source choice. Removing the row from an open
season, changing its identity or losing eligibility cancels the recording
without a second library read.

## Wait for duration at startup

The [recording adapter](../tests/test_native_adapter_initial_duration.py)
can report position zero before it knows the running time. Waiting earns
no viewing credit. A fresh zero with a known duration starts the measured
interval. Missing duration after that point still invalidates coverage.

In a 100-second fixture, two early polls and a pause preceded the known
zero. After 95 measured seconds, End allowed one Next prompt. Repeating
the review produced none. A nonzero first known position or five seconds
of measured viewing after a long wait earned no offer. Nothing starts
automatically.

## Correct a pin or close Resume

On [Home](../tests/test_skin_row_late_filter.py), open the first ten
of 100 rows. Filter by the name of row 100 and confirm. Only that row
opens. Back from details returns to its card. Filtering from the open
page uses the one correction. A creator match across several groups
still requires choosing a group and a row.

| After opening the wrong group | Back and reopen | Filter on page |
|---|---:|---:|
| Replies on Home or saved Search | 4 | 3 |
| Home profile checks | 18 | 14 |
| Saved Search profile checks | 42 | 30 |
| Saved Search membership scans | 2 | 1 |

For [saved restart](../tests/test_widget_restart_reply_cost.py), a newer
completion before the dialog cancels the offer. Media reads fell from
two to one. Activity and stop reads each fell from three to two.
An unanswered prompt spends the offer without changing the saved stop.
A valid Resume or Start over still rechecks the evidence. Another cut
requires explicit confirmation.
