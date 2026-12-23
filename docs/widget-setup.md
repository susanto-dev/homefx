# Widget setup with your existing skin

For a quick walkthrough, [set up one row and troubleshoot it](widgets.md)
or open the [phone-friendly widget guide](https://susanto-dev.github.io/homefx/widgets.html).

**First row on TV** — Open **HomeFX Development Video → Widget folders → Selected lists → your saved list**.
Check the titles, then choose that same folder in a free skin slot. Saving a
list in HomeFX does not create a row. Keep the existing profile, login and
Arctic: Zephyr - Reloaded 3.0.3 **Vertical Multi Widget Netflix** layout.

The owner saved a real list and opened more than 100 movies. Continue from
that selection. The separate program diagnostics need no repeat. Video widget
navigation, restart persistence and performance still need a TV check.

## Real lists in Development Video

The add-on menu calls the entry **Widget folders (choose in your skin)**.
**Widget setup help** summarizes these steps on the TV.

1. For first setup or a manual update, use the verified checksum-named
   [Development Video ZIP](development-video.md) from
   [HomeFX downloads](https://susanto-dev.github.io/homefx/). Repository
   auto-updates cover Preview only.
2. In **Video add-ons → HomeFX Development Video**, open the saved list above.
   If you have no saved list, use **Choose personal or liked lists** first.
3. Open **Skin settings → Home → Customise home menu**. Choose the existing home
   menu item that should own the row, then its **Widgets → Widget 1** slot (or an
   unused slot). Open the slot's **Widget 1** source chooser.
4. In that chooser, browse **Video Library → Video Add-On → HomeFX Development
   Video → Widget folders → Selected lists → your saved list**. Enter the saved
   list folder, then choose **Use as widget**. Choosing HomeFX's root or an earlier
   chooser folder would make the row display navigation choices instead of titles.
5. Back out of customization and allow the skin to rebuild. Check the row on Home.
   If useful, choose **Widget aspect** in the slot's settings for the skin's poster
   or thumbnail presentation. Expect placeholder art. Tiles do not play.
6. Open the complete list inside HomeFX, or assign that same list folder to a
   separate home menu/submenu shortcut. **Create menu item to here** is the Skin
   Shortcuts folder-picker action for a menu shortcut. Use this fallback if the row
   heading cannot open the list. On a title, **Open full list** is another fallback.

The English skin/editor labels and folder-picker behavior above were checked in
public source, including the exact skin 3.0.3 archive. They have **not been exercised
on the target TV**. Skin Shortcuts versions and localization can change picker
labels or grouping. See [source evidence](widget-mvp.md#skin-source-and-license-evidence).
If a grouping differs, find the video add-on folder in the existing picker. Keep
working rows until the new row is accepted.

## Other real widget folders

These are the ten choices under **Widget folders**, in menu order. Enter
the list or view containing the tiles before choosing **Use as widget**.
Rows with progress can read watch history each time the skin refreshes.

1. **Selected lists** → your saved list. A mixed row from one list reads
   titles without history. Opening a show's seasons reads progress.
2. **Movie progress (reads Trakt history)** → saved list → view.
   [Movie filters](movie-progress.md) apply to just that list.
3. **Shows and episodes (progress views read Trakt history)** → saved list → show.
   Pick **Continue watching episodes**, **Next aired unwatched episode** or
   **Upcoming episodes** for [one show](show-progress.md). For one season,
   enter **Seasons and episodes (reads Trakt history)** and then the season.
   **Aired unwatched episodes — all regular seasons** spans the show.
4. **Continue watching (account-wide; reads history)** includes pauses outside
   selected lists. Choose **Continue watching — this account** for both kinds
   of title, **Continue watching — movies only** or **Continue watching — episodes only**.
   See [account-wide pauses](continue-widget.md).
5. **Next aired episodes (selected lists; reads history)** → **Next aired unwatched — selected shows**.
   The [combined row](selected-next-widget.md) picks the earliest known
   unwatched aired episode in story order per qualifying show.
6. **Upcoming episodes (personal calendar)** → **Upcoming episodes — personal calendar, next 7 UTC dates**
   or **Personal calendar — selected shows only**. Both use the
   [personal calendar](calendar-widget.md) without reading history. The filter
   can only narrow the episodes returned by Trakt. Watch status stays unknown.
7. **Movies across selected lists (reads Trakt history)** → view, such as
   **Released unwatched movies**. [Combined movies](combined-movies.md) appear
   once even when found on several lists. **Upcoming movies** here reads progress.
8. **Episodes across selected lists (reads Trakt history)** → episode view.
   [Selected episodes](selected-series.md) include paused, next and upcoming
   episodes. Choose **Aired unwatched — last 7 days (rolling)** for recent
   misses or **Episodes airing today (UTC)** for a calendar day.
9. **Show progress across selected lists (reads Trakt history)** → **In progress**
   or another [dashboard view](show-dashboard.md). Each qualifying show gets
   one tile. **All** includes shows with unknown progress.
10. **Titles across selected lists** → catalogue view. Choose **Upcoming movies — soonest first**
    or **Upcoming show premieres — soonest first** for [dates](selected-catalogue.md)
    without watch history. A show premiere is the series debut.

Selecting a show in a **Selected lists** row opens seasons. Keep any
working shortcuts. For **Aired unwatched episodes — all regular seasons**,
the row excludes specials, future and undated episodes, watched episodes
and episodes with unknown watch status. Unfinished entries appear first,
then the newest aired episodes. Choose **Next aired unwatched episode** for
one episode in story order. See [cross-season scope and cost](show-unwatched.md).

A refresh can repeat list and history requests. The cross-season view can
inspect up to 50 regular seasons and 5,000 episodes and may stop sooner on
other limits. Measure one row before adding another.

## Read-only list journey acceptance

Use the [one-list, one-row checklist](widget-mvp.md#one-list-one-row-tv-check)
to check focus, Back, cancellation, full-list access, restart and loading time.
Then try a second row. Report outcomes and approximate times only. Keep list
names, titles and history private.

Development Video supplies metadata and placeholder artwork. Native Kodi IDs
support [TMDb Helper compatibility](kodi-metadata.md), including the inspected
5.4.16 contract. Artwork depends on the setup. Playback, Real-Debrid and remote
writes remain disabled. An air date does not establish playable availability.

## Existing synthetic Preview widgets

**HomeFX Preview** installs and updates through repository **0.2.0**. Development
Video has its own ZIP and profile. Keep any working Preview widget routes.

For that demo only, open **Select demo widget lists**, then browse **Widget
sources**. In the same skin picker choose **HomeFX Preview → Widget sources →
demo list/view**, enter it and choose **Use as widget**. Demo title clicks show
synthetic information. Demo watched and context actions stay local. Preview's
Continue watching, Next aired unwatched episodes and Upcoming episodes are
synthetic, not real-account Development feeds.

Preview's **Widget setup** and **Device readiness** are demo help/local presence
checks. They do not establish real account access, repository reachability or TV
acceptance. The local presence check uses Kodi 21.2's documented
[`System.HasAddon(id)` condition](https://github.com/xbmc/xbmc/blob/21.2-Omega/xbmc/GUIInfoManager.cpp#L1996).
See the broader [TV checklist](testing-on-tv.md) for a fresh demo installation.
