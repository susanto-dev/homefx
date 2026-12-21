# Episode widgets across selected lists

In **HomeFX Development Video**, open **Widget folders → Episodes across selected
lists (reads Trakt history)**. Choose one of the four folders below. In the
skin picker, enter the chosen folder and use **Use as widget**. Existing rows
and saved list choices can stay in place.

To see a single tile per show with watched counts and the next episode,
use [Show progress across selected lists](show-dashboard.md) in the 0.17.28 candidate.

## Which row to use

| Folder | Episodes shown | Order |
|---|---|---|
| Continue watching episodes | Aired, unwatched episodes with a partial pause and known pause time | Most recently paused first |
| Next aired unwatched episode | One earliest unwatched aired episode per show, chosen by season and episode number | Unfinished first, then newest air date in each group |
| Upcoming episodes | Future episodes unless already watched | Earliest air date first |
| Aired unwatched episodes | All known aired, unwatched episodes | Unfinished first, then newest air date in each group |

Only regular seasons of shows in the current selection contribute episodes.
An episode with no known air date stays out of all four views. Upcoming can
include episodes with unknown watched status. Unknown status does not qualify
an episode for the other three views.

For example, if episode 2 is unwatched and you paused episode 3, **Continue**
can show episode 3 while **Next** points to episode 2. **Aired unwatched**
can include both. A show shared by two lists contributes its episodes only once.

For movies or shows outside this selection, keep using the separate
[account-wide Continue Watching](continue-widget.md) folder. The
[personal calendar](calendar-widget.md) covers its own seven UTC dates.
Upcoming here uses known dates from the selected shows' season metadata and
has no seven-day cutoff. Existing [Next aired](selected-next-widget.md) links
keep the same selection and ordering rules.

## Browse and return

Open a folder's context menu and choose **Open paged list** for up to 20
episodes at a time. The same action on an episode opens page one of that view.
Save the ordinary folder as a widget to keep page links out of the skin row.

An ordinary click opens episode details. **Browse seasons (reads Trakt history)**
opens that show's regular seasons. Use the season or episode context menu to
return to the full feed. The Next view shares **Open Next aired** with the
existing row. Details and nested links require current membership. A removed
pause, a watched episode or a change in selected shows can make an old link
unavailable. Reopen the feed to see the current results.

## Loading and limits

The chooser checks the account without reading lists or history. Opening a row
checks saved lists, then reads one shared set of pauses, season and episode
metadata, and watched progress for each distinct show. Each open can repeat the
work, including page and detail opens. Paging reduces the number of tiles drawn
while still requiring the complete read.

The combined limits are **5 selected lists, 10 distinct shows, 50 regular
seasons and 5,000 episodes**. Other service and request limits can stop a read
earlier. A failed or incomplete read stops the view. A successful empty view
means no episodes qualified. Use the [per-show folders](show-progress.md) for
larger selections. No playback, remote writes or persistent history cache is
added. Public Preview stays synthetic.

## TV check after verified publication

1. Install the [Development Video ZIP](development-video.md) from the 0.17.27
   build and restart Kodi. Keep the existing login, lists and skin rows.
2. Compare the four views privately. If a show appears in multiple selected
   lists, check that episodes do not repeat. Check the older Next row as well.
3. Open details, press Back, browse seasons and use the feed return action.
   Try a second page if enough episodes qualify. Note whether focus returns.
4. Assign a view to an unused skin slot and check it after restarting Kodi.
   Measure first-open and immediate-reopen times.

Report only versions, outcomes, approximate timings and navigation behavior.
Skip cases your lists cannot demonstrate. Keep titles, list names, history,
tokens, device codes, profile paths and logs private.
