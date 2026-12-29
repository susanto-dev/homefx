# Personal Upcoming episodes widget

This Development Video candidate adds **Upcoming episodes (personal calendar)**
to Widget folders. Choose the original personal calendar or narrow it to shows in
your selected lists. Public Preview remains synthetic. No playback, remote
writes, provider activation or account registration is added.

## What the row means

Each row covers seven UTC calendar dates starting today, from today's UTC
midnight through the exclusive midnight seven dates later. Only episodes strictly
after the current UTC instant are shown, earliest first. This is not a rolling
168-hour window. The window advances on the next open; there is no background timer.
The directory category identifies the window. Midnight changes and provider edits
can change membership between opening the row and opening details.

Trakt describes its personal calendar as watched, collected or watchlisted items,
plus individual watchlisted episodes. It is **not a complete schedule for arbitrary
personal or liked lists**. Missing dates do not mean no future episodes exist.
The separate per-show Upcoming view remains available for a selected show's known
future dates. See [show progress](show-progress.md).

**Personal calendar — selected shows only** keeps only personal calendar episodes
whose show appears in at least one currently selected personal or liked list.
A movie with the same numeric ID does not match. Overlapping shows count once.
Adding a show to a list cannot add it to Trakt's personal calendar. This row
uses the same seven UTC dates as the unfiltered calendar. The separate selected
Upcoming view uses season metadata and reads progress.

All calendar rows retain **unknown watched status**. Calendar membership does not
establish unwatched status, unfinished progress or playable availability. No history
join or resume percentage is invented. Each tile and detail heading starts with the scheduled air time in UTC,
followed by the show, episode number and title. For example,
**2027-01-01 00:00 UTC — Example show — S2E2 — Episode S02E02** uses the
numbered fallback for a missing title. The UTC date may differ from your
local date. Opening details checks the current schedule again, so a revised
time can appear without changing the saved link.

## Browse by UTC date

On newer Development Video builds, choose **Browse episode calendar by day
(UTC)** from the main menu. Press **Back** at the scope picker to leave
before opening your profile or contacting Trakt.

1. Choose **Personal calendar** to check the account calendar without
   loading lists. Choose **Personal calendar — selected shows only (reads
   lists)** to narrow the calendar to your saved shows.
2. Pick one of seven dates. The number beside each date counts upcoming
   episodes in this snapshot. A zero can mean the calendar has no coverage
   for the shows you expect.
3. Episodes appear in air-time order. Open a title for its scheduled UTC
   time and episode number. Watched status stays unknown. Press **Back**
   to return to that episode, then again to return to the selected date.

If the week has any upcoming episodes, choose **Find in this week…** below
the dates. Enter part of a show or episode title (up to 128 characters).
HomeFX ignores letter case and surrounding spaces and treats punctuation
literally. Results include the UTC date and time. The search stays within
the chosen calendar scope. HomeFX does not send or save the query.

Choose **Change search…** below the matches or the no-results message.
A new query searches the entire week again without contacting Trakt.
Cancel the keyboard to keep your current results and page.

Day lists and search results show up to 20 episodes per page. Use
**Next page** or **Previous page** to move through the list. With over 60
episodes, **Go to page…** lets you jump directly to a range. Press **Back**
from details to return to the same episode on the same page.

Browsing, searching and opening metadata use the same snapshot. Reopen
the action to refresh after a schedule change or UTC midnight. To save a
row in your skin, use **Widget folders**.

### Offline day picker check

Run `python3 tools/benchmark_calendar_days.py`. The synthetic personal
calendar sends 1,000 episodes in reverse order. The first six dates are
empty. The last episode airs at 23:59 UTC on 31 December even though its
source timestamp falls on 1 January at UTC+02:00.

After setup the picker makes two GETs, one for account settings and one
for the calendar. The check visits all 50 pages of the last date, then
searches for “Synthetic episode 1” with mixed case and surrounding spaces.
It checks all 112 matches across six pages. Page jumps, opening the final
episode from both lists and returning to the dates add zero requests.
A separate 1,001-entry response shows an error and no dates. TV focus
and scrolling speed still need checking.

## Configure one existing-skin row

After merge and verified publication, update Development Video using the current
checksum-named ZIP at the [HomeFX source](https://susanto-dev.github.io/homefx/) and
fully restart Kodi, retaining your current login and saved lists.

Open **Widget folders → Upcoming episodes (personal calendar)**. Choose the first
folder for the whole personal calendar or **Personal calendar — selected shows only**
for the filtered row. In Arctic Zephyr Reloaded's widget source chooser, enter
that terminal folder and select **Use as widget**. HomeFX does not create the skin row itself.
See [the source-verified skin steps](widget-setup.md).

The source chooser checks account identity without loading calendar entries. The
terminal folder performs the read. Episode tiles open read-only details, rechecking
current feed membership; an item that has aired or disappeared no longer opens as
an upcoming item. The Open command returns to the same calendar scope. If a show
leaves every selected list, its old filtered detail and season links stop working.
The episode context menu also offers **Browse seasons (reads Trakt history)**,
scoped to that current calendar item and its show. This explicit action reads
watched/paused progress; opening the calendar itself retains unknown watched
status and does not read history. See [feed season browsing](feed-series.md).

## Loading and privacy boundaries

The existing calendar client/projection validates the complete bounded response,
with at most 1,000 rows; oversized, malformed or failed responses do not become a
truncated successful directory. Successful empty, offline, authorization-needed,
cancelled and failed outcomes remain distinct. Access denied is not an empty feed
and does not by itself establish a paid-plan requirement.

The original folder keeps its saved link and reads one calendar endpoint plus
account/refresh work when needed. It does not enumerate selected lists. The
filtered folder also reads list discovery and the selected lists, with at most
five selected lists and 100 unique shows. With no selected shows, it skips the
calendar request. Missing lists, conflicting show metadata and over-limit results
stop the filtered read. Try fewer lists or open the original folder. Neither
calendar row fetches watched history or makes per-episode detail requests.

Additional opens/rows can repeat network work. No persistent
calendar/history cache, prefetch loop or performance improvement is introduced.
Opaque references are account/clear-epoch bound and separate from Continue Watching
and list references. Normal restart/refresh preserves them; disconnect or account
replacement invalidates them. No schema migration or credential transfer is needed.

## Short TV check

1. Open the calendar with the existing connection. Report content / empty / failed;
   privately check show/episode identity, future dates and unknown watched status.
2. Open details and press Back. Check focus, return position and responsiveness.
   No playback or watched-state change should occur.
3. Assign one row, fully restart Kodi, and confirm it reopens. Record approximate
   cold/warm seconds. Add a second row only after the first works.
4. Check that each filtered tile also appears in the unfiltered calendar and
   belongs to a selected show. Compare both rows within the same UTC date window.

Do not repeat completed authentication/storage tests or deliberately alter account
files. Report fixed outcomes and timings only, not titles, history, tokens, codes,
profile paths, raw logs or full backups. Synthetic tests are not TV evidence.
