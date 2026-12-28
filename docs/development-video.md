# One real Trakt list in Development Video

HomeFX Development Video lets the app owner and invited Development users
browse real Trakt lists and set up read-only widgets. It runs alongside the
public demo. Use the [installation steps](install.md#optional-development-video-candidate)
for a new installation or the [update steps](install.md#development-zip-updates)
for a new build. Already connected? Keep your saved lists and go straight to
the [one-row TV check](testing-on-tv.md#development-video-on-kodi-212).

## Delivery and approval

The existing checked Pages build uses the GitHub **Development** public client ID
and registered redirect. It builds `plugin.video.homefx.development` from the same
shared runtime as HomeFX Preview, with a small video entry point. The program test
add-on is not a dependency. Public configuration is downloadable; no secret or user
token is embedded, requested by a build, or used in CI.

On the [main download page](https://susanto-dev.github.io/homefx/), use
**HomeFX Development Video**. Version 0.1.0 identifies the test harness.

- **Before installation**, [check the ZIP](install.md#check-the-video-zip).
  **ZIP SHA-256** covers the entire file, including public Trakt settings.
- **After restart**, [compare the TV fields](install.md#check-the-installed-video-build).
  **Source version** refers to the shared Preview source. **Runtime fingerprint**
  identifies bundled code and assets. Both can stay the same when only the
  Trakt client ID or redirect changes.

The **advanced/** folder is for manual Preview downloads and program diagnostics.
Development Video stays outside the repository index and has no auto-updates.
Older experimental download URLs may disappear. Keep the original ZIP and its
`.zip.sha256` file together for future comparisons and local disconnect.
The [release records](releases.md)
track publication separately from device acceptance.

Installation does not initiate login. Connect and read lists only with the
account holder's consent. The Development ID and redirect need reconfirmation
only if the application or GitHub variables changed. Do not supply a client
secret, select Production or share private account information.

## Why a separate video ID

`plugin.video.homefx.development` has its own Kodi profile and widget routes. The
public `plugin.video.homefx` preview, repository updates and saved demo widgets stay
separate. A same-ID replacement would overwrite the preview installation and risk
mixing package origin/account configuration; it is not used for this test.

The existing runtime is shared at build time, not copied into a second implementation.
The video candidate never reads the program test's profile or imports its tokens.
The first connection in the video profile requires its own authorization.
An ordinary same-ID update with unchanged configuration keeps that profile.
There is no automatic credential migration.

## Reported list result and remaining acceptance

The owner reported selecting and saving a real list, then opening more than 100
movies from that saved list successfully. No private list contents were supplied.
This establishes that list journey only; widget navigation, restart persistence,
season browsing and cold/warm timing have not been reported as passed.

List reads use service pages of up to 100 items. The [20-title browser](paged-browsing.md)
loads the complete bounded list before displaying a page. A shorter screen
does not establish faster loading. Measure first-open and repeat times on TV.

## Smallest TV checklist

**Already connected with a saved list?** Keep your profile, login and selections.
For a new build, follow the [manual update steps](install.md#development-zip-updates).
Otherwise go directly to the [one-row check](testing-on-tv.md#development-video-on-kodi-212).
If setup appears unexpectedly, [check local status](testing-on-tv.md#if-several-rows-open-together)
before changing anything.

For a new video profile, complete the following steps with the account holder's consent.

1. [Install the verified Development Video ZIP](install.md#optional-development-video-candidate)
   from the main HomeFX folder. Keep Preview and the existing skin installed.
2. Fully restart Kodi and [check the build](install.md#check-the-installed-video-build).
   Open **Video add-ons → HomeFX Development Video →
   Test this video add-on's private storage**. Expect permissions, directory,
   SQLite and cleanup to pass. Stop on failure and report only fixed results.
3. Choose **Connect Development Trakt**. Review the storage notice, then
   authorize privately using the trusted address and code shown on your TV.
   The video profile stores unencrypted tokens separately from the program.
4. Open **Choose personal or liked lists** and save a list. Look for
   **HomeFX list choices saved.** Open **Selected lists / widget sources**
   and enter the chosen folder. **Browse selected lists (20 per page)**
   opens a separate paged browser.
5. In the [skin picker](widget-setup.md#real-lists-in-development-video), use
   **Widget folders (choose in your skin) → Selected lists**. Enter the saved
   list and choose **Use as widget**. Saving choices in HomeFX alone does
   not assign a skin row.
6. Follow the [restart and focus check](testing-on-tv.md#development-video-on-kodi-212)
   and share only the [one-row result](testing-on-tv.md#one-row-result-to-share).
   Keep a failed row intact. A widget can refresh credentials automatically
   but never starts a new login or substitutes demo titles.

### Protect existing list choices

**Choose personal or liked lists** reads your list folders from Trakt.
**Personal** identifies your own lists and **Liked** identifies lists you
liked. On newer builds, a leading **List 2** marks the second saved choice
before any edits. Unsaved entries start with **Personal** or **Liked**.
To [time one list](catalogue-workloads.md#one-selected-list),
note the number and cancel without saving. The timer makes its own requests.

If you switch accounts or disconnect while the lists load, HomeFX skips
the old picker. A switch while the picker is open discards the answer
before any removal confirmation. Reopen **Choose personal or liked lists**
under the intended account.

If any saved names match after Kodi markup escaping, whitespace folding
and case-insensitive comparison, all list folders in **Selected lists**,
**Browse selected lists (20 per page)**, **Movie progress** and **Shows
and episodes** show the saved position, for example **List 2 — Name**.
Unique names throughout the selection leave these menus unchanged.
Reordering can change numbers without changing account-bound list links.

A missing folder may be temporary. If a saved choice is missing from
this lookup or you clear a nonempty selection, newer builds ask again before
saving. Compare the previous, missing and new counts. Decline if unsure.
Ordinary edits still save directly. Saving changes only this account's
selection in HomeFX. [Check which rows depend on it](widgets.md#check-which-lists-the-row-uses)
before removing a choice.

## Optional list and catalogue timing

For browsing, open **Titles across selected lists** from the main menu.
The existing **Widget folders → Titles across selected lists** path still
works on builds without the shortcut. Keep your saved rows.

For a slow row, choose a [manual timing check](catalogue-workloads.md#optional-timing-check-on-the-tv)
on the main menu. Confirm each run separately. Neither check reads watch
history or runs during a widget refresh.

- **Time one selected list (reads Trakt)** lets you pick a list by its
  position in your saved selection. Only that list's titles are fetched.
- **Time one catalogue load (reads Trakt lists)** combines all selected
  lists. Movie release and series premiere counts help you
  [choose a date folder](selected-catalogue.md#separate-movies-and-shows-01740).

## Limits, updates and removal

No playback, sources, remote list/history writes, Real-Debrid or scrobbling are enabled.
The read-only library may read account settings/watch progress to bind and filter
rows; metadata or an upcoming date never establishes playable availability. Choose
[Continue Watching](continue-widget.md) for unfinished pauses,
[Next aired](selected-next-widget.md) for eligible episodes across selected lists,
or [Upcoming](calendar-widget.md) for the personal calendar. The calendar may
not include every selected show.

If you kept the original ZIP and checksum, [compare both downloads offline](release-preparation.md#check-a-development-video-update-offline)
with `--previous`. An update can change **Runtime files** while keeping the
same Trakt app, or change app settings alone. Check **Trakt app identity**
even when the files match. A result of `not compared` leaves the old
settings unknown.

Changing either the public Trakt client ID or the redirect URI selects separate
local storage. The new identity cannot reuse or erase the old credentials.
If that change is unexpected, pause the update and confirm it with the app
owner. Keep the working installation and its profile intact.

If you intend to clear the old credentials and list choices, use
**Disconnect this video add-on locally** while the old identity is still
installed. This leaves the program and Preview profiles alone. Revoke app
access separately in Trakt settings if wanted. Uninstall/local disconnect does not
prove backup erasure or remote revocation. Stored tokens are unencrypted and may be
accessible to other code running as Kodi or to profile backups.

## Synopsis and Trakt rating candidate

Open a saved list and a movie's details. Available synopsis text and
`Trakt rating: …/10 (… votes)` should appear alongside the existing unknown/known
watch state and date disclaimer. Missing optional data leaves the title browsable;
no rating is invented. Posters remain placeholders pending provider setup.

Check the same row in the existing skin; Kodi receives a named Trakt rating but the
skin chooses how to present it. Report only whether text/rating appears, navigation
works and elapsed cold/warm times—no list names, title screenshots, tokens or paths
are needed. This is a new metadata-display check, not a repeat authorization test.

## Movie progress views candidate

Open **Movie progress views / widgets (reads Trakt history)** from the
Development Video menu. Choose an existing saved list, then a movie view.
Choosing a list in HomeFX and creating a skin row remain separate operations.
The original **Selected lists / widget sources** route still includes movies/shows
without implicitly adding history reads. See [scope, filters and short TV check](movie-progress.md).
TMDB, Real-Debrid, playback and remote history/list writes remain inactive.

## Native metadata identity

Movie/show and parent-show identities are exposed through standard Kodi metadata,
without additional HomeFX requests or a Helper dependency. See the
[TMDb Helper compatibility evidence and TV check](kodi-metadata.md). This does not
replace HomeFX placeholders or automatically configure skin artwork.

## Cross-season aired unwatched episodes

A selected show's context menu offers the [all-regular-seasons unwatched view](show-unwatched.md).
Normal show clicks still open seasons. This is a read-only browsing view, not playback
or narrative next-episode selection; larger shows can require many metadata requests.

## Unified widget setup candidate

**Widget setup help** opens a [topic chooser](widgets.md#use-help-on-the-tv)
without reading account storage or contacting Trakt. It displays instructions
only. Older builds can show a single page. To get the chooser, install the
new [checksum-named Development Video ZIP](install.md#development-zip-updates)
and restart Kodi. Updating Preview or program diagnostics leaves Video unchanged.
Keep existing login, selections and skin rows for the [remote check](testing-on-tv.md#check-widget-setup-help).

**Local connection status (no network)** checks local credentials and any
Trakt wait recorded for this Development Video profile after confirmation.
It reads the existing request limits without reserving a request, changing
the wait or refreshing the login. **Local Trakt wait** rounds remaining
seconds up and groups waits over an hour. The value can change after opening.
Follow the [recovery steps](widgets.md#check-the-local-connection) for both
lines. Neither establishes that Trakt will accept the next request.
**No record** means the local request database is absent. **Unavailable**
can indicate a busy database, a clock that moved backwards or a Kodi
Python build without SQLite `Connection.serialize()` support.

**Widget folders (choose in your skin)** opens a static menu without account
access. Selecting a list or show can then contact Trakt. The skin picker
can reach cross-season views without relying on a context menu.

Opening **Device / build information (no network)** displays the public build
record and sanitized Kodi, Python and skin versions. **Installed runtime files**
compares the expected files with the record using fixed paths. Missing, linked,
oversized or unreadable files can make the check **unavailable**. It skips
extra files, app settings and account data. A match cannot establish authenticity
or identify code already in memory. [Compare the record with the download](install.md#check-the-installed-video-build)
after a full restart.

See the [exact-skin guide](widget-setup.md) and [MVP acceptance checklist](widget-mvp.md).
Choosing lists in HomeFX and assigning skin rows remain separate operations.
