# Search for a movie or show

To search only your [selected lists](selected-catalogue.md) in the 0.17.29
candidate, choose **Search selected lists (local match)**. HomeFX fetches titles
from Trakt and keeps the query local. The two searches below send it to Trakt.

In **HomeFX Development Video**, choose **Search movies (Trakt metadata)** or **Search shows
(Trakt metadata)** from the main menu. Enter a title using Kodi's keyboard. The title does
not need to be in a saved list. HomeFX uses your existing Development Trakt
connection and does not start login automatically.

The query is literal title text, up to 128 characters. Leading and trailing spaces
are removed; punctuation does not enable search operators. Trakt chooses the
matches and their relevance order. Cancelling the keyboard or submitting blank
text opens no account storage and makes no network request for that search.

## Results and details

The result chooser shows up to 20 titles at a time, with a year when supplied.
Use **Next page** and **Previous page** where available. Select a title to open
basic metadata details, then close details to return to the chooser. Closing the
chooser ends the interaction. Back/focus behavior still needs checking on the TV.

In the 0.17.25 candidate, for 61 or more matches choose **Go to page…** after the navigation entries.
Each page number shows the range of results it contains. Select a page to
start at its first title, or press Back to return to the same page with
**Go to page…** focused. The picker uses the results already loaded for this
search and sends no additional search request.

These results contain title, media kind and an optional year. Watched status and
release date remain unknown; no source or playable availability is established.
There is no artwork, synopsis or rating lookup in this search. Selecting a result
does not play it, add it to a list, change history, or open seasons.

This dialog is separate from [searching a selected title](title-discovery.md).
Use the saved-list context action when you want the existing folder-based results
and discovered-show season browsing. Search dialogs cannot be assigned as widgets.
Your existing saved-list and widget routes are unchanged.

## Loading and privacy

HomeFX validates input before constructing the account runtime. Valid searches
may contact Trakt for account/refresh work and title metadata through the existing
HTTPS transport. A disconnected account produces an authorization-needed result;
it does not silently open a login flow or substitute demo data.

The client completes its existing bounded read, up to 20 service pages and 2,000
results, before displaying the chooser. Twenty displayed titles therefore does not
mean only twenty titles were fetched. Moving between chooser pages or opening the
loaded details uses the same interaction's in-memory results, with account guards
before display. A new search performs a new read. Existing request limits may stop
the operation earlier; an incomplete or failed read is not a successful empty
result. No TV speed improvement is claimed.

HomeFX keeps the query and results only for this interaction. It does not create
search-history records, saved search URLs, or widget routes containing the query.
The query is sent to Trakt to perform the search; this is not an offline lookup.
Search text and request URLs are excluded from HomeFX's fixed error messages.
Account changes invalidate the loaded view. Public Preview remains synthetic;
there is no new provider, persistent cache, playback, remote write or scrobbling.

## Smallest TV check

After merge and verified publication, update Development Video from the current
checksum-named ZIP at the [existing HomeFX source](https://susanto-dev.github.io/homefx/)
and fully restart Kodi. Keep your current login, saved lists and skin rows.
Completed authentication/storage checks do not need repeating.

1. Cancel one search at the keyboard, then check that Kodi remains responsive and
   returns to the prior menu.
2. Search for one movie and one show. Privately check the media kind and title/year.
   Open details, close them, then close the chooser with Back. Nothing should play
   or change a saved list or watched status.
3. If more than 20 results exist, check next/previous pages and opening details from
   a later page. Report this as not run when there are fewer results.
4. With at least 61 results, open **Go to page…**, press Back and check focus.
   Open it again, jump to the last page and open a title. Check that closing
   details returns to that title. Skip this step for smaller result sets.

Report **content / empty / failed / not run**, cancellation and Back behavior, and
approximate first/repeat load times. Keep query text, titles, lists/history, tokens,
device codes, profile paths, raw logs and backups private. Automated tests do not
establish live search correctness, entitlement, navigation or performance on TV.
