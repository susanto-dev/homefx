# Find titles across selected lists

In **HomeFX Development Video**, use your existing Trakt connection and selected
personal or liked lists. Browse movies and shows or search by title without
reading watch history.

## Browse or save a widget

Open **Titles across selected lists** directly from the Development Video
main menu. On older builds, **Widget folders → Titles across selected lists**
opens the same choices. The folder menu checks the account. Opening a view
reads the selected lists.

Choose **All**, **Movies**, **Shows** or **Shared (in 2 or more lists)**.
A movie or show gets one tile even if it appears on several lists.
Select a tile to see how many selected lists
contain it. With one selected list, Shared will be empty.

For a home-screen row, enter the desired view in the [skin picker](widget-mvp.md)
and choose **Use as widget**. For browsing, open the context menu on a view or
a title and choose **Open paged list**. This starts at page one with up to
20 titles. You can go straight to paging from the view's folder.

## Find the lists containing a title (0.17.31)

Choose **Only in one list** to see movies and shows that appear in exactly one
of your selected lists. With only one list selected, this view matches All.
Shared and Only in one list each work as a skin row. The counts cover your
selection, so a title can also appear on other lists you have not selected.

From a title in any catalogue folder or page, open its context menu and choose
**Show containing lists**. The folder names appear here, never on the title
tiles. Each name has a Personal or Liked label and its position in the current
selection. The numbers distinguish matching names and can change after you
reorder your selection.

- Select a folder to open its full list.
- Use **Open paged list** on a folder for up to 20 titles per page.
- Use **Return to catalogue** on a folder to reopen the full view you came
  from. Try Kodi's Back button to return to a previous page.

Opening **Show containing lists** reads the selected lists again and checks
that the title still belongs in the view. For example, if a second list now
contains the title, reopen it from Shared or All. A link to a list opens that
list while it remains selected, even if the original title later leaves it.
Catalogue and list navigation do not read watch history. Opening a show's
seasons separately can read history.

## Browse by date (0.17.30)

The date folders use movie releases and show premieres from Trakt list
metadata. A show premiere is the first air date of the series.
For individual episodes, use [show progress](show-progress.md).

| Folder | Titles included |
|---|---|
| **Released — newest first** | Release or premiere at or before the current instant |
| **Upcoming — soonest first** | All future releases and premieres |
| **Next 30 days** | Upcoming titles through exactly 30 days from now, soonest first |
| **Date unknown** | Missing or unusable dates, in alphabetical order |

### Separate movies and shows (0.17.40)

