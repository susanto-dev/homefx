# One movie widget across saved lists

In **HomeFX Development Video**, open **Widget folders → Movies across selected
lists (reads Trakt history)**. Choose a movie view and select **Use as widget**
in your skin's picker. Save the view itself so that the row shows titles.
The folder uses the current account's saved personal and liked lists. You can
keep your [single-list widgets](movie-progress.md) alongside it.

## Pick a view

| Folder | What it includes |
|---|---|
| All movies with progress | Every distinct movie, including watched movies |
| Unwatched movies | Movies absent from a complete watched snapshot, including future and undated movies |
| Released unwatched movies | Unwatched movies with a known release date that has arrived |
| Unfinished released movies | Released, unwatched movies with a valid partial pause |
| Upcoming movies | Movies with a known future date, showing watched status |
| Watched movies | Watched titles ordered by release date, newest first, with undated titles last |
| Released unwatched without a partial pause | Released, unwatched titles with no current pause strictly between 0% and 100% |
| Undated unwatched movies | Unwatched titles without a known release date, even if a pause exists |

For one row of released titles to choose from, use **Released unwatched
movies**. To separate unfinished movies from the rest, use **Unfinished
released movies** and **Released unwatched without a partial pause**.
Each row reads the lists and history independently. A newer 0% or 100%
record replaces an older partial pause, so a missing pause cannot tell you
whether someone started a movie.

Unfinished movies appear most recently paused first. HomeFX compares the
full pause time, including fractions of a second, and uses the movie
identity to break exact ties.

A movie on two lists appears once, identified by its Trakt movie ID. Shows
stay out of these rows. A watched movie drops out of Unfinished even if an old
pause remains. The explicit [Continue Watching](continue-widget.md) feed covers
the account more broadly, including episodes and movies outside your saved lists.

For long lists, open the context menu **on the filter folder** and choose
**Open paged list**. This opens the first 20 titles directly, without displaying
the full row first. The same action on a movie returns to the first page of
that filter. See [page shortcuts](paged-browsing.md). Save the ordinary filter
folder for a widget to keep page links out of your row.

Select a movie to open its metadata. Details recheck the current filter and
membership. For example, removing a movie
from its last selected list can make an old detail link unavailable. Reopen the
widget to refresh the results. A date or pause does not establish playability.

## Compare movie groups

On newer Development Video builds, choose **Compare movie progress (reads
Trakt history)** from the main menu. Confirm to load the selected lists
and movie progress. The same limits as the combined widget apply. A large
selection can take many requests.

The menu shows a count for each of the eight views above. A movie can
qualify for several groups. For instance, an unfinished movie also counts
toward released unwatched movies. Use **All movies with progress** for
the distinct total.

Choose a group to browse 20 movies per page. For more than three pages,
choose **Go to page…** to jump directly to a range. Open a movie for its
watch status, release date and any partial pause. Press **Back** to return
to your place, then again to change groups.

Choose **Find in this group…** below the movies to search every page of
the current group. For example, open **Unfinished released movies** and
type part of a title to look for a movie you paused. Matching ignores
letter case and surrounding spaces. Results keep the group's order.
Choose **Change search…** below the matches or the no-results message.
A new query searches the entire movie group again without contacting Trakt.
Cancel the keyboard to keep your current results and page.

Press **Back** from the matches to return to the original page with
**Find in this group…** selected. HomeFX neither saves the query nor
sends it to Trakt. Reopen the comparison to refresh the snapshot.

### Offline comparison

Run `python3 tools/benchmark_movie_comparison.py`. Five synthetic lists
contain 2,000 movies each. A thousand titles occur twice, leaving 9,000
distinct movies across 450 pages. One of 99 partial pauses belongs to
a watched movie. The remaining 98 appear in **Unfinished released movies**.
Another 4,352 released unwatched movies have no partial pause.

The comparison used 105 GETs after setup. Three checked the account and
list names, 100 fetched list pages and two loaded pauses and watched movies.
From the last page of **Undated unwatched movies**, searching for “Movie 10”
found 180 titles across nine pages. Browsing all eight groups, searching,
opening details and returning added zero requests. Device loading times
and remote focus still need checking.

## Read scope and limits

The chooser checks account identity. Opening a view reads the current selection
and complete list contents. If there are movies, HomeFX joins them with one
watched snapshot and one set of pauses for that request. HomeFX checks each
list entry, including repeated movies, before reading history. It reuses the
checked titles, descriptions and release dates when adding progress. This
saves local processing time without skipping any service pages. Reopening
a page, widget or detail can repeat this work.

This view supports up to five selected lists and 10,000 distinct movies. Existing
service, page, size and request limits can stop a read earlier. If the combined view
reports a limit error, use **Widget folders → Movie progress (reads Trakt
history) → saved list → view** for a single list. Paging also requires a
complete read, so it cannot bypass these limits. HomeFX leaves your saved
choices intact.

If a row looks empty, open the same folder in Development Video. An empty
successful result means no movies qualified. Incomplete reads, conflicting
metadata for one movie ID or a failed history request stop the whole view.
Even the last [page of pauses](progress-workloads.md#combined-movie-filters)
can change which titles belong in a row. Once the service recovers, reopen
the same folder. No history is cached persistently or written to Trakt.

## TV check after verified publication

1. Use the current [Development Video build](development-video.md). If the
   folders are missing, check the [manual update steps](install.md#development-zip-updates).
   Keep your existing login, lists and skin settings.
2. If two selected lists share a movie, check that it appears once in **All movies
   with progress**. Compare **Watched movies** with the unwatched view.
   Check the two released groups against the corresponding single-list views.
3. Open details, press Back and try **Open paged list**. Check the view and focus.
   Record first and repeat load times. Skip cases your lists cannot demonstrate.
4. Assign one view in an unused widget slot and check it after restarting Kodi.
   Confirm an existing single-list row still opens.

Report versions, pass/fail/skipped, timing and navigation behavior only. Keep
titles, list names, history, credentials, profile paths and logs private.
