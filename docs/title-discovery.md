# Discover titles from a selected list

This Development Video candidate adds two read-only Trakt actions. Open **Widget
folders → Selected lists**, enter a saved list, then open a movie or show's context
menu using the remote's context-menu button or long-press.

- **Search this title (Trakt)** submits the selected title as a literal title
  query for the same media kind. Trakt can return other titles in relevance order.
- **Find related movies (Trakt)** appears on movies and uses Trakt's default,
  non-personalized related-movie ranking.

Use the saved-list folder to reach these actions. Assigning a skin widget is a
separate step through the skin's source chooser. Keyboard entry and global search
remain future work. Public Preview continues to use its synthetic catalogue.

## Results and details

Results keep Trakt's order and show the title and any available year. Watched
status and release or air date remain unknown in this metadata view. Clicking a
result, including a show, opens read-only details. **Open source list** returns to
the saved list that supplied the source title. To browse a show's seasons, open it
from a saved list it belongs to. Discovery uses metadata reads and has no playback,
watched-history or list-writing action.

Plugin URLs carry opaque references for the parent list, source title and result,
plus a fixed mode. The search query goes to Trakt over the existing HTTPS
connection. Opening results verifies the current account and selected-list source
membership. Opening details repeats those checks and verifies that the result still
belongs to the current search or related response. A deselected list, removed title,
account change or removed result can make an old link unavailable. HomeFX uses the
existing invocation-memory cache and stores no persistent search history.

## Loading and errors

An open may need to verify the account, refresh the connection, and read the
selected list before requesting discovery results. Details can repeat that work
because they recheck current membership. The existing client follows result pages
up to 20 pages and 2,000 results. Invalid, failed or over-limit reads fail the whole
directory. An empty successful result is distinct from a failed or cancelled read.
The existing request limits can stop work sooner, and a repeat open can make more
network requests. Actual loading times still need TV measurement. See the
[metadata contract](metadata-contract.md).

## Short TV check

After merge and verified publication, update **Development Video** from the current
checksum-named ZIP and fully restart Kodi. Keep the existing login and saved lists.
[HomeFX source](https://susanto-dev.github.io/homefx/)

1. In one saved list, run **Search this title (Trakt)** on a movie and a show. A
   title with punctuation can exercise the literal query. Check media kind and
   that the results appear in Trakt's relevance order.
2. Run **Find related movies (Trakt)** on the movie. Check that results are movies
   and the action is absent on the show.
3. Open a result's details and press Back. On a show result, check that details
   open directly. Check that Back returns to the results and that no playback or
   watched-state change occurs.
4. If a search is empty or a read fails during the check, confirm the messages
   distinguish them. Record **content / empty / failed / not run**, Back behavior
   and approximate initial and repeat load times. Keep titles, list names, history,
   account secrets and raw logs private.
