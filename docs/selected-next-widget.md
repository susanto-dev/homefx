# Next aired episodes across selected lists

This Development Video candidate adds one episode row drawn from all currently
selected Trakt lists. A show that appears in more than one selected list is
included once by its Trakt ID. Public Preview remains synthetic.

The 0.17.27 candidate also offers this view alongside Continue, Upcoming and
Aired unwatched under [Episodes across selected lists](selected-series.md).
Existing Next widget links keep working.

## How episodes are chosen

For each show, HomeFX chooses the earliest season and episode number with a
known air date at or before now and known unwatched status. Specials, future
episodes and episodes with unknown air dates or watched status are excluded.
Watched progress takes precedence over a stale pause. The result can be an
earlier missed episode even when a later episode was watched.

Once each show has its candidate, the row presents unfinished episodes first,
then newest air date within each group. Trakt IDs break ties. Shows without
eligible episodes contribute no tile. Unknown air dates or watched status can
leave a show without a candidate.

## Choose the terminal folder

Open **Widget folders → Next aired episodes (selected lists; reads history) →
Next aired unwatched — selected shows**. The chooser verifies only the account.
The terminal folder checks the saved list context and reads episode metadata and
Trakt history.

In your existing skin's widget source chooser, enter the same terminal folder
and choose **Use as widget**. HomeFX saves the list selection and the skin saves
the widget row. Each tile opens read-only episode details. **Open Next aired**
returns to the row. Details recheck current membership before displaying an
episode. The folder and episode links use opaque, account-bound references. A
saved row uses the current list selection each time it opens. See the
[skin picker steps](widget-setup.md#real-lists-in-development-video).

The episode context menu also offers **Browse seasons (reads Trakt history)**. It
opens that candidate's show using the current Next feed context. If the candidate
changes, an old nested link can become unavailable. See [feed season browsing](feed-series.md).

## Bounds and loading

The join covers up to **5 selected lists, 10 unique shows, 50 regular seasons and
5,000 episodes**. Season and episode limits apply across all included shows. A
selection that exceeds a bound fails as a whole, as does an incomplete or failed
read. A successful empty result has its own state. Use the existing per-show
**Next aired unwatched episode** folder when the aggregate selection is too large.
[Per-show progress folders](show-progress.md)

The terminal folder can require two requests per show (season summaries and
watched progress), one per regular season (episode metadata), pages for the
selected lists and one shared paginated paused-playback read, plus account
verification and refresh work. Opening details or revisiting the row can repeat
the join. The candidate reuses the existing endpoints, request limits and
invocation-memory cache. Loading times still need TV measurements. The row
supplies metadata and has no playback or remote write action.

## Short TV check

After merge and verified publication, update Development Video from the current
checksum-named ZIP and fully restart Kodi. Keep the existing login and saved
lists. [HomeFX source](https://susanto-dev.github.io/homefx/)

1. Open the terminal folder. Privately check one candidate per show, earliest
   eligible season and episode, and unfinished-first ordering. If a show appears
   in multiple selected lists, check that it gets one tile.
2. Open episode details and press Back. Check identity, return position and
   remote responsiveness.
3. Assign one row with **Use as widget**, fully restart Kodi, then check that
   the row reopens. Record approximate first-load and immediate-reopen times.

Report **content / empty / failed / not run**, Back behavior and approximate
timings. Keep titles, list names, viewing history, credentials and raw logs private.
