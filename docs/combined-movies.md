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

The two released groups **Unfinished** and **without a partial pause** together
cover **Released unwatched movies**. A missing partial pause cannot tell you
whether someone started a movie. A newer 0% or 100% record replaces an older
partial pause. Failed or incomplete history reads stop the view.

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

## Read scope and limits

The chooser checks account identity. Opening a view reads the current selection
and complete list contents. If there are movies, HomeFX joins them with one
watched snapshot and one set of pauses for that request. Pagination can require
multiple service calls. Reopening a page, widget or detail can repeat this work.

This view supports up to five selected lists and 10,000 distinct movies. Existing
service, page, size and request limits can stop a read earlier. If the combined view
reports a limit error, use **Widget folders → Movie progress (reads Trakt
history) → saved list → view** for a single list. Paging also requires a
complete read, so it cannot bypass these limits. HomeFX leaves your saved
choices intact.
Incomplete reads, conflicting movie metadata for the same ID across lists and
failed history requests all stop the view. An empty successful row means no
movies qualified. The view adds no persistent history cache or remote writes.

## TV check after verified publication

1. Install the [Development Video ZIP](development-video.md) for the 0.17.33
   candidate and restart Kodi. Keep your existing login, lists and skin settings.
2. If two selected lists share a movie, check that it appears once in **All movies
   with progress**. Compare **Watched movies** with the unwatched view.
   Check the two released groups against the corresponding single-list views.
3. Open details, press Back and try **Open paged list**. Check the view and focus.
   Record first and repeat load times. Skip cases your lists cannot demonstrate.
4. Assign one view in an unused widget slot and check it after restarting Kodi.
   Confirm an existing single-list row still opens.

Report versions, pass/fail/skipped, timing and navigation behavior only. Keep
titles, list names, history, credentials, profile paths and logs private.
