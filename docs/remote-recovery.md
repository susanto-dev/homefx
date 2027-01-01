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
