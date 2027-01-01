# Recover a position with the remote

These [roadmap checks](progress.md#sprint-evidence) use fabricated data.
A reply is a dialog choice. Keyboard presses, Kodi rendering and storage
on a TV still need separate measurements.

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

## Correct a season range

In [saved Video](../tests/test_widget_episode_parent_range.py), find
“chapter” among 5,000 matches. After choosing the wrong hundred,
switch to the last hundred and select episode 10,000. Compared with
Back and reopening the picker, this took five replies instead of seven
and 5,000 title comparisons instead of 10,000. The season order and
parent focus stayed fixed with zero service calls. The correction uses
the one available switch. Even a single remaining episode needs a choice.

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

## Skip unmatched titles

With a stable palette and `reuse_adjacent=True`, [Find Next and Previous](../tests/test_skin_sparse_find_artwork.py)
can reuse overlapping poster slots even when the next match is several
cards away. From Night 1, skip to Night 10 and return. With 12 visible
posters the three displays used 12 swatch reads instead of 36. All 39
cancellation checks remained. This held for Home, My List, local Search
and explicit Trakt results. A different row or page starts fresh.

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