Pick a folder directly, or use the [optional catalogue timing report](catalogue-workloads.md#optional-timing-check-on-the-tv)
to see which groups contain titles. Confirming the timer reads your lists
once. Opening a folder can read them again.

| Report count | Folder under **Titles across selected lists** |
|---|---|
| Movies, released | **Released movies — newest first** |
| Movies, upcoming | **Upcoming movies — soonest first** |
| Shows, premiered | **Premiered shows — newest first** |
| Shows, upcoming | **Upcoming show premieres — soonest first** |
| Either kind, date unknown | **Date unknown** combines both kinds |

Both upcoming folders include dates beyond the next 30 days. All four
chronological folders omit unknown dates and read only the catalogue.
For example, **Upcoming movies** here needs no watch history. The similarly
named [movie progress folder](combined-movies.md) also checks watched status.

The original mixed folders keep their saved links. You can open the paged
view or choose **Show containing lists** on a tile. **Return to catalogue**
takes you back to the same movie or show filter. On rollback to 0.17.39,
replace the four newer widget links with an earlier folder.

Tiles show the UTC date or indicate that it is unknown. Details include the
timestamp when available. A movie with only a calendar date enters Released at
midnight UTC. A show can move from Upcoming to Released partway through a day.
Open the folder again to refresh. If a saved detail has left a date view,
find the title in All. The dates establish neither a regional release schedule
nor streaming availability. These folders do not save movies or change lists.

## Search with the keyboard

Choose a local search from the main menu. Enter part of a title, up to 128
characters including spaces. HomeFX trims surrounding spaces and ignores case.
Punctuation is literal. Cancel or submit blank text to leave without a request.

Local matching needs a network connection to fetch lists from Trakt. Your
query stays on the device. HomeFX saves no search history or query links.

### Correct a title search

In Development Video builds based on 0.17.96, choose **Change search**
below the matches or after a miss. A new query searches the same loaded
titles and returns to page one with all filters cleared. Cancel the
replacement keyboard to keep your current page and filter. Changing
a query makes no additional Trakt requests. Leave and reopen search
to load current list changes.

### Search one saved list

If you know the list, choose **Search one saved list (local match)** on
newer Development Video builds. After you type, HomeFX checks the account
and loads the list names. Pick by saved position and name, even if you have
more than five lists saved. Press Back here to leave before loading titles.

Only the chosen list supplies titles. Use the movie, show and UTC date
filters below or jump to a page. Select a match to see details directly.
Closing details returns to the results. To compare membership or open a
folder, use the combined search instead.

### Search across lists

Choose **Search selected lists (local match)** to compare up to five saved
lists. Results show the kind, title, year when known and list count.
Cancelling as the lists finish loading skips result preparation. If Kodi
starts shutting down during the final account check, HomeFX leaves the
selected folder closed.

### Filter matches and open a folder (0.17.32)

Choose **Filter results…** below the matches to switch between **All**, **Movies**,
**Shows**, **Shared** and **Only in one list**. The picker shows counts and
omits empty groups. Changing the filter starts on page one. Press Back in the
picker to stay on the current page. Each page holds up to 20 titles.
**Go to page…** appears when the active group has more than 60 matches.

On newer Development Video builds, each local match also shows the UTC
movie release date or series premiere date when known. For example, to
find the next premiere among matching titles, choose **Filter results…**
then **Upcoming — soonest first**. The date groups work across movies
and shows. They replace the current filter.

- **Released — newest first** includes titles released or premiered by
  the time of the search.
- **Upcoming — soonest first** includes future dates, even beyond 30 days.
- **Date unknown** keeps matches without a usable date in title order.

Both local searches offer **Upcoming movies** and **Upcoming shows** when
the upcoming matches include both kinds. Use **Upcoming shows** to see the
next series premieres without scrolling past movies. Likewise, **Released
movies** and **Released shows** appear together when both have matches.
Upcoming titles stay in soonest-first order and released titles in
newest-first order. These filters reuse the loaded matches.

A show can premiere later today. The groups use the full instant even
though the label shows just the date. Repeat the search for a fresh snapshot.
See the [10,000-match workload](catalogue-workloads.md#local-search-by-date).

In the combined search, select a title to choose an action.

- **Title details** shows metadata and **Lists at search time**. The
  personal and liked lists come from the loaded search, in saved order.
  Close details to resume at the same result. Use **Show containing lists**
  when you need to check whether membership has changed.
- **Show containing lists** opens the currently selected lists containing the
  title. It checks membership in All, so a title can still appear in one list
  after you found it in Shared.
- **Browse seasons (reads Trakt history)** appears for shows. It opens regular
  seasons from the first matching selected list and can read watched progress.

Filtering, paging and details reuse the loaded results without another service
request. Opening a folder ends the search and rechecks its saved-list references.
The folder link contains no text from the search box. To change the query after
opening a folder, start a new local search.

The separate [Trakt title searches](title-search.md) send the query to Trakt.
A tile's **Search this title (Trakt)** and **Find related movies (Trakt)**
also request discovery results. **Browse seasons (reads Trakt history)** on a
show requests progress.

## Updates and limits

The original four folders, Only in one list and unfiltered local matches
sort by title ignoring case, then year (missing years last), media kind and
Trakt ID. Date folders and date filters use this order for ties before
dividing results into pages. Movies and shows with the same numeric ID stay separate.
Combined searches and catalogue views support **5 selected lists and 10,000
distinct titles** before filtering. After checking your account, HomeFX skips
loading personal and liked lists if you have no saved selection or more than
five lists selected. With no selection the view is empty. For larger selections,
browse or search one list.

Opening a page or detail can read all selected lists again. HomeFX checks
every list before filtering. Date folders sort only the matching titles.
Title details and **Show containing lists** check membership without sorting
the catalogue. Unsupported entries are skipped. A failed read or conflicting
details for the same title stop the result, even on page one.

Catalogue details recheck membership. If a show drops from two lists to one,
its old Shared detail stops working and All can still show it. Discovery and
season links refer to the first selected list containing that title when the
link was created. If it leaves that list, reopen the catalogue for a fresh link.

## TV check after publication

1. Keep existing rows and [check the Development Video build](install.md#check-the-installed-video-build).
   Check that **Titles across selected lists** offers the same folders from
   the main menu and **Widget folders**. Compare All and Shared for two
   overlapping lists.
2. Save a view, restart Kodi and confirm the row returns without page links.
   Try paging separately and record the time to first display and refresh.
3. Search for part of a known title in mixed case. Check the count against the
   tile, return from details, cancel another search and try an absent title.
4. Compare a movie release and show premiere against their UTC details. Check
   that Next 30 days is a subset of Upcoming and that an undated tile stays
   out of the chronological rows. Try opening a dated row after a restart.
5. Try **Show containing lists** from Shared and Only in one list. Open a
   full and paged list, then check Return to catalogue, Back and focus.
   Keep list names and the membership screen private.
6. Search for part of a title. Switch between Movies and Shows when available.
   Check focus after closing details, then open containing lists. If comfortable
   reading history, search again and open seasons on a show.
7. Search one saved list. Check the picker order, cancel it, then repeat and
   choose a list. Check that closing details returns to the same match.
8. Check offline failure and retry after reconnecting. Record timing and
   outcomes without sharing private titles, queries, URLs or account data.

Live account and TV checks remain pending. This read-only feature adds no
playback or public activation.
