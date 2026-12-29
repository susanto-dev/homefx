# Episode widgets across selected lists

In **HomeFX Development Video**, open **Widget folders → Episodes across selected
lists (reads Trakt history)**. Choose one of the eight folders below. In the
skin picker, enter the chosen folder and use **Use as widget**. Existing rows
and saved list choices can stay in place.

To see a single tile per show with watched counts and the next episode,
use [Show progress across selected lists](show-dashboard.md).

## Which row to use

| Folder | Episodes shown | Order |
|---|---|---|
| Continue watching episodes | Aired, unwatched episodes with a partial pause and known pause time | Most recently paused first |
| Next aired unwatched episode | One earliest unwatched aired episode per show, chosen by season and episode number | Unfinished first, then newest air date in each group |
| Upcoming episodes | Future episodes unless already watched | Earliest air date first |
| Aired unwatched episodes | All known aired, unwatched episodes | Unfinished first, then newest air date in each group |
| Aired unwatched — last 7 days (rolling) | Unwatched episodes aired in the past 168 hours | Newest air time first |
| Aired unwatched — last 30 days (rolling) | Unwatched episodes aired in the past 720 hours | Newest air time first |
| Upcoming episodes — next 7 days (rolling) | Future episodes through 168 hours from now unless already watched | Earliest air time first |
| Episodes airing today (UTC) | Today's aired unwatched episodes and future episodes unless already watched | Earliest air time first |

The four date folders show UTC air times on each tile. Rolling windows move
with the clock. At exactly 14:00 UTC, the last seven days include an episode
airing now and exclude one that aired exactly seven days ago at 14:00. The
next seven days start after now and include the instant seven days ahead.
**Today** covers midnight UTC through the instant before the next UTC midnight.
It can differ from your local day.

Only regular seasons of shows in the current selection contribute episodes.
An episode with no known air date stays out of these views. Unknown watch
status qualifies only for future episodes. At its air time, an episode
needs an explicit unwatched status to stay in Today or enter a recent row.

For example, if episode 2 is unwatched and you paused episode 3, **Continue**
can show episode 3 while **Next** points to episode 2. **Aired unwatched**
can include both. A show shared by two lists contributes its episodes only once.

All eight folders and their season links use the same pause rules as
[Show progress](show-dashboard.md). The latest dated event for each episode
wins, including a 0% or 100% record that clears an earlier partial pause.
Neither percentage determines watched status. Missing pause times cannot
rank episodes in Continue. Invalid or future pause times and contradictory
percentages at the same instant stop the read.

For movies or shows outside this selection, keep using the separate
[account-wide Continue Watching](continue-widget.md) folder. The
[personal calendar](calendar-widget.md) covers its own seven UTC dates.
These folders use selected shows' episode metadata without a personal calendar
request. The original **Upcoming episodes** folder has no seven-day cutoff.
Existing [Next aired](selected-next-widget.md) links keep the same selection and ordering rules.

## Browse unwatched episodes by show

On newer Development Video builds, choose **Browse unwatched episodes by
show (reads Trakt history)** from the main menu. Confirm to load your
selected lists, regular seasons, watched progress and pauses. This can
take many requests. The same limits as the combined episode widgets apply.

- **All** follows the **Aired unwatched episodes** row.
- **Next** offers the earliest known unwatched aired episode in story order
  for each qualifying show. **Continue** shows dated partial pauses.
- Choose a show by name to browse its qualifying episodes by season and
  episode number. Shows with no qualifying episodes are absent. Numbers
  distinguish show names that look alike.

Choose **Find in this group…** to match part of a show or episode title
across every page of the selected group. The search ignores case and
keeps the group's order. HomeFX keeps the query local. Press **Back**
from the matches to return to **Find in this group…** on your original page.

Choose **Change search…** below the matches or the no-results message.
A new query searches the entire episode group again without contacting Trakt.
Cancel the keyboard to keep your current results and page.

If a show has qualifying episodes in more than one season, choose **Go to
season…** below the episodes. Each season shows its count of aired unwatched
episodes. Pick a season to move to its first qualifying episode, even if
it starts partway down a page. Episodes from other seasons stay in the
list. Press **Back** in the season picker to keep your current page.

Each page holds up to 20 episodes. For more than three pages, use **Go to
page…**. Select an episode for its UTC air time and any available partial
progress. Press **Back** to return to your place, then again to switch
groups. All groups and details share the same snapshot. Reopen the browser
to refresh it. Use the widget folders for season links or to save a row.

### Offline comparison

Run `python3 tools/benchmark_unwatched_shows.py`. Two overlapping synthetic
lists cover ten shows and 1,000 episodes. Each show has one watched episode,
one with unknown watch status, one with no air date and one upcoming. The
remaining 960 episodes span 48 pages. The workload checks the ordered labels
of **All**, **Next** and **Continue** against the three saved widget views.
For the tenth show, **Next** points to S1E2 while **Continue** shows a
25% pause on S2E3. After 49 qualifying episodes in season one, **Go to
season…** lands on S2E1 in the tenth position on page three. Closing
details restores that position. Jumping to the last page reaches S2E47.

Searching for `episode 1` from page 48 of **All** returns 100 matches
across five pages, newest first. The same search from page five of the
tenth show returns episodes 10–19 in story order. Both searches exclude
watched episode 1 and upcoming episode 100.

After setup, three separate row opens took 138 GETs in total. The browser
took 46 GETs once. Search, season jumps, paging and details added zero. Actual
widget refreshes still load independently. TV focus and latency need a
device check.

## Browse and return

Open a folder's context menu and choose **Open paged list** for up to 20
episodes at a time. The same action on an episode opens page one of that view.
Save the ordinary folder as a widget to keep page links out of the skin row.

An ordinary click opens episode details. **Browse seasons (reads Trakt history)**
opens that show's regular seasons. Use the season or episode context menu to
return to the full feed. The Next view shares **Open Next aired** with the
existing row. Details and nested links require current membership. A removed
pause, a watched episode, a date window moving on or a changed selection can make a link
unavailable. Reopen the feed to see the current results.

## Loading and limits

The chooser checks the account without reading lists or history. Opening a row
checks saved lists, then reads one shared set of pauses, season and episode
metadata, and watched progress for each distinct show. Each open can repeat the
work, including page and detail opens. Within a single season request, the
membership check and the season rows share one set of progress records.
Paging reduces the number of tiles drawn while still requiring the complete read.

The combined limits are **5 selected lists, 10 distinct shows, 50 regular
seasons and 5,000 episodes**. Other service and request limits can stop a read
earlier. A failed or incomplete read stops the view. A successful empty view
means no episodes qualified. Use the [per-show folders](show-progress.md) for
larger selections. No playback, remote writes or persistent history cache is
added. Public Preview stays synthetic.

## TV check after verified publication

1. Install the [Development Video ZIP](development-video.md) from the 0.17.35
   build and restart Kodi. Keep the existing login, lists and skin rows.
2. Compare the dated rows with the original views privately. If a show appears in multiple selected
   lists, check that episodes do not repeat. Check the older Next row as well.
3. Open details, press Back, browse seasons and use the feed return action.
   Try a second page if enough episodes qualify. Note whether focus returns.
4. Assign a view to an unused skin slot and check it after restarting Kodi.
   Measure first-open and immediate-reopen times.

Report only versions, outcomes, approximate timings and navigation behavior.
Skip cases your lists cannot demonstrate. Keep titles, list names, history,
tokens, device codes, profile paths and logs private.
