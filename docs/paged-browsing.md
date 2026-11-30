# Browse selected lists and discovery results by page

In **HomeFX Development Video**, open **Browse selected lists (20 per page)** and
choose an existing saved list. The first page shows up to 20 title entries. Use
**Next page** and **Previous page** to browse more titles in the service's current
order. The page links are folder entries in addition to the titles. Title context
menus also open paged [Trakt title search and related movies](title-discovery.md).
On a search result for a show, the context menu also offers **Browse seasons
(reads Trakt history)**. [Browse a show from search results](discovery-series.md)

For a skin row, use the terminal list or view under **Widget folders**. Use the
paged route for folder browsing so the page links stay out of the row. Existing
saved widget and unpaged list URLs still open. **Open paged list** starts on the
first page and carries the current filter when invoked from a movie-progress view.
See [widget setup](widget-setup.md) and [movie progress](movie-progress.md).

## What a page reads

HomeFX completes the existing bounded read before slicing the results into pages.
A page can still require reading the full list or discovery result set. For a
filtered movie-progress view, it can also require reading Trakt history. Each
page is a fresh Kodi invocation, so returning to a page can repeat that work.
There is no persistent page snapshot or history cache. Changes at the service can
move titles between pages or change the number of pages between opens.

Page URLs use opaque references to identify lists and titles and a page number to
choose the slice. Title detail URLs are independent of page position and recheck
current membership. Invalid, failed or over-limit reads are errors. A successful
empty first page has its own empty state. If the requested page falls beyond the
end after the results change, HomeFX reports that the page is unavailable. Reopen
the list from its first page or run the discovery action again.

This is a read-only Development Video feature for Trakt metadata. Playback,
remote writes, Real-Debrid and live provider access in public Preview are outside
this feature's scope.

## Short TV check

After merge and verified publication, install the current checksum-named
Development Video update from the existing HomeFX File manager source. Fully
restart Kodi and keep the existing login and saved lists. [HomeFX source](https://susanto-dev.github.io/homefx/)

1. On Kodi 21.2 with Arctic: Zephyr - Reloaded 3.0.3, open an existing list with
   more than 100 titles through **Browse selected lists (20 per page)**. Record
   approximate seconds from opening the list to usable titles after restart
   (cold).
2. Check page 1, **Next page**, **Previous page** and the remote's Back button.
   Open a movie's details and check where Back returns. Reopen the same page and
   record approximate seconds to usable titles (warm).
3. Reach the last page and confirm the list ends there, with a previous-page
   link and no next-page link. Open an existing skin row and check that its
   saved list or view still opens.

Report pass, fail or not run and approximate timings. Keep list names, titles,
history, credentials and raw logs private. Use the existing login throughout.
