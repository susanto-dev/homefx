# Set up HomeFX widgets on your TV

**Start with one saved list in a free slot.** HomeFX supplies the folder.
Your skin puts it on Home. Anyone looking at the TV can see the row.

Want instructions on the TV? [Open widget help](#use-help-on-the-tv).
Already have a row? [Check it after restart](#check-a-saved-row-after-restart).
Find a saved list [by name](#find-a-saved-list-by-name) or
[by a title it contains](#find-a-list-by-title).

[Jump to searches, progress and troubleshooting](#find-the-right-check).

## Open your list first

1. Open **Video add-ons → HomeFX Development Video**. Already connected?
   Keep your login and selections. For first setup, see the
   [installation guide](https://susanto-dev.github.io/homefx/install.html).
2. Open **Widget folders (choose in your skin) → Selected lists → your saved list**.
   If you have no list yet, use **Choose personal or liked lists** in the
   add-on menu first.
3. Check that you see the expected titles. [Add one row](#add-one-row)
   using this same folder in the skin.

**Two lists look alike?** On newer builds, if two saved names match,
every folder in **Selected lists** gets a number such as **List 2 — Name**.
Match it to the [saved number in the chooser](#before-changing-saved-lists)
or the single-list timer. Numbers can change when you reorder lists.
Your saved row stays with the original list and account.

### Use help on the TV

Open **HomeFX Development Video → Widget setup help**. Choose a topic
with the remote. Help works offline, leaves your account untouched and
never edits your skin.

- **Set up a saved list row** walks you through the [skin picker](#add-one-row).
- **Choose a folder and check history use** explains [which rows read history](#choose-a-row).
- **Check a row after restart** goes with the [timing sheet](#check-a-saved-row-after-restart).
- **Fix a blank or stale row** explains [where to check status](#check-the-local-connection).
- **Troubleshoot by symptom** opens a second menu on newer builds.

Choose the symptom closest to what you see. Help only displays instructions.
It never opens your profile, checks your account or starts a repair.

- **Missing list or blank row** — [Check the row’s source](#check-which-lists-the-row-uses) before changing saved choices.
- **Slow row or service wait** — [Check the shared wait](#check-the-local-connection) before loading another row.
- **Unexpected sign-in** — Keep your login and [check the local connection](#check-the-local-connection).
- **Wrong titles or progress** — [Match the row to its folder](#choose-a-row). Account-wide results can include titles outside your lists.
- **Back loses focus** — [Check the remote](#check-the-remote) and note which tile is highlighted when you return.

Press **Back** to return to the symptoms, again for the topics and once
more to exit. Reopening **Troubleshoot by symptom** during the same visit
should highlight your last symptom. If your build lacks this topic, use
the links above or [check for a Development Video update](https://susanto-dev.github.io/homefx/install.html#development-zip-updates).

### Find a saved list by name

On newer Development Video builds, choose **Find saved list by name (local match)**.
Type part of the list name, up to 128 characters including spaces. HomeFX
fetches the list names from Trakt and matches them on your device, ignoring
case. Cancel or leave the box blank to exit without a request.

Choose **Change search** after a miss or below the matches. Type
a different name to search the same list names without another fetch.
Cancelling the replacement keyboard exits this finder.

Pick a match by saved position and name. Choose **Browse titles (20 per page)**,
**Browse shows** or **Movie progress views (reads Trakt history)**. Press **Back**
from these choices to return to the matches. Finding names alone reads no
titles or history. To [add a row](#add-one-row), use the saved list in your
skin picker.

### Find a list by title

1. In the Development Video menu, choose **Search selected lists (local match)**.
   Type part of a title. HomeFX fetches your selected lists from Trakt and
   keeps the text you type on the device. On newer builds, choose **Filter
   results… → Upcoming — soonest first** to find the next movie release or
   show premiere. Dates use UTC. Empty groups are hidden.
2. Select a result → **Show containing lists**. This ends the search and
   checks which lists still contain the title. Open the list you want.
3. In the skin picker, choose that list under **Widget folders → Selected
   lists**. You cannot save a search dialog as a row.

Already know the list? On newer Development Video builds choose **Search
one saved list (local match)**. Type part of the title, then pick by saved
position and name. HomeFX checks the list names with Trakt and loads titles
only from your choice. This works even with more than five lists saved.
Select a match to read details. Use step 3 above to save the list as a row.

In either local search, if both movies and shows are coming up, choose
**Upcoming movies** or **Upcoming shows** under **Filter results…**. If
both kinds have already come out, choose **Released movies** or
**Released shows**. Switching filters uses the same results without
contacting Trakt again.

**Search movies (Trakt metadata)** and **Search shows (Trakt metadata)**
send your query to Trakt. Use them for [title details](https://github.com/susanto-dev/homefx/blob/main/docs/title-search.md)
even when the title is outside your lists.

## Add one row

Keep your current skin. If it has no widget editor, open the folder in
HomeFX Development Video instead. The English labels below describe one
vertical multi-widget layout on Kodi 21.2. They vary by skin and language
and still need checking on the TV.

1. Go to **Skin settings → Home → Customise home menu**.
2. Select the menu item for your row. Open **Widgets** and choose a free
   slot, such as **Widget 1**. Select **Widget 1** again inside that slot.
3. Open **Video Library → Video Add-On → HomeFX Development Video**.
4. Enter **Widget folders → Selected lists → your saved list**.
   Choose **Use as widget** inside the folder containing titles.
5. Go back to Home. Let the skin rebuild, then select your menu item.
   Look for the row and [check the remote](#check-the-remote).
   **Widget aspect** adjusts the tile shape.

**Trying HomeFX Preview?** Use **Select demo widget lists** in Preview.
In the skin picker, follow **HomeFX Preview → Widget sources → demo list or
view**. Choose **Use as widget** there. Preview uses synthetic titles.

## Find the right check

Use the **HomeFX Development Video** main menu to explore a snapshot.
Reopen it to refresh. For a row that refreshes on Home, [choose a folder](#choose-a-row)
and [save it in your skin](#add-one-row).

**Without watch history**

- [Find a saved list by name](#find-a-saved-list-by-name) using list names alone.
- [Search one or several lists by title](#find-a-list-by-title). Local matching
  fetches titles from Trakt and keeps your query on the device.
- [Check a release or premiere](#choose-a-date-row) using saved lists.
- [See episodes by day](#check-one-day-of-the-episode-calendar) on the personal
  calendar. Only the selected shows option also reads your lists.

**With Trakt history**

- [Compare movie groups](#compare-movie-progress-before-choosing-a-row)
  across saved lists.
- [Compare shows](#compare-show-progress-before-choosing-a-row) by watched
  counts, pauses or upcoming episodes.
- [Find the next unwatched episode](#find-the-next-unwatched-episode-of-a-show)
  in story order. It can differ from the latest pause.
- [Find a paused title](#find-a-paused-title) anywhere on the account,
  including outside your lists.

**If a row stops working**

1. [Check for a wait or login issue offline](#check-the-local-connection).
2. Once any wait ends and the account is correct, [check the row’s source](#check-which-lists-the-row-uses).
3. [Review saved positions](#before-changing-saved-lists) before editing choices.
   For a slow row or a heading that won’t open, [try the row fixes](#fix-a-row).

## Choose a row

Once your first row works, try another free slot. Start in **Widget folders**
and enter the final view before choosing **Use as widget**. Each refresh
can contact Trakt. If you cancel while HomeFX prepares a row, it discards
the unfinished row.

**If Kodi shuts down during an account check**

- **List choices.** If HomeFX detects shutdown before saving, your previous
  choices stay in place. A selection already saved in this Kodi profile
  still stands, even if you missed the confirmation.
- **Widget rows.** Before HomeFX sends the row to Kodi in one batch, it can
  discard the whole row. Once Kodi has received the batch, HomeFX marks the
  refresh unsuccessful but cannot take the items back. Your skin may still
  show a row. Reopen the folder after restart to check its contents.
- **Details and search.** HomeFX skips the next dialog or folder when it
  detects shutdown, including error messages. Opening a tile’s details
  leaves the parent row alone.

**Without reading watch history**

- **Selected lists → your saved list** shows movies and shows from one list.
  Opening a show's seasons can read history.
- **Titles across selected lists** combines your saved lists.
  [Choose a movie or show date row](#choose-a-date-row).
- **Upcoming episodes (personal calendar)** covers the next seven UTC dates
  starting today. Choose the full calendar or **Personal calendar — selected
  shows only**. A selected show can be missing from Trakt's personal calendar.

**Reads watch history**

- **Continue watching** includes pauses outside your lists. Choose **this
  account** for a mixed row, **movies only** or **episodes only**.
- **Movie progress → saved list → view** filters one list. For several lists
  try **Movies across selected lists → Released unwatched movies**.
- **Shows and episodes → saved list → show** offers views for one show.
  To pin a season, enter **Seasons and episodes** and then the season.
- **Show progress across selected lists → In progress** gives one tile per
  qualifying show. Choose **All** to include shows with unknown progress.
- **Episodes across selected lists** offers **Continue watching episodes**,
  recent aired episodes and rolling date windows. **Next aired unwatched
  episode** picks one per show in story order. An existing **Next aired
  episodes** row can stay in place.

See the [full folder names and scopes](https://github.com/susanto-dev/homefx/blob/main/docs/widget-setup.md#other-real-widget-folders).

### Compare movie progress before choosing a row

On newer builds, open **Compare movie progress (reads Trakt history)** from
the Development Video main menu. Confirm to load your saved lists, watched
movies and pauses. Pick a group to browse up to 20 movies per page. Open
a title for its watched status, release date and any unfinished progress.
Press **Back** twice to choose another group from the same snapshot.

Use **Find in this group…** to search all pages of the current group by
title. The query stays local. Press **Back** from the matches to return
to the page where you started. To save a row, use **Movies across selected
lists** in **Widget folders**.

### Find the next unwatched episode of a show

On newer builds, choose **Browse unwatched episodes by show (reads Trakt
history)** on the main menu. Confirm to load regular seasons and progress
across your selected lists. Pick a show for story order, **Next** for one
episode per show or **Continue** for dated partial pauses. Only aired
episodes known to be unwatched qualify. If a show has several seasons
with qualifying episodes, use **Go to season…** to jump to the first
such episode in a season.

Use **Find in this group…** to search all pages of the group by show or
episode title. The query stays local. Press **Back** from the matches to
return to the original page. Reopen the browser to refresh. For a home row,
choose a view under **Episodes across selected lists** in **Widget folders**.

### Compare show progress before choosing a row

On newer builds, open **Compare show progress (reads Trakt history)** from
the Development Video main menu. Confirm to load your selected shows,
regular seasons, watched progress and pauses. This can take many requests.
Pick a group, then a show for its counts. Press **Back** twice to choose
another group without loading everything again. Reopen the comparison for
fresh results. To save your preferred row, use **Show progress across
selected lists** in **Widget folders**.

### Find a paused title

On newer Development Video builds, open **Find in Continue watching (reads
Trakt history)** from the main menu. Choose movies, episodes or both.
Type part of the movie or episode title. The query stays on the device.
HomeFX reads pauses across the account, including outside your saved
lists. Cancel the scope or leave the keyboard blank to exit before any
request. Open a match to check the pause time and percentage. Press
**Back** to return to that match. Playback stays disabled.

### Check one day of the episode calendar

On newer builds, open **Browse episode calendar by day (UTC)** from the
Development Video main menu. Choose the personal calendar or narrow it to
selected shows. Pick a date to see the remaining episodes in air-time
order. When episodes are available, **Find in this week…** searches all
seven dates by show or episode title. HomeFX keeps the search local and
discards the query. Browse 20 episodes per page or use **Go to page…**
when there are more than 60. Open a title for details and press **Back**
twice to return to the dates. Reopen the action for a fresh snapshot.
To save the row, use
**Upcoming episodes (personal calendar)** under **Widget folders**.

### Choose a date row

Open **Titles across selected lists** on the Development Video main menu
or under **Widget folders** on older builds. Dates use UTC. A show premiere
is the start of the series.

- For future dates, choose **Upcoming movies — soonest first** or
  **Upcoming show premieres — soonest first**.
- For past and current dates, choose **Released movies — newest first** or
  **Premiered shows — newest first**.
- **Date unknown** holds movies and shows without usable dates.

For optional counts, choose **Time one catalogue load (reads Trakt lists)**
on the main menu. Confirm only if you want to fetch your selected lists
without watch history. Check **Movies** or **Shows** for upcoming titles.
Older reports may omit these counts. A release date alone cannot establish
playback availability.

### Keep a row after an update

Keep the same Kodi profile, Trakt account and saved rows. Older builds may
lack newer filters. If a row looks different, [check the connection](#check-the-local-connection)
before editing the skin.

## Check the remote

1. Move several tiles along the row. Open movie details, press **Back**
   and check where focus returns. Expect metadata and placeholder art.
   HomeFX does not play titles or write to Trakt.
2. Reopen the picker and cancel without saving. Check that the row survives.

## Check a saved row after restart

Use one **Selected lists** row in Development Video. Keep the same login,
profile and skin. Before timing, open **Device / build information (no network)**
and [check the build](https://susanto-dev.github.io/homefx/install.html#check-the-installed-video-build).
If this phone guide shows **Current Development Video download**, compare
the TV's source version and full runtime fingerprint here. For an older ZIP,
use the reference you saved with that download. On newer builds, also
check **Installed runtime files**. Stop if a build check fails or is unavailable.

Open the [saved list](#open-your-list-first). Continue only if it opens.
Skip progress views and seasons. Reading history is optional and separate.

1. Fully quit and restart Kodi. Start timing when Home opens. Stop when
   you can move along the row. Notice whether the remote responds during loading.
2. Move past the first tile. Open a movie's details and press **Back**.
   Check whether focus returns to that tile. Skip this step if there is no movie.
3. Leave Home and immediately return. Time the same row again. Both readings
   include skin work. Keep manual timer results out of these fields.

**Stop** if setup returns, the row is missing, blank or stale, or a load
times out. Note the step and [check local status](#check-the-local-connection).
Keep the original row and login. A blank row alone cannot confirm an empty list.

**Slow but usable row?** On newer builds, choose **Time one selected list
(reads Trakt)** on the Development Video main menu. Confirm to check the
account and list indexes. For one saved list, choose **List 1**. For several,
use the [saved list number](#before-changing-saved-lists). The skin may sort
rows differently. If unsure, press Back before fetching titles. The timer includes
fetching that list's titles and excludes time in the picker and skin
drawing. It reads no watch history.

If the report shows **Initial lookup** and **Content load**, keep both
times separate from your Home readings. For one list, the first stage
includes fetching the list names. For the combined catalogue, fetching
those names falls in the second stage. If either stage fails, note which
one and [check the local connection](#check-the-local-connection).

**Optional second row.** Once the first works, [choose a second saved list](#choose-a-row)
in a free slot. Repeat the same steps with both rows visible. Time the
original row to compare it with the one-row readings. You can
[undo the extra row](#undo-the-change) afterwards.

Copy the blank block into a private note. Record what the TV shows. To
avoid retyping the fingerprint, copy it from the reference only after
checking all 64 characters against the TV. Mark the ZIP digest `not run`
unless you checked the downloaded file's bytes.

Use `not run` for skipped or absent checks, `timeout` for unfinished loads
and `unknown` if unsure. For [Local Trakt wait](#check-the-local-connection),
record `active` for any remaining wait. Never copy error text.

```text
Build matched (yes/no) __
ZIP digest matched (yes/no) __
Source version __
Runtime fingerprint __
Installed runtime files (match/differ/unavailable/not run) __
Kodi __  Python __
Skin and version __
Saved list opened (yes/no) __
Restored without setup (yes/no) __
First Home (seconds) __
Immediate revisit (seconds) __
Remote (responsive/delayed) __
Back (same tile/moved/lost) __
Row (usable/empty/missing/stale/unknown) __
Stopped at step __
Fixed status (busy/limited/offline/unavailable/login required/other) __
Local status (credentials stored/refresh required/refresh in progress/login required/disconnected/unavailable/not run) __
Local Trakt wait (active/none active/no record/unavailable/not run) __
Two rows first Home (seconds) __
Two rows revisit (seconds) __
```

Share only these results. Keep titles, list names, history, account details,
codes, URLs, profile paths, screenshots and logs private. If you stopped
early, [check the recovery steps](#fix-a-row).

## Fix a row

- **Menus or page links instead of titles?** Enter the list or view before
  saving. Keep **Browse selected lists (20 per page)** for browsing.
- **Heading won't open the list?** Try **Open full list** on a list title.
  For a separate menu shortcut, use **Create menu item to here**.
- **Blank row, old tiles or unexpected sign-in?** [Check the local connection](#check-the-local-connection)
  before changing the row or login.
- **Missing view?** Check **Device / build information (no network)**.
  For a manual update use the verified Development Video ZIP from
  [HomeFX downloads](https://susanto-dev.github.io/homefx/) and restart Kodi.
- **Slow row?** Let rows finish loading first. For one saved list, try
  **Time one selected list (reads Trakt)**. For a combined catalogue row,
  the [catalogue timer](https://github.com/susanto-dev/homefx/blob/main/docs/catalogue-workloads.md#optional-timing-check-on-the-tv)
  reads every selected list again. If limited, stop and
  [check the local wait](#check-the-local-connection).

### Check the local connection

In **HomeFX Development Video**, choose **Local connection status (no network)**
and confirm the local storage check. Keep the original row and profile.

On newer builds, check **Local Trakt wait** first. Rows using the same
Development Video profile share this wait. Opening status sends no requests.

- **Seconds remaining** or **more than one hour** — Pause browsing and
  timing checks. The value is a snapshot. Close it and check local status
  later. Another row can extend the wait.
- **No record** — This profile has no saved wait information. Check the
  Kodi profile and [installed build](https://susanto-dev.github.io/homefx/install.html#check-the-installed-video-build).
  A new profile may have no record. Older builds may omit the line entirely.
- **Unavailable** — Pause online checks and check local status later.
  Storage may be busy or the device may lack a required database feature.
- **None active** — No local wait was active when you checked. Trakt can
  still limit the account. Always follow any longer wait Trakt gave you.

Check the login status separately.

- **credentials stored** — Kodi has local credentials. They may need a
  refresh. Respect any wait from Trakt even if this build has no wait
  information. Only [check the row's source](#check-which-lists-the-row-uses)
  when you are sure of the account and any wait has passed.
- **refresh required** — Keep the row. The next online read may need to
  refresh your login. Wait for any Trakt limit to pass first.
- **refresh in progress** — Another row may be refreshing the login. Let it
  finish and check status once more. An interrupted refresh can later show
  **login required**.
- **login required** — Stop. Repeatedly opening the row cannot sign you in.
- **disconnected** — Check the Kodi profile and
  [installed build](https://susanto-dev.github.io/homefx/install.html#check-the-installed-video-build).
  A different Trakt app identity uses separate local storage.

If the check fails or the row stays blank, record the step and status.
Do not replace the login, disconnect or clear storage to troubleshoot.

### Check which lists the row uses

Saved rows belong to the original account. Stop if the account changed
unexpectedly. With the expected account, use **Check saved lists (reads
Trakt list names)** on newer Development Video builds. Confirm to look up
the account and list names. The report shows how many saved personal and
liked lists HomeFX found. It leaves your choices alone and reads no titles
or watch history.

- **Missing saved positions** — These numbers refer to your saved order.
  A list missing from this lookup may still exist. Keep the row and your
  saved choices. Try again later.
- **No saved lists** — For first setup, use **Choose personal or liked lists**.
  If you already saved lists, check your Kodi profile and installed build.
- **All saved lists found** — The check stops before loading any titles.
  Open **Widget folders (choose in your skin)** and check the current
  folder once. Open progress views only if you want to read history.

Match the row to its source.

- **One list** — Look under **Selected lists**. Reordering keeps the row
  tied to its original list. If that list is no longer selected, another list
  with the same name cannot take its place.
- **Across selected lists** — The same folder follows your current selection.
  A filter can have zero matches.
- **Personal calendar — selected shows only** — Compare with the first folder
  under **Upcoming episodes (personal calendar)**. The episode must still
  be upcoming on that calendar and its show must be in a selected list.
- **Account-wide** — The full personal calendar and all three folders under
  **Continue watching** work independently of the selected lists.

If an old tile fails, check whether it still appears in the current folder.
Leave the list choices and skin settings unchanged during the check.

### Before changing saved lists

To find a timer number, open **Choose personal or liked lists**. This makes
an extra Trakt lookup. **Personal** means your list and **Liked** means a
list you liked. On newer builds, **List 2 — Personal — Name** means the
second saved list before edits, regardless of its position on screen.
Unsaved entries start with **Personal** or **Liked**. Note the number and
cancel without saving.

If a saved list is missing, cancel the edit.
On newer builds, **Replace saved list choices?** warns that saving would
drop a list missing from this lookup. **Clear all saved list choices?**
appears if you remove every saved choice. Decline to keep the original
selection. Confirm only if you intend to save the new selection. Rows
for removed lists may stop loading. HomeFX leaves the skin slots and
your lists on Trakt intact.

## Undo the change

Return to **Customise home menu → your menu item → Widgets**. Clear only
the new slot or restore its previous source, then let Home rebuild.
Leave your login, saved lists and other skin settings alone.

See the [TV checklist](https://github.com/susanto-dev/homefx/blob/main/docs/widget-mvp.md#one-list-one-row-tv-check).
