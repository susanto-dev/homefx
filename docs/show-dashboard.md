# Show progress across selected lists

In **HomeFX Development Video**, open **Widget folders → Show progress across
selected lists (reads Trakt history)**. Pick a view below. To add a home-screen
row, enter that view in the skin's picker and select **Use as widget**.
Keep existing rows and list selections.

Each tile represents one show across all your selected personal and liked lists.
If the same Trakt show appears twice, it gets one tile. Shows appear in title
order. Only regular seasons count.

| View | Which shows appear |
|---|---|
| All | Every selected show, including those with unknown progress |
| In progress | At least one known unwatched aired episode and at least one watched or partially watched aired episode |
| Not started | At least one aired episode, all known unwatched, with no unfinished pause |
| Caught up | At least one aired episode, all known watched |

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

## Seasons, updates and limits

Open the tile's context menu and choose **Browse seasons (reads Trakt history)**.
Select a season to browse episodes. Use **Open show progress** in the season or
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

1. Install the [Development Video ZIP](development-video.md) from the 0.17.28
   build, restart Kodi and keep the existing login and saved lists.
2. Compare a familiar show's aired count, next episode and filter membership
   privately. If it appears on two lists, check that it has one tile.
3. Browse seasons, open an episode, press Back and use the return action.
   Check focus and measure first and repeat loading times.
4. Try an unused widget slot and restart Kodi. Verify the new row and an
   existing episode row still open.

Report versions, outcomes, timing and navigation behavior only. Skip cases
your selection cannot demonstrate. Keep titles, history, credentials and logs private.
