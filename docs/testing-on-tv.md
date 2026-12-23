# TV acceptance for HomeFX

## Development Video on Kodi 21.2

**First check — one saved row after restart.** Keep the working login, saved
lists and Arctic Zephyr Reloaded 3.0.3 layout. The owner already opened a
saved list with over 100 movies in Development Video. The synthetic storage
check and the separate program's account tests also passed. This check asks
whether the skin restores that row and its focus.

1. **Identify the build.** [Compare the TV with the download page](install.md#check-the-installed-video-build)
   in **HomeFX Development Video → Device / build information (no network)**.
   Match the downloaded ZIP separately to the [verified filename](development-video.md#delivery-and-approval).
   Development Video stays at 0.1.0 across manual updates. Its runtime
   fingerprint and the ZIP checksum identify different things. Record
   **Installed runtime files** separately. Use **not run** if the line is absent.
2. **Use one existing list.** Open **Widget folders (choose in your skin) →
   Selected lists → your saved list**. If the row is already assigned,
   leave it in place. Otherwise enter that same list folder in the
   [skin picker](widget-setup.md#real-lists-in-development-video) and choose
   **Use as widget** in a free slot. Wait for the initial rebuild to finish.
3. **Restart and time.** Fully quit and restart Kodi. Time from opening Home
   to the first point when you can navigate the row. Move past the first
   tile, open a movie's details and press Back. Check the focus position.
   Leave Home and immediately return. Time the same row to usable tiles again.
   Both readings include skin work. If the row works but loads slowly,
   try the [single-list timer](catalogue-workloads.md#one-selected-list)
   afterwards. Keep its result separate from both Home readings.
4. **Stop on failure.** If setup reappears, the row is missing, or tiles
   look stale, record the step and [check recovery](#if-several-rows-open-together).
   Keep the original profile and row. Never reconnect or clear data to force a pass.

### One-row result to share

Copy only the fields below. Use `not run` for skipped steps and `timeout` for
an unfinished load. For the source version and fingerprint, record the
values observed on the TV. The [phone worksheet](https://susanto-dev.github.io/homefx/widgets.html#check-a-saved-row-after-restart)
can show a newer download. A blank row alone cannot confirm that the list is empty.

```text
ZIP digest matched (yes / no / unknown) __
Source version __   Runtime fingerprint __
Installed runtime files (match / differ / unavailable / not run) __
Kodi __   Python __   Skin and version __
Saved list opened (yes / no) __   Row restored without setup (yes / no) __
First Home after restart (seconds) __   Immediate Home revisit (seconds) __
Remote during load (responsive / delayed) __   Back (same tile / moved / lost) __
Stopped at step __   Row (usable / empty / missing / stale / unknown) __
Fixed status if shown (busy / limited / offline / unavailable / login required / other) __
Local status (credentials stored / refresh required / refresh in progress / login required / disconnected / unavailable / not run) __
Local Trakt wait (active / none active / no record / unavailable / not run) __
```

Keep titles, list names, account details, codes, URLs, profile paths,
screenshots, backups and logs private. Skip anything you cannot identify safely.

### Check widget setup help

This optional check needs no login or list changes. Use the new checksum-named
[Development Video ZIP](development-video.md#unified-widget-setup-candidate).
If an older build shows one help page, record the chooser as **not run**
and use the [phone guide](widgets.md#use-help-on-the-tv).

1. Open **HomeFX Development Video → Widget setup help**. Compare the
   topics with the phone guide. Check that the text fits or scrolls.
2. Select **Check a row after restart** and press **Back**. Check whether
   the chooser returns with that topic focused. Open **Fix a blank or stale
   row** and confirm it shows guidance without running a storage check.
   Press **Back** to return to the topics.
3. If available, open **Troubleshoot by symptom → Back loses focus**.
   Press **Back** to return to that symptom, then again to return to
   **Troubleshoot by symptom**. Reopen it and check whether **Back loses
   focus** remains highlighted. Press **Back** to return to the topics.
4. Press **Back** to exit. Record only readability, focus and return
   behavior. Time the [saved row](#development-video-on-kodi-212) separately.

### What the offline restart tests cover

[Widget restart tests](../tests/test_widget_restart.py) extract the Development
Video ZIP built with fabricated configuration. Each invocation runs its
`default.py` in a fresh Python process. The test retains the profile and passes
the exact URL from the picker back as a skin would. Kodi controls, time and
provider responses are simulated.

- A 237-movie row spans three provider pages. The same URL works after token
  refresh. Failure on the last provider page leaves both the widget and the
  first browsing page empty with failed directory status. An explicit reopen
  recovers without another login.
- Two processes open the same saved row on one profile. While the first waits
  for a simulated refresh reply, the second returns no tiles and opens no
  connections. The first finishes with 237 tiles. Reopening the row needs
  only GETs. If the account is disconnected or replaced during the wait,
  the late reply cannot restore the old login or overwrite the new one.
- A second process replaces the test account while the third and final
  list page is loading. The original process returns no tiles, including
  those from the first two pages. A fresh folder for the replacement
  account shows only its own 237 movies.
- A second process changes the saved selection while **Personal calendar —
  selected shows only** waits for its calendar reply. The old load fails
  without tiles. Reopening the same row shows one matching episode and
  skips the removed list's items.
- A simulated HTTP 429 on an account settings read starts a shared
  150-second cooldown. Fresh widget invocations during that interval,
  including after access-token expiry, open no connections and keep the
  stored credentials. Local status shows 60 and then 10 seconds remaining
  without extending the wait. Reopening at the deadline refreshes once and restores
  all 237 tiles on the original URL. Another reopen needs no refresh.
- A simulated HTTP 429 on the refresh POST itself leaves local status at
  **login required** even as the wait changes from 140 seconds remaining
  to **none active**. The widget makes no further request after the cooldown.
  A dispatched refresh may have consumed the grant.
- A process exits after sending a simulated refresh but before receiving
  a reply. Local status changes from **refresh in progress** to **login
  required** when the 120-second refresh window expires. Fresh opens of the
  saved row submit no tiles, make no connections and preserve list choices.
  This window is separate from a service cooldown.
- Changing only the Trakt client ID or redirect URI gives **disconnected**
  in a separate local scope. Restoring the original test build brings back
  the same 237 tiles without another login.
- The first and last browsing pages match the widget. After disconnect and a
  replacement login, old widget, page and detail links cannot expose the new
  account's list items even when the provider IDs match.
- Two lists with the same name share a movie, then share a show with the
  same numeric ID instead. Reopening **Shared** and **Only in one list**
  reflects the change. The movie's old **Show containing lists** link from
  Shared no longer opens.
- The [show dashboard](show-dashboard.md) reads two overlapping lists and
  checks watched progress once per distinct show. A failed history read for
  the second show leaves the whole row empty. Reopening the same URL restores
  both shows. The test follows a saved season link through to episode details.
  Removing the show's only list makes those links unavailable without reading
  that show's history. Replacing the account stops the old links at the account
  check, even when the new account has the same show IDs.
- The personal calendar shows three episodes. Its selected-shows row shows
  two, then one after saving a different list selection. The same saved row
  follows that change. Removed episodes lose their selected detail and season
  links without a history read, while the personal calendar still shows them.
  After account replacement, old links for both rows, details and seasons
  stop before reading lists or calendar entries.
- Directory refresh stays silent with disk caching disabled. The tests check
  links for private fixture text and the temporary profile for movie titles.

The 150 seconds come from the fixture's Retry-After header. Never induce
rate limits or change the clock on a real device to reproduce these cases.

The tests supply the saved URL and control when the two processes overlap.
Only the TV check can establish how the skin restores and schedules rows,
how the remote behaves and how long real rows take to load. Keep the
current login for that check.

Separate [refresh tests](../tests/test_refresh_deadlines.py) reopen temporary
Trakt and inactive Real-Debrid stores with simulated HTTP. If a local cooldown
blocks the request while time runs out or cancellation arrives, the next open
after the cooldown can refresh once. If the same interruption happens while
recording a server 429 after the refresh POST, reopening requires sign-in.
Neither test contacts a service.

## Follow-up checks once the row works

- Try a second row and record the same timings. Compare [Shared and All](selected-catalogue.md)
  if two selected lists overlap. From **Shared** and **Only in one list**,
  choose **Show containing lists**. Expect at least two folders for a shared
  title and one for a title in only one selected list. If names match, use
  the Personal or Liked label and selection number to open the intended list.
- In **Titles across selected lists**, save one [movie release or show
  premiere row](selected-catalogue.md#separate-movies-and-shows-01740) in a
  free slot. Keep any mixed row. After restart, check the row still contains
  only the chosen kind of title and follows UTC date order. Upcoming dates
  run soonest first. Past dates run newest first. A show premiere refers
  to the start of the series.
- For [Upcoming episodes](calendar-widget.md#short-tv-check), compare
  **Personal calendar — selected shows only** with the full calendar over
  the same seven UTC dates. Save the filtered row in a free slot. After
  restart, check each tile appears in the full calendar and belongs to a
  selected show. Missing episodes do not rule out future airings. Skip **Browse
  seasons** unless you choose to read watch history.
- Try [local matching](selected-catalogue.md#search-with-the-keyboard) and
  [page shortcuts](paged-browsing.md). On builds with **Filter results…**,
  try **Upcoming — soonest first** if present. Check movie release and
  show premiere dates in UTC. A show premiering later today can appear
  here. Try **Go to page…** for more than 60 matches, open details and
  check your position on return. Opening a containing list ends the search. Skip season browsing unless you want
  to read history.
- For a slow row, compare the optional [catalogue read timing](catalogue-workloads.md#optional-timing-check-on-the-tv)
  with time to usable tiles. The two measurements cover different work.
- If you choose to read history, compare one [movie filter](combined-movies.md)
  and one [show tile](show-dashboard.md) against known progress. Enter a season,
  press Back and check focus. Record unavailable history separately from no matches.
- Check [Trakt search](title-search.md#smallest-tv-check), including keyboard
  cancellation, later pages and focus when starting a fresh search.
- Test [Preview repository updates](#repository-update-checkpoint) separately.
  Preview uses synthetic data and cannot validate account reads.

### Check one interactive view

After the [one-row check](#development-video-on-kodi-212) passes, pick **one**
task on the installed Development Video build. Keep the saved row, login and
list choices unchanged. Skip unavailable actions. Stop on a login prompt,
failed load or service wait and [check recovery](#if-several-rows-open-together).
Do not repeat a load to force a match.

- **Find a title without reading history.** Choose [Search one saved list
  (local match)](selected-catalogue.md#search-one-saved-list). Pick the
  working list by saved position and name. HomeFX fetches titles from Trakt
  and keeps the query on the device. The separate movie and show **Trakt
  metadata** searches send the query to Trakt. Skip those for this check.
- **Check a calendar date.** Choose **Browse episode calendar by day (UTC)**
  and select the personal calendar. Try a populated day if available. A
  zero means no qualifying episodes in that snapshot. It cannot establish
  that a show has no upcoming episodes.
- **Compare progress only with permission to read history.** Choose **Compare
  movie progress**, **Compare show progress** or **Browse unwatched episodes
  by show**. Compare one group with the corresponding row you already saw.
  **Next** follows story order. **Continue** follows dated pauses. They can
  point to different episodes. **Find in Continue watching** also reads
  history and includes pauses outside selected lists.

Open a result past the first one if possible. Press **Back** and check the
highlight. For a calendar or progress group, press **Back** again and check
the date or group. Navigation reuses one snapshot. The saved row refreshes
independently, so changed results alone do not prove a fault.

Share only these categories. Omit search text, titles, account information,
progress values, screenshots and logs.

```text
Task (list / calendar / movies / shows / episodes / not run) __
Load (results / empty / stopped / not run) __
Back to item (same / moved / lost / not run) __
Back to date or group (same / moved / lost / not run) __
Existing row (consistent / differs / not compared) __
```

### If several rows open together

Widget refreshes stay silent. A blank or stale row alone cannot establish
whether a filter matched anything. Open **Local connection status (no network)**
in Development Video and confirm the local storage check. Check that the
guidance below the status matches the [phone recovery steps](widgets.md#check-the-local-connection).
Older builds may show just the status and network notice. Record a missing
**Local Trakt wait** line as **not run**.

If you see seconds remaining or **more than one hour**, record **active**.
Pause all row and timer checks. Reopen local status later for a fresh reading.
For **no record**, check the profile and build. A new profile can have no
record. For **unavailable**, pause online checks and check local status later.
**None active** only describes this profile at the time of the check.
Honor any wait from Trakt even if the line is absent. Never provoke a service
limit to test this.

- **credentials stored** can appear even after access expires. When you
  are sure of the account and any wait has passed,
  [check the affected folder once](widgets.md#check-which-lists-the-row-uses)
  and record whether it recovered.
- **refresh in progress** can mean several rows are
  [sharing one refresh](widget-load.md). Let it finish. An interrupted
  exchange may leave **login required** even after a cooldown ends.
- **login required** or an unexpected **disconnected** is a stopping point.
  After an update, check the Kodi profile and, if you kept the downloads,
  [compare the Trakt app identities](release-preparation.md#check-a-development-video-update-offline).
  Matching runtime fingerprints alone cannot confirm them.

If a list is missing, [decline any change to saved choices](widgets.md#before-changing-saved-lists).
Keep the profile intact. Never confirm account replacement, disconnect or
clear storage to retry a widget. Starting a confirmed replacement removes
the original login. Report only the fixed status, timing and step.

## Earlier Preview checks and device history

The remaining sections preserve previous test plans and observations. Follow
the short check above for current acceptance. Earlier setup and storage steps
are for historical comparison or targeted troubleshooting.

Record device, embedded Python, skin and widget-configuration component versions,
package SHA-256, steps, expected/observed behavior and elapsed load times.

Use the [short activation handoff checklist](activation-checklist.md) to track the
next evidence and owner input. It summarizes these gates without enabling live routes.

### Start here: bounded read-only journey

1. **Published package first:** follow the repository installation/update steps below.
   Expected: Kodi reports the advertised video/repository versions; old widget
   shortcuts still open. Record versions and whether installation/update succeeded.
2. **Local capability next:** open Device readiness, then Test private storage.
   Expected: safe capability fields and fixed storage/cleanup results. Cancel the
   storage prompt once before running it; cancellation must not perform the test.
3. **Current preview navigation:** select two demo lists in HomeFX, then configure
   their rows separately in the existing skin. Check thumbnail focus, Back and return
   position, opening the full-list folder when the heading cannot be clicked, and
   title/season browsing. Cancel selection once; previous choices must remain. Record
   first-open and immediate-reopen load times. Restart Kodi and check selections and
   saved widget paths again. Existing detailed checks below remain applicable.
4. **Blocked until activation gates:** registered identity/redirect verification,
   explicit owner authorization, and the [account gates](account-setup.md) precede
   any real login. Then repeat selection, row configuration, details and restart
   checks with one personal and one liked list. Check loading, empty, offline,
   authorization-needed and cancellation outcomes without remote writes. Never
   label the live step passed from synthetic or cloud tests.

Return only versions, fixed result/error categories, success/failure of the steps,
focus/Back/return-position observations and cold/warm timings. Do not send tokens,
device codes, private title/list contents, history, profile paths, screenshots with
private information, unredacted logs or a Kodi backup. No playback, Real-Debrid or
scrobbling acceptance is part of this milestone.

## Current device candidate and timing record

For the current Development Video test, use the [one-row result](#one-row-result-to-share)
above. For public Preview, see the [verified releases](releases.md#verified-publications-through-pr-98)
and [installation guide](install.md). Keep the existing skin and saved routes.

### Historical Preview timing plan for 0.17.3

On 13 November 2026, the hosted index and ZIP/checksum pairs matched the
inventory for Preview 0.17.3 and repository 0.2.0. The target was Kodi 21.2,
Arctic Zephyr Reloaded 3.0.3, Vertical Multi Widget Netflix. The planned
check covered synthetic navigation, local persistence and an optional
storage probe. The download check established hosted bytes only.

For the historical demo comparison, the plan called for three trials for
one demo row, then two selected-list rows plus Continue watching, Next aired and
Upcoming. For each trial restart Kodi, time from opening the home screen until
all configured HomeFX rows visibly finish loading, then leave and immediately
reopen the home screen and time again. Label these **first open after restart**
and **immediate reopen**; they are observable timings, not proof of cache misses
or hits. Record loading failure/timeout rather than silently dropping a trial.
Also note whether focus responds while rows load, Back returns promptly, and the
previous selection is retained. No target latency or improvement is claimed yet.

| Layout | Trial | First open (seconds) | Immediate reopen (seconds) | Focus / Back / return position |
|---|---|---|---|---|
| One demo row | 1–3, one record each | Not measured | Not measured | Not observed |
| Five rows as above | 1–3, one record each | Not measured | Not measured | Not observed |

Synthetic Preview rows make no Trakt requests. The timing plan cannot establish
live service latency, request counts or the effect of caching. For a real
row, keep the current login and follow the [Development Video check](#development-video-on-kodi-212).
No playback, remote writes, Real-Debrid or skin replacement is involved.

## Observed device diagnostics and 0.17.3 rerun

The owner supplied diagnostic results from the TV: **HomeFX 0.17.2**, **HomeFX
repository 0.2.0**, **Kodi 21.2** and **Python 3.11.7**. This confirms the embedded
Python version on that device. The visible readiness report contained only those
version fields; SQLite and TLS capability results were not visible and cannot be
inferred. The storage check reported:

| Result | Observed on 0.17.2 |
|---|---|
| Private file permissions | failed |
| SQLite commit/rollback | not run |
| Temporary cleanup | passed |
| Overall | not passed |

The subsequent 0.17.3 rerun displayed **Failure stage: directory permissions**,
with private permissions failed, SQLite not run, cleanup passed and overall not
passed. The complete storage report was visible. This narrows the failing check;
it does not prove the underlying filesystem cause, readiness scrolling/Back behavior
or SQLite/TLS capability results. SQLite was not reached, so this is not evidence
of a SQLite transaction failure. The owner also reported manually installing the
video ZIP after an expected automatic update did not appear; repository-first
upgrade and automatic update acceptance remain unverified.

The 0.17.4 rerun passed, including cleanup, with no failure stage. The original
procedure is preserved below for investigating a recurrence:

1. Open **Device readiness**. Check that the remote can scroll through the complete
   report and Back returns to HomeFX. Record versions and fixed capability fields,
   including unavailable results.
2. Open **Test private storage** and cancel once; no test should run. Reopen and
   confirm the synthetic test, then scroll through the result.
3. Return **Private file permissions**, **SQLite commit/rollback**, **Temporary
   cleanup**, **Overall**, **Failure stage** and **Directory check** exactly as displayed. A failed
   result remains a blocker, even when cleanup passes. Do not infer a root cause
   from the stage label alone.

Do not change permissions, clear Kodi data, delete unfamiliar files or send paths,
logs, tokens or backups. No new screenshot is required. This synthetic test does not establish account
storage or live service behavior.

## Repository update checkpoint

Use a disposable Kodi installation with its own add-ons, profile and skin
settings. Keep the working Development installation untouched. Start with an
already installed, verified Preview release. If no newer release is available,
record the baseline and wait. Leave the device clock and update policy alone.

1. **Save a baseline.** Record Preview and repository versions in **Device readiness**.
   Select **My movie list** and **Weekend movies** in **Select demo widget lists**.
   From Weekend movies, add **Tomorrow's Orchard** to My movie list and mark
   **The Lantern Harbour** watched. These changes affect only local demo data.
2. **Save the original shortcuts.** In the skin picker, choose
   **HomeFX Preview → Widget sources → My movie list**.
   From the Weekend movies context menu, open **Released unwatched titles**.
   If the skin allows, save that filtered folder too. Confirm it includes
   **A Map of Quiet Stars** and excludes both the watched and upcoming movies.
   Restart and check both shortcuts before updating. Record any filter the skin
   cannot save as untested.
3. **Check the source.** Keep **HomeFX Preview Repository** 0.2.0 enabled.
   For a manual update, follow the [version chooser steps](install.md#preview-repository-updates).
   Record whether the chosen version explicitly names that repository. A video
   ZIP install or a successful index refresh alone leaves that origin unverified.
4. **Restart and compare.** Fully quit Kodi, reopen it and confirm the new
   installed version. Open the original shortcuts before editing them. Check
   the saved movie, watched override, both list selections and filter results.
   Open a tile, press Back and check where focus returns. If a shortcut fails,
   compare the same folder inside Preview and keep the original shortcut intact.

Record manual and automatic updates separately. To verify automatic updates,
observe a newer release install without manual selection while Kodi can reach
the repository and Kodi's global and per-add-on settings permit it.
Kodi's default 24-hour recheck interval gives no deadline for installation.
Share only versions, source confirmation, update method and step outcomes.
Omit URLs and logs.

## 0.17.1 repair acceptance — after verified publication

The 0.17.1 repair is included in the published 0.17.2 candidate. Update through the
repository, retaining saved widget routes and demo selections. While opening the
root, a selected-list folder and a season folder, press Back/cancel during loading.
Expected: no error modal, no continued row production after Kodi rejects submission,
and the listing is not reported as successfully complete. Reopen each folder and
check all expected titles return, then check focus, Back and return position in the
existing skin. Fast synthetic folders may finish before cancellation: record **not
exercised** rather than pass in that case. Do not infer that previously submitted
rows disappear atomically. Repeat the timing protocol above without claiming speed
improvement from cloud tests. All live-account activation gates remain unchanged.

## 0.17.2 local-edit acceptance — after verified publication

Restart Kodi after updating, then confirm existing selections, watched overrides,
saved movies and widget routes are retained. Select lists, mark a title watched,
add/remove a saved movie and cancel each dialog once. Expected: unrelated changes
remain, cancellation changes nothing, and confirmed reset deliberately restores all
defaults. If two invocations can be exercised safely, leave list selection open,
make a watched/movie change from another invocation, then finish selection: all
non-conflicting changes must persist after restart. A busy/save failure must not
show an update-success notification. Return only fixed outcomes and timings, not
profile files. Synthetic checks do not establish actual SQLite locking on Android.

## Detailed preview checks

1. After the reviewed Pages deployment and HTTP check, use Kodi Settings → File
   manager → Add source: `https://susanto-dev.github.io/homefx/`, named HomeFX.
   Open Add-ons → Install from zip file → HomeFX → `repository.homefx-0.2.0.zip`.
   Review any Unknown sources prompt. Then use Install from repository → HomeFX
   Preview Repository → Video add-ons → HomeFX Preview to install the version offered by the verified repository.
   If File manager listing fails, record it and transfer the repository ZIP manually.
   The separate video ZIP is an alternate manual installation, not the repository.
2. Open Video add-ons → HomeFX Preview. Confirm every title is fictional and clicks
   never start playback or ask for account credentials.
3. Open Widget setup. Confirm both guidance pages appear without account prompts,
   profile access or playback. Select demo widget lists. Deselect/reselect lists;
   confirm the root reflects it. Follow [widget setup](widget-setup.md).
4. In the skin's home-menu/widget configuration, browse Video add-ons → HomeFX
   Preview and choose a list folder. Repeat for another list, Continue watching,
   Next aired unwatched episodes, and Upcoming episodes. Menu wording may vary.
5. Check thumbnail/poster rendering, row scrolling, focus, Back navigation, and cold
   versus warm load times. The same original placeholder art is used on all titles.
6. Open My series → Signals from the Garden. Confirm six episodes in order with
   watched, resume, unwatched and future statuses. Episode 2 is unfinished; episode
   3 is watched; episode 4 is the following aired unwatched item.
7. Open the context menu (long-press OK if supported, or the remote menu button).
   Mark episode 2 watched: Next episodes should become episode 4 after refresh.
   Try movie search, Information, Similar movies and the episode continuation preview.
   Repeat from home widgets; note any stale widget needing a skin refresh.
8. Click an upcoming movie and a released movie: both explain demo limitations.
   Browse the full list from HomeFX. Record whether this skin also permits a clickable
   widget title or needs a separate menu/submenu shortcut; do not assume support.
9. Open Trakt connection setup. Confirm it only shows guidance and neither asks for
   credentials nor starts a login.
10. Add a released and a future movie to My movie list through the context menu.
    Add the same movie twice: it should appear once. Cancel removal, then confirm
    removal. Enable this fourth list in list selection if an older profile hides it.
11. From a show or episode context menu, browse aired unwatched episodes. Verify
    unfinished episodes remain, watched/future episodes are excluded, and All episodes
    restores the full narrative list. Check both folder navigation and saved widgets.
12. Restart Kodi and verify demo selections/overrides persist. Reset demo data and
   verify the original states return and the saved movie list is empty. Check empty search and cancellation behavior.

Playback/subtitle/resume/scrobbling acceptance is DEFERRED, not passed. The displayed
resume values are synthetic, not a functional player integration. Real Trakt lists,
Add to Trakt list, login and recommendations are also deferred. Do not send a full
Kodi backup or unredacted logs; provide only minimal sanitized evidence.

## Device readiness report

Open **Device readiness** from the HomeFX root. Record the displayed safe version and
capability fields, including the HomeFX repository version, alongside the package
checksum and observed UI behavior. A missing repository must read **not installed**;
a failed/invalid local presence or version probe must read **unavailable**. Installing
the repository separately should change the displayed result after reopening the screen.
Neither result proves an index refresh or upgrade succeeded. The report
must not ask for credentials, access the network, create account storage, show profile
paths or claim live integration passed. Missing capability should appear as unavailable
without preventing normal demo navigation. No full backup or unredacted log is needed.

Use this report to plan the first registered-app/device test, not as a substitute for
it. TLS certificate availability, SQLite import and add-on presence do not establish
Trakt authorization, playback handoff, subtitles, resume or scrobbling.

## Browsing and widget checks for 0.6

- Open Widget sources and select two list folders in the installed skin. Check the
  content endpoints contain titles only, with no settings rows inside widgets.
- Use a list folder's context menu to open All, Unwatched, Released unwatched and
  Upcoming. Unfinished released titles should remain first; a date is not a source.
- Add Tomorrow's Orchard to My movie list and open Upcoming saved movies. Remove it
  and confirm the empty view opens quietly, without a repeated modal dialog.
- Open Browse seasons from a series or episode menu. Check season counts and enter
  a season; switching All / Aired unwatched must preserve that season scope.
- Mark an episode watched, refresh, and verify counts and filtered views change.
  Restart and confirm the previous local selections and saved movies remain intact.

These are pending device checks, not a report of successful TV testing.

After upgrading from 0.5, reopen existing Continue watching, Next episodes and
Upcoming widget shortcuts before recreating them; legacy empty identifier parameters
must remain compatible.

## Playback setup guidance (0.7)

Open Playback and Real-Debrid setup from the root. It should explain title metadata,
authorized sources and inactive provider integration, without asking for credentials
or starting media. Existing movie/episode clicks must still show demo information.
There is no real account login or source input field to test in this version.
Follow the separate [playback plan](playback-plan.md) before any future live experiment.

## Experimental repository acceptance (0.2.0 repository / current video)

Status: NOT RUN. Record the deployed revision, exact ZIP checksums and the HTTP-check
result separately from device observations. Confirm Kodi can browse the source URL,
install the repository bootstrap, refresh its index and install the video add-on.
No skin package is supplied; keep the existing skin installed separately.

Use the [repository update checkpoint](#repository-update-checkpoint) for the
device check. Verify separately that the index advertises only current versions
and older ZIPs remain at their immutable paths. Use controlled local artifacts
for checksum rejection tests. Never change the public channel to simulate an error.

The [offline Preview rehearsal](../tests/test_preview_restart.py) opens synthetic
demo JSON and saved URLs from the format used in 0.17.1 and 0.17.4. Each
invocation runs the extracted current build in a fresh process. It checks
saved lists and filters, then verifies that the first edit creates the SQLite
lock file while browsing and cancellation leave it absent. No archived Python
code runs. Compatibility with an existing lock database, Kodi installation,
repository origin, automatic updates and skin behavior remain unverified.

**Rollback remains unverified.** [Audit the reverse move](release-preparation.md#audit-an-upgrade-or-rollback-path-offline)
before a separate disposable test. An older build may lack a saved route or
reject newer profile data. Never downgrade a working profile to test updates.

Do not mark this section passed because a build, deployment or HTTP check succeeded.
Live accounts, real title recommendations, playable sources, next-episode playback,
subtitles, resume and scrobbling remain deferred pending their separate activation gates.


## Explicit private-storage check

Open **Test private storage** from the HomeFX root and review its confirmation. This
separate action creates synthetic temporary files inside the add-on profile, checks
private permissions and SQLite commit/rollback, then removes its own temporary files.
It does not read account databases, contact services or start playback. Cancelling
before the check must leave the profile untouched. Existing **Device readiness**
continues to avoid profile access.

Record only the fixed result labels, HomeFX/Kodi versions and whether cleanup passed.
A failure must not be reported as account-storage acceptance. An empty profile
directory may remain when the profile did not exist before. Do not share profile
paths, backups or credentials. A pass is a local synthetic check, not proof of token
refresh recovery, account authorization, cross-device quotas or protection from
other code running as Kodi. These remain separate tests.

## Inactive account-bound route acceptance (0.16)

Do not attempt these live steps before registration, explicit authorization and
account/device gates. Then verify a saved personal/liked widget survives restart
and refresh, fails safely for another account, and does not rebind after list
reordering/deselection. Clear/disconnect must invalidate the old reference; choose
new sources after reconnecting. Test title and episode metadata actions without
playback, and a full-list shortcut when the heading cannot be clicked.

Include account/selection changes around directory submission. Failed completion
must not be assumed to clear skin-held rows: record actual stale-row behavior,
Back/return position and cancellation, and resolve it before public activation.
Return only fixed outcomes/timings, not URLs, private names, contents or profile data.

## Episode view acceptance after activation gates (0.17)

In the existing skin, open a season folder and check the independent count labels.
Use its context action to open Aired unwatched episodes: only known-unwatched aired
items should appear, with unfinished items first. Check the displayed percentage
without expecting playable media or functional seek/resume. Open metadata details,
return, and check focus/position. Switch to All episodes and confirm narrative order.
For an empty filtered folder, Back must return to the season folder, where All
is available. Check old saved episode URLs still use All after upgrade/restart.
Do not share private episode/list names or watched history; return fixed outcomes
and timing/focus observations only. These live checks remain NOT RUN.
