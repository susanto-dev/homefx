# Browse selected lists and discovery results by page

To page through [all selected lists together](selected-catalogue.md) in the
0.17.29 candidate, open **Widget folders → Titles across selected lists**.
Use **Open paged list** on a view folder or title. These pages use title order
and include each movie or show once.

In **HomeFX Development Video**, open **Browse selected lists (20 per page)** and
choose an existing saved list. The first page shows up to 20 title entries. Use
**Next page** and **Previous page** to browse more titles in the service's current
order. The page links are folder entries in addition to the titles. Title context
menus also open paged [Trakt title search and related movies](title-discovery.md).
On a search result for a show, the context menu also offers **Browse seasons
(reads Trakt history)**. [Browse a show from search results](discovery-series.md)

In the 0.17.25 candidate, open the context menu on **Next page** for **Last page** or
**Forward 5 pages**. On **Previous page**, look for **First page** or **Back 5
pages**. The menu skips destinations already reached by the ordinary folder click.
When a five-page jump lands exactly on the first or last page, only the endpoint
shortcut appears. These shortcuts keep the movie filter or the original discovery
search or related-movie results. Opening the menu fetches no additional titles.

For a skin row, use the terminal list or view under **Widget folders**. Use the
paged route for folder browsing so the page links stay out of the row. Existing
saved widget and unpaged list URLs still open. **Open paged list** starts on the
first page and carries the current filter when invoked from a movie-progress view.
See [widget setup](widget-setup.md) and [movie progress](movie-progress.md).

## What a page reads

HomeFX reads and validates the entire bounded result before displaying a page.
For an ordinary saved list, title search or related movies, it builds display
rows and links only for the requested page. Unsupported list entries count
toward the skipped total without taking a title slot. A duplicate or malformed
title anywhere in the result still stops the page.

Discovery resolves the original title against its full selected list before
fetching results. For a saved title, a Discovery source or a Discovery result,
HomeFX checks every current reference and builds a display row only for the
unique match. A missing or ambiguous match stops the lookup. Movie progress
views still need the full movie set and history to filter and sort before paging. Each page is a fresh Kodi invocation,
so returning to a page can repeat that work.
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

## Offline page workload

The [paging tests](../tests/test_paged_titles.py) check that a 2,000-entry list
with two unsupported entries yields 18 titles on page 100. Only those 18 dates
are parsed. Both search and related results retain their original order.

In a Python 3.12.14 sample, page 100 of 2,000 prepared movies returned the
same 20 titles as before. Peak Python allocations measured with `tracemalloc`
fell from 0.90 MB to 0.16 MB for saved-list display rows and from 0.69 MB
to 0.16 MB for search or related results. These measurements exclude reading
and copying the responses. Including the library's source check and simulated
search reads, a cached 2,000-movie list and 2,000 fresh search results took
3.32 MB before and 2.33 MB after. Both searches made 20 simulated GETs.

A separate Python 3.12.14 sample used a cached list of 2,000 fabricated movies
and 2,000 cached search results, opening the last title in each. Including
response copies and all reference checks, peak Python allocations fell from
2.03 MB to 1.65 MB for saved details and from 2.03 MB to 1.76 MB for search
details. Neither lookup issued extra simulated GETs. These figures do not
measure network latency or TV performance.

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
4. For lists with at least three pages, use the **Previous page** context menu
   on the last page to reach **First page**. On lists of seven or more pages, try **Forward 5 pages** from page 1
   and check that page 6 opens. Verify the current filter or discovery mode
   stays selected when using shortcuts in those views.

Report pass, fail or not run and approximate timings. Keep list names, titles,
history, credentials and raw logs private. Use the existing login throughout.
