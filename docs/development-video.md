# One real Trakt list in Development Video

HomeFX Development Video lets the app owner and invited Development users
browse real Trakt lists and set up read-only widgets. It runs alongside the
public demo. Use the [installation steps](install.md#optional-development-video-candidate)
for a new installation or the [update steps](install.md#development-zip-updates)
for a new build. Already connected? Keep your saved lists and go straight to
the [one-row TV check](widget-mvp.md).

## Delivery and approval

The existing checked Pages build uses the GitHub **Development** public client ID
and registered redirect. It builds `plugin.video.homefx.development` from the same
shared runtime as HomeFX Preview, with a small video entry point. The program test
add-on is not a dependency. Public configuration is downloadable; no secret or user
token is embedded, requested by a build, or used in CI.

Find the current video ZIP on the [main download page](https://susanto-dev.github.io/homefx/).
It follows the pattern `plugin.video.homefx.development-0.1.0-<SHA-256>.zip`.
Version 0.1.0 identifies the test harness. Compare the complete filename and
checksum to identify a build. The filename changes when the bytes change.
A source commit alone does not establish that a new download is available.

The **advanced/** folder is for manual Preview downloads and program diagnostics.
Development Video stays outside the repository index and has no auto-updates.
Older experimental download URLs may disappear. Keep the matching ZIP if you
may need to disconnect that app identity later. The [release records](releases.md)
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

For a new installation, start with step 1. If you already installed an update
and restarted Kodi, open the saved list directly and continue at step 5.
Repeat a setup step only if it is incomplete or requires troubleshooting.

1. **Install the verified candidate.** In Kodi choose Add-ons → Install
   from zip file → HomeFX → the newly listed **plugin.video.homefx.development** ZIP.
   Review the source/Unknown sources warning; do not bypass certificate or integrity
   failures. Keep HomeFX Preview and the existing skin installed. This candidate is
   deliberately absent from Install from repository and does not auto-update.
2. **Fully restart Kodi.** Open Video add-ons → **HomeFX Development Video**. Run
   **Test this video add-on's private storage**. Expect permissions, directory,
   SQLite and cleanup to pass. If it fails, stop and return fixed results only.
3. **Connect Development Trakt.** Confirm the own-profile credential-storage notice,
   then authorize privately using the trusted address/code on your TV. Tokens are
   stored unencrypted. The program test's credentials are not reused. No screenshot of a
   code, account page, token, profile path or private list is needed.
4. **Choose personal or liked lists.** Consent to read-only access and select one list
   privately. Expect the saved-choices message. Open **Selected lists / widget sources**,
   then the chosen list. Browse a title and, for a show, its seasons/episodes.
   Rows are metadata with original placeholder artwork, not playable sources.
5. **Assign a skin row separately.** In the existing Arctic Zephyr Reloaded 3.0.3
   Vertical Multi Widget Netflix customization, select this video add-on's chosen
   list folder as the widget source. Labels/menu placement still need device
   confirmation; see [widget setup](widget-setup.md). Selecting a list in HomeFX
   does not create a skin row. Use the full-list folder/context action when the skin
   heading is not clickable. Do not replace working Preview rows until satisfied.
6. **Check restart and navigation.** Fully restart Kodi again. Expect saved selections
   and the candidate row to remain. Check focus, Back, return position and details.
   Record approximate first/cold and immediate/warm row load times. If adding a
   second row, record its effect separately; no speed improvement is presumed.

Directory reads are silent so widget refreshes never display a login/progress/error
dialog. Kodi owns the loading display. Empty, authorization-needed and offline
outcomes use fixed directory status and do not silently substitute demo data.
Cancellation through Kodi and actual skin behavior require this device acceptance.
A widget read may refresh stored credentials automatically; it never initiates login.

**Return only:** installed ZIP filename/checksum, storage and cleanup results,
connected/saved/restarted outcomes, whether the list was empty,
fixed error states, navigation observations and timings. Keep titles/list contents,
identity, tokens, codes, profile paths, raw logs and backups private. Stop after a
failure; do not repeatedly reconnect/refresh to hide it.

## Optional catalogue timing

Choose **Time one catalogue load (reads Trakt lists)** on the main menu to
measure a single load with your current connection. Confirm each run separately.
This reads selected list metadata without watch history. Cancel during loading
to suppress the report. The [timing guide](catalogue-workloads.md#optional-timing-check-on-the-tv)
explains how to compare first and repeat readings and measure normal widget
navigation separately. The check never runs during a widget refresh.

## Limits, updates and removal

No playback, sources, remote list/history writes, Real-Debrid or scrobbling are enabled.
The read-only library may read account settings/watch progress to bind and filter
rows; metadata or an upcoming date never establishes playable availability. Choose
[Continue Watching](continue-widget.md) for unfinished pauses,
[Next aired](selected-next-widget.md) for eligible episodes across selected lists,
or [Upcoming](calendar-widget.md) for the personal calendar. The calendar may
not include every selected show.

To update this candidate, deliberately install its new checksum-named ZIP from the
same source and restart Kodi. Changes to the public app identity use a different
local scope; they do not silently reuse or erase the old identity's credentials.
Use **Disconnect this video add-on locally** before removing it if desired; this
clears its credentials and choices, not the program/Preview profiles. Revoke app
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

The root now includes **Widget folders (choose in your skin)**, **Widget setup help**
and **Device / build information (no network)**. The static folder chooser and help
work without opening account storage or initiating login. Account-bound list/show
choices then lead to the existing terminal content routes. This lets a skin picker
reach cross-season views without relying on a context menu.

Device information reads the installed public build record, source version and
runtime fingerprint, plus sanitized Kodi/Python/active-skin versions. It does not
read account configuration/profile files or test storage/network. The fingerprint
identifies the bundled source/assets, not the ZIP checksum or a signature; installed
runtime files are not rehashed. Never treat this display as an integrity proof.

See the [exact-skin guide](widget-setup.md) and [MVP acceptance checklist](widget-mvp.md).
Choosing lists in HomeFX and assigning skin rows remain separate operations.
