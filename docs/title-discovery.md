# Discover titles from a selected list

Development Video offers two read-only Trakt actions. Enter a saved list through
**Browse selected lists (20 per page)** or **Widget folders → Selected lists**,
then open a movie or show's context menu using the remote's context-menu button
or long-press.

- **Search this title (Trakt)** submits the selected title as a literal title
  query for the same media kind. Trakt can return other titles in relevance order.
- **Find related movies (Trakt)** appears on movies and uses Trakt's default,
  non-personalized related-movie ranking.

Use the saved-list folder to reach these actions. Assigning a skin widget is a
separate step through the skin's source chooser. To type a title without a saved
list, use the separate [movie/show search dialogs](title-search.md). Those dialogs
show basic metadata and do not provide folder, season or widget routes. Public
Preview continues to use its synthetic catalogue.

## Results and details

Results keep Trakt's order and show up to 20 titles per page with any available
year. Use **Next page** and **Previous page** to move through the results.
Watched status and release or air date remain unknown in this metadata view.
Clicking a result, including a show, opens read-only details. **Open source list**
returns to the saved list that supplied the source title. On a show result,
**Browse seasons (reads Trakt history)** opens seasons and episodes from the
context menu, including for shows outside the selected lists. Search results and
title details use metadata reads. The [season chooser](discovery-series.md)
loads every regular season. Opening one season and then an episode repeats
the search and history reads at each step. See the
[5,000-episode example](discovery-series.md#offline-request-counts).

Plugin URLs carry opaque references for the parent list, source title and result,
plus a fixed mode. Paged result URLs also carry a page number. Older unpaged
discovery URLs still open, and detail URLs are independent of page number. The
search query goes to Trakt over the existing HTTPS connection. Opening results
verifies the current account and selected-list source membership. Opening details
repeats those checks and verifies that the result still
belongs to the current search or related response. A deselected list, removed title,
account change or removed result can make an old link unavailable. HomeFX uses the
existing invocation-memory cache and stores no persistent search history.

## Loading and errors

An open may need to verify the account, refresh the connection, and read the
selected list before requesting discovery results. Details can repeat that work
because they recheck current membership. The existing client follows result pages
up to 20 pages and 2,000 results. HomeFX completes this bounded read before
selecting the displayed slice. Each page can make fresh requests, and changes in
the service response can move titles between pages. Invalid, failed or over-limit
reads fail the whole directory. An empty successful result is distinct from a
failed or cancelled read. If the requested page is unavailable because the result
set shrank, run the discovery action again to open the first page. Existing
request limits can stop work sooner. Actual loading times still need TV
measurement. See the [metadata contract](metadata-contract.md) and [paged browsing
guide](paged-browsing.md).

## Offline request counts

Run `python3 tools/benchmark_discovery.py` from the repository root with the
[development dependencies](development.md). It opens each saved link through
Development Video with a temporary profile, simulated Kodi controls and
in-memory HTTP responses. Setup and picking the source title are excluded.
The report contains only aggregate counts for movie search, show search and
related movies.

Each action starts from a 101-entry list and returns 101 results in service
order. The first display page shows 20 titles and the sixth shows one.
Opening either page or its details costs seven GETs in this fixture, even on
reopen. Three requests check the account and list indexes, two read the source
list and two read discovery results. None reads watch history.

- If the second result request fails, even the first display page fails with
  zero titles. An explicit retry restores the first 20.
- Replacing the last result invalidates its saved detail link after seven
  GETs. Restoring the result makes the link work again.
- Replacing the source title with a different ID but the same name stops the
  old link after five GETs, before any search or related request.

These counts depend on the fixture sizes. They do not predict service
latency, result relevance or skin behavior on a TV.

## Short TV check

[Check the installed Development Video build](install.md#check-the-installed-video-build).
Keep the existing login and saved lists.

1. In one saved list, run **Search this title (Trakt)** on a movie and a show. A
   title with punctuation can exercise the literal query. Check media kind and
   that the results appear in Trakt's relevance order.
2. Run **Find related movies (Trakt)** on the movie. Check that results are movies
   and the action is absent on the show.
3. If there are more than 20 results, use **Next page** and **Previous page**.
   Open a result's details and press Back. On a show result, check that details
   open directly. Check which page Back returns to and confirm that no playback
   or watched-state change occurs.
4. If a search is empty or a read fails during the check, confirm the messages
   distinguish them. Record **content / empty / failed / not run**, Back behavior
   and approximate initial and repeat load times. Keep titles, list names, history,
   account secrets and raw logs private.
