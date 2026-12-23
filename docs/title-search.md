# Search for a movie or show

Choose a search in **HomeFX Development Video** before typing.

- **Find a saved list.** Use **Search selected lists (local match)**. HomeFX
  fetches the titles from Trakt and keeps your query on the device. Use
  [local filters](selected-catalogue.md#search-with-the-keyboard) to narrow
  matches by kind, list membership or release date. Select a match →
  **Show containing lists** to open a list.
- **Look up a title anywhere in Trakt.** **Search movies (Trakt metadata)**
  and **Search shows (Trakt metadata)** send your query to Trakt using your
  existing connection. You can look up titles outside your saved lists.

Enter up to 128 characters including spaces. HomeFX trims surrounding spaces
and treats punctuation literally. Cancelling Kodi's keyboard or submitting
blank text opens no account storage and makes no request for that search.

## Results and details

The rest of this guide covers only the two **Trakt metadata** searches.

Trakt orders the matches by relevance. The chooser shows up to 20 titles at a time.
Use **Next page** and **Previous page** where available. Select a title to open
basic metadata details, then close details to return to the chooser. Closing the
chooser ends the interaction. Back/focus behavior still needs checking on the TV.

For 61 or more matches, choose **Go to page…** after the navigation entries.
Each page number shows the range of results it contains. Select a page to
start at its first title, or press Back to return to the same page with
**Go to page…** focused. The picker uses the results already loaded for this
search and sends no additional search request.

Details show the title, media kind and optional year. Watched status, release
date and playable availability remain unknown. Selecting a result does not
start playback, add it to a list, change history or open seasons.

This dialog is separate from [searching a selected title](title-discovery.md).
Use the saved-list context action when you want the existing folder-based results
and discovered-show season browsing. Search dialogs cannot be assigned as widgets.
Your existing saved-list and widget routes are unchanged.

## Loading and privacy

HomeFX may refresh your credentials but cannot start a new login from search.
It loads all results before showing the first page, up to 20 service pages
and 2,000 titles. Moving around the chooser and opening details reuse those
results. A new search reads them again. If a read fails, even on the last
service page, HomeFX hides the partial results. Try again after recovery.

An account change invalidates the loaded results. HomeFX keeps no search
history or saved links containing the query. Fixed error messages omit search
text and request URLs. Public Preview uses synthetic data.

### Offline workload

Run `python3 tools/benchmark_title_search.py` to check both Trakt search
choices with fabricated results. Each 2,000-title search used one account
read and 20 search requests. Jumping to page 100, opening the last title,
closing details and returning to page one added no requests.

When service page 20 failed, the chooser stayed closed. An explicit retry
made all 21 requests again. Cancelling at the keyboard made none. These
counts exclude setup and cannot predict TV response times.

## Smallest TV check

Use your connected Development Video profile. If these choices are missing,
[check the installed build](install.md#check-the-installed-video-build).
Keep your current login, saved lists and skin rows.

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
