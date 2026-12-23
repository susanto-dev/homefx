# Account-wide Continue Watching widget

HomeFX Development Video offers three account-wide Trakt rows. All include
eligible pauses outside your selected lists. Existing mixed rows keep their
saved paths. Public Preview remains synthetic. Playback, history writes and
scrobbling stay disabled.

| Folder | What appears |
|---|---|
| Continue watching — this account | Movies and episodes together, most recent pauses first |
| Continue watching — movies only | Paused movies, with no show progress or episode detail requests |
| Continue watching — episodes only | Paused episodes, with no movie history or movie detail requests |

## Select the row

After merge and verified publication, update Development Video from the current
checksum-named ZIP at the [HomeFX source](https://susanto-dev.github.io/homefx/) and
fully restart Kodi. Keep your existing login and list selections.

Open **Widget folders → Continue watching (account-wide; reads history)**, then
choose a folder from the table. In your existing skin's
widget source chooser, enter that same terminal folder and select **Use as widget**.
Selecting a folder in HomeFX does not create a skin row; see [widget setup](widget-setup.md).
The initial chooser verifies the current account but does not read paused/history
collections until the terminal folder is opened.

Titles open read-only details. The **Open Continue watching** action
returns to the same folder, including your movies-only or episodes-only choice.
Episode context menus also offer **Browse seasons (reads Trakt history)** for the
episode's own show, using the current feed membership rather than a selected-list
reference. Movies do not offer this action. An old item that is no longer eligible
does not open cached detail or nested season views. See [feed season browsing](feed-series.md).
This is separate from [per-show Continue/Next/Upcoming](show-progress.md).

## Meaning, privacy and request costs

The feed uses [existing bounded enrichment](continue-contract.md): dated aired
unfinished pauses, joined to title details and watched snapshots. Known watched
entries override stale pauses. Unknown episode watched status stays unknown rather
than being labelled unwatched. A pause percentage is not a seek position in seconds,
and no row claims to be playable. Future and unknown-date titles are excluded.
The newest pause comes first, with stable identity tie-breaking.

This is not a complete watch history, global Next aired feed or personal calendar.
An empty successful result means no eligible pauses were found. Offline, failed,
authorization-needed and cancelled reads remain separate states. Incomplete reads
fail instead of returning a successful partial feed.

Every folder checks the complete mixed pause snapshot. The same account-wide
limits apply before filtering, up to 100 pause rows and 50 distinct unfinished
candidates. A malformed record or an exceeded limit can stop all three views.
Only matching candidates trigger further detail and watched requests. Opening
a folder with no matches skips those requests. Enrichment
can require up to 101 logical reads before underlying pagination/account/refresh
work. Additional rows or opens can repeat requests. Only invocation-memory caching
is used; no background work or persistent viewing-history cache is added. Measure
cold/warm loading before adding several rows; no speed improvement is claimed.

Opaque folder/item references are bound to the folder, verified account and private clear
epoch. They survive normal restart/refresh for the same account, not disconnect or
account replacement. They are locators, not authorization. No credential transfer,
new account registration or list selection is required solely for this feature.

## Offline restart coverage

The [restart test](../tests/test_widget_restart.py) opens saved rows from an
extracted Development Video ZIP in separate Python processes. A simulated
movie and episode share a numeric ID. Their detail links stay distinct in
the mixed and single-kind rows after token refresh. When the episode pause
disappears, the mixed row keeps the movie and the episodes row becomes empty.
The old episode detail and season links stop after the account and pause
checks. The test uses simulated Kodi controls and service responses.

## Smallest TV check

1. Open the feed using your existing connection. Privately check movie/episode
   identity, unfinished status and ordering; report content / empty / failed only.
2. Compare each single-kind folder with the mixed row. Open an episode's
   seasons and use the return action. Verify it returns to the original folder.
   Open details and press Back. Check focus and responsiveness.
3. Assign one row, fully restart Kodi and check that it still opens. Record approximate
   cold/warm seconds, then two-row timing only if the first row works.

Do not repeat completed authentication tests, edit token files or disconnect merely
for this check. Keep titles/history, tokens, codes, paths, full backups and raw logs
private. Cloud tests and source inspection are not TV evidence.
