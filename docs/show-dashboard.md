# Show progress across selected lists

In **HomeFX Development Video**, open **Widget folders → Show progress across
selected lists (reads Trakt history)**. Pick a view below. To add a home-screen
row, enter that view in the skin's picker and select **Use as widget**.
Keep existing rows and list selections.

Each tile represents one show across all your selected personal and liked lists.
If the same Trakt show appears twice, it gets one tile. Shows appear in title
order unless a view ranks them by time. Ties use title, then show identity. Only regular seasons count.

| View | Which shows appear |
|---|---|
| All | Every selected show, including those with unknown progress |
| In progress | At least one known unwatched aired episode and at least one watched or partially watched aired episode |
| Not started | At least one aired episode, all known unwatched, with no unfinished pause |
| Caught up | At least one aired episode, all known watched |
| With upcoming episodes | At least one future episode without a confirmed watch, earliest air time first |
| With paused episodes | At least one known unwatched aired episode with a dated partial pause, most recent pause first |
| Unknown watch status | At least one aired episode with missing watch evidence |
| No known aired episodes | No regular episodes known to have aired, including shows with only future or undated episodes |

The last four views can overlap with other rows. A show with watched,
unwatched and unknown aired episodes appears in both **In progress** and
**Unknown watch status**. A show with only future episodes can appear in
both **With upcoming episodes** and **No known aired episodes**. A missing
air date cannot establish that a show has yet to premiere.

## Compare the eight groups

On newer Development Video builds, choose **Compare show progress (reads
Trakt history)** from the main menu. Confirm to load one snapshot across
your saved lists. This can read many pages of season data, watched progress
and pauses. The same selection limits as the dashboard apply.

Each group shows its count. A show can belong to several groups, so use
**All** for the distinct total. Open a group and select a show for its
progress and episode highlights. Press **Back** to return to that show,
then again to return to its group. Changing groups uses the same snapshot.
Reopen the comparison to refresh. Use the widget folders for season
navigation or to pin a row.

### Offline comparison

Run `python3 tools/benchmark_show_comparison.py`. Two overlapping synthetic
lists contain ten distinct shows with twelve episodes each. The comparison
reproduced the order and labels of all eight dashboard folders, including
tied air times and pauses. One show with missing watch evidence also
appeared in **In progress**. A future-only show appeared in both **With
upcoming episodes** and **No known aired episodes**.

Opening each saved folder separately took 36 GETs per folder, 288 in total.
The comparison took 36 GETs once. Switching groups, opening details and
returning added zero. These totals exclude sign-in, list selection and
finding the widget links. This measures simulated requests. Existing widget
refreshes remain independent and TV latency still needs checking.

## Reading a tile

**1/2 aired watched — Next S01E02** means one watched episode out of two
known to have aired. Season 1 episode 2 is the earliest known unwatched aired
episode in story order. **Paused** counts known unwatched aired episodes with
partial progress and a pause time. Partial progress without a pause time can
still put a show in **In progress**. The next episode can differ from the most
recent pause shown in [Continue watching episodes](selected-series.md).

Select a tile for counts. **Remaining** includes only confirmed unwatched aired
episodes. **Unknown watch status** counts aired episodes with no watch evidence.
For example, if one of two aired episodes is known unwatched and the other's
status is missing, with no pause or confirmed watch, the show stays in **All**
with unknown progress. Shows with no known aired episodes also stay in **All**.
Episodes without air dates do not count toward the aired total. **Upcoming**
counts known future episodes unless already watched. A caught-up show can
therefore have upcoming episodes.

**With upcoming episodes** highlights the first future episode and its UTC
air time. An episode at the current instant counts as aired. A future
episode with unknown watch status still qualifies. The air date comes from
episode metadata and does not establish local availability. **With paused
episodes** highlights the latest eligible episode and percentage. If times
match within a show, the earlier season and episode win. Details in all
eight views include both highlights when available.

HomeFX validates each series once per dashboard summary, including
specials, then uses regular episodes for the counts and highlights.
It picks the next episode, earliest air time and latest pause without
sorting three full lists. This saves local processing time and leaves
the number of Trakt requests unchanged.

The dashboard checks dated episode pauses before choosing a highlight.
A later 0% or 100% event replaces an earlier partial pause. A missing
timestamp can signal progress but cannot establish a latest pause.
Malformed or future timestamps and contradictory percentages at the same
instant for one episode stop the dashboard read. The [selected episode views](selected-series.md)
use these same rules. Account-wide Continue and single-show browsing
retain their existing handling of pause records.

## Seasons, updates and limits

Open the tile's context menu and choose **Browse seasons (reads Trakt history)**.
Select a season to browse episodes. On the upcoming and paused rows, **Open
season** takes you directly to the highlighted episode’s season. This opens
the full season and reads Trakt history. Use **Open show progress** in the season or
episode context menu to return to your view. Each open rechecks the current
account, list selection and progress. If you finish an episode and the show
moves from **In progress** to **Caught up**, old links from **In progress** can
become unavailable. Reopen **All** to locate the show.

The chooser checks the account. Opening a view can read all selected lists,
season and episode metadata and watched progress for each distinct show,
plus shared pause records. Reopening details or seasons can repeat these reads.
Limits across the selection are **5 lists, 10 shows, 50 regular seasons and
5,000 episodes**. Other service limits can apply earlier. For a larger selection,
use [a single show's views](show-progress.md). A failed history request stops
the view. A successful empty row means no shows qualified.

This read-only candidate adds no playback, remote writes or persistent history
cache. Public Preview stays synthetic.

## TV check after verified publication

1. Install the [Development Video ZIP](development-video.md) from the 0.17.34
   build, restart Kodi and keep the existing login and saved lists.
2. Compare a familiar show's aired count, next episode and filter membership
   privately. If it appears on two lists, check that it has one tile.
3. Browse seasons, open an episode, press Back and use the return action.
   Try **Open season** on a paused or upcoming tile. Compare its episode
   with the highlight. Check focus and measure first and repeat load times.
4. Try an unused widget slot and restart Kodi. Verify the new row and an
   existing episode row still open.

Report versions, outcomes, timing and navigation behavior only. Skip cases
your selection cannot demonstrate. Keep titles, history, credentials and logs private.
