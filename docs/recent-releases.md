# HomeFX selected release records

See the [publication table](releases.md#verified-publications-through-pr-98)
for 0.17.34 through 0.17.41 and the [release log](releases.md) for earlier versions.

## Long-list navigation (0.17.25)

[PR #61](https://github.com/susanto-dev/homefx/pull/61) merged as
`5a3e67af211b0c1def552a8950f4bd8eab9daebf`. [Paged lists and discovery](paged-browsing.md)
add first, last and five-page shortcuts. [Typed searches](title-search.md)
with four or more pages offer a numbered picker. Complete reads precede
paging. Only visible titles get links. Jumps require no extra request to
populate the menu. Routes, order, limits and history permissions stay unchanged.

## Combined movie progress (0.17.26)

[PR #64](https://github.com/susanto-dev/homefx/pull/64) merged as
`72079935b838f4738252c15a56fc2a2beac1171d`. The [installation guide update](https://github.com/susanto-dev/homefx/pull/65)
followed at `9426ec7c9f1baeea512a683c2f64147be96e4d1b`.

Development Video adds a read-only **Movies across selected lists** view
that combines movies from up to five selected Trakt lists. If more than five
lists are selected, the view stops without showing a partial collection.
The five existing filters cover all movies, unwatched, released and unwatched,
unfinished and upcoming movies. Paged browsing and metadata details use opaque
links. Opening details does not start playback or change watch history.

## Episodes across selected lists (0.17.27)

[PR #67](https://github.com/susanto-dev/homefx/pull/67) merged as
`edc25aa7ae7ab449efcffa700392664ea40584e2` after the
[release capacity tooling](https://github.com/susanto-dev/homefx/pull/66)
merged as `1e55a12a70769f2eff8d1540f1d734bc821d55d4`.

Development Video adds **Episodes across selected lists** under Widget folders.
Choose Continue watching, Next aired, Upcoming or Aired unwatched episodes.
Open the feed as a widget or browse it in pages. Episode details and season
browsing stay read-only. Account-wide Continue Watching and the personal
calendar remain separate.

The combined view supports up to five lists, ten distinct shows, fifty regular
seasons and 5,000 episodes in total. See the [offline workload](progress-workloads.md)
for read counts and paging coverage.

## Selected show progress (0.17.28)

[PR #69](https://github.com/susanto-dev/homefx/pull/69) merged as
`a896b9931161eb8cd7c7743f7608c25131294d2c` after the
[package comparison tooling](https://github.com/susanto-dev/homefx/pull/68)
merged as `0c3ca298f067b33672d97707e6a33e3bdb51a900`.

The [dashboard](show-dashboard.md) reads watched history and paused episodes.
Filter by progress or show all selected shows, once each. See the
[offline workload](progress-workloads.md) for overlapping lists.

## Selected list catalogue (0.17.29)

[PR #71](https://github.com/susanto-dev/homefx/pull/71) merged after the
[widget guide](https://github.com/susanto-dev/homefx/pull/70). Its
[publication](https://github.com/susanto-dev/homefx/actions/runs/50964634442)
verified 190 files.

Development Video combines movies and shows from up to five selected lists
and 10,000 distinct titles. Browse all titles, movies, shows or titles shared
by several lists. **Search selected lists (local match)** fetches the selected
lists from Trakt and matches titles on the device. HomeFX keeps this query
out of service requests, plugin links and saved history. The separate Trakt
movie and show searches still send their queries to Trakt.

## Selected title dates (0.17.30)

[Catalogue workloads #72](https://github.com/susanto-dev/homefx/pull/72)
and [site fixture reuse #73](https://github.com/susanto-dev/homefx/pull/73)
merged before [the date folders #74](https://github.com/susanto-dev/homefx/pull/74).
The [offline workload](catalogue-workloads.md) uses synthetic inputs.

Development Video adds Released, Upcoming, Next 30 days and Date unknown under
[Titles across selected lists](selected-catalogue.md). Each title uses the
movie release or show premiere in UTC. Existing folders and local search retain
their ordering. Date folders require no watch history or calendar requests.

## Published releases 0.17.34 through 0.17.41

All eight versions passed [public file verification](releases.md#verified-publications-through-pr-98).
The original candidate headings below preserve saved links. Each release
added one Preview archive and retained earlier packages and repository 0.2.0.
Preview stays synthetic and Development stays read-only. Real-Debrid,
playback and remote writes remain disabled. Live service behavior and
[TV performance and navigation](testing-on-tv.md) still need verification.

## Show availability and paused shows (0.17.34 candidate)

Development Video adds [four selected show views](show-dashboard.md)
for upcoming episodes, paused episodes, missing watch evidence and shows
without known aired episodes. The first two highlight an episode and
offer direct season navigation. All dashboard views recheck dated pauses.
The inactive Trakt mutation path now requires the caller's original account
generation. Remote writes and playback stay disabled.

## Selected episode date windows (0.17.35 candidate)

Development Video adds [four episode widgets](selected-series.md) across
selected lists. Browse unwatched episodes aired in the last 7 or 30 days,
upcoming episodes in the next 7 days, or episodes airing today UTC. The
first three use rolling windows. Each tile shows the UTC air time.
Selected episode widgets and season links now follow the show dashboard's
latest pause rules. Existing saved folders retain their identities.

Trakt and the inactive Real-Debrid integration can retain an unused login
when a local cooldown blocks token refresh before dispatch. A server 429
alone cannot establish that no request was sent. Playback and remote
writes remain disabled.

## Account-wide Continue watching folders (0.17.36 candidate)

Development Video adds [movies-only and episodes-only rows](continue-widget.md)
alongside the existing mixed folder. Opening either row checks all account
pauses, then reads only matching details and watched history. Episode season
links return to the original row. The rollback audit tracks both new choices.

## Personal calendar air times and selected widget checks (0.17.37 candidate)

Development Video shows scheduled UTC air times on [personal calendar](calendar-widget.md)
tiles and detail headings. Existing calendar links and the seven-date window stay
unchanged.

Selected widgets check the feed and saved lists in one preference transaction
per guard. In the [offline ten-show workload](progress-workloads.md), preference
transactions fell from 195 to 99 per render. Both versions made 36 simulated
GETs. Device load times remain unverified.

The [offline playback checks](playback-plan.md) reject invalid cancellation
signals and backward clock readings. Time spent checking account and cancellation
state counts toward the startup deadline. Late starts record no progress.
Playback and remote writes remain disabled.

## Personal calendar for selected shows (0.17.38 candidate)

Development Video adds [Personal calendar — selected shows only](calendar-widget.md).
It shows upcoming episodes from Trakt's personal calendar for shows in up to five
selected lists, with a limit of 100 distinct shows. The original calendar keeps
its saved link. Neither row reads watch history until you choose to browse seasons.

In the [offline workload](progress-workloads.md), the original row returned
12 episodes in two GETs. The filtered row returned ten in six GETs, including
list discovery and both lists. [Restart checks](testing-on-tv.md) verified
that the saved filtered row follows new selections, removed episodes lose
their filtered links and replacing the account invalidates both rows.
Saved links for the new folder stop working on rollback to 0.17.37.

## Account replacement and login deadlines (0.17.39 candidate)

If [account replacement](provider-account-flow.md) times out during confirmation,
HomeFX keeps the existing login and sends no device code request. Starting a
confirmed replacement within the deadline still removes the previous login.

[Trakt sign-in](trakt-authentication.md) rechecks account ownership and device
deadlines around clock and cancellation callbacks. Offline tests cover account
changes during a request, invalid cancellation signals and late responses.
The inactive Real-Debrid adapter also rechecks ownership before dispatch.

## Separate movie releases and show premieres (0.17.40 candidate)

Development Video adds four [catalogue date rows](selected-catalogue.md#browse-by-date-01730).
Pin released or upcoming movies separately from shows that have premiered
or will premiere. Each row reads selected lists without watch history. Existing
mixed rows and saved links keep their original scope. A rollback to 0.17.39
removes the four new folder choices.

The [widget picker](widgets.md) now derives a whole set of folder references
in one SQLite snapshot. It still checks the account before returning the choices.
[Offline workloads](catalogue-workloads.md) cover both kinds of title across
a UTC date change, including recovery after an interrupted list read.

## Request deadlines and refresh recovery (0.17.41 candidate)

[Trakt](trakt-authentication.md) and the [inactive Real-Debrid adapter](provider-account-flow.md)
check elapsed time and cancellation after quota checks, before connecting and
after recording response headers. Slow setup leaves less time to connect.
These checks cannot interrupt a blocking callback or operating system DNS lookup.

[Offline tests](testing-on-tv.md#what-the-offline-restart-tests-cover) cover
two ways a refresh can stop. A local cooldown that prevents dispatch preserves
the unused grant while the refresh claim remains valid. If the server returns
HTTP 429 after the refresh request, HomeFX requires sign-in again and avoids
replaying the request.

## Fewer Continue watching requests (0.17.42 candidate)

Development Video skips movie details when watched history already rules
out a paused movie. If those details are unavailable, other eligible
titles can still appear. The [offline checks](../tests/test_continue_library.py)
cover a movie and an episode with the same numeric ID. A fixture with
50 watched movies needs only the pause and watched-history reads.
Existing saved rows keep their URLs. Preview remains synthetic.

## Less processing for read-only Trakt lists (0.17.43 candidate)

Development Video reduces the work needed to copy cached lists and check
titles. The [cache](../tests/test_trakt_library.py) copies containers
while reusing immutable values. Editing a returned list still leaves
the cached data intact. [Text validation](../tests/test_trakt_client.py)
checks printable titles in one pass and keeps the existing Unicode rules
for other text. Saved widget URLs and request limits stay unchanged.
Preview remains synthetic. TV performance still needs device testing.

## Calendar, Continue watching and widget cancellation (0.17.44 candidate)

Development Video rejects malformed time offsets that could move an
[episode](calendar-contract.md) to the wrong UTC date or reorder pauses.
[Continue watching](continue-contract.md) checks episode IDs against
show and episode numbers in both directions and indexes progress once
per show. Cancelling [widget](widgets.md) preparation discards the
unfinished row. The skin may still display an earlier row. Preview
remains synthetic and saved widget URLs stay unchanged.

## List selection and search (0.17.45 candidate)

Development Video checks the account before displaying the
[list picker](development-video.md) and before using its answer.
Cancelling a [search](selected-catalogue.md) as results arrive skips
label preparation. If Kodi starts shutting down during the final account
check, the selected folder stays closed. HomeFX also formats printable
labels faster while keeping Kodi markup escaped. Preview remains synthetic.

## Offline account recovery (0.17.46 candidate)

The [account flow](provider-account-flow.md) checks for cancellation
after reading the clock, before replacing a local grant or displaying a
device code. The offline Real-Debrid adapter rejects blank fields and
invalid time zone offsets. If an account changes during cleanup after
a resolution attempt, the result remains uncertain and HomeFX does
not retry. Preview stays synthetic. These changes do not enable account
access or playback.

## Trakt account changes during recovery (0.17.47 candidate)

When a Trakt read returns HTTP 401 or a refreshed grant expires too
soon, HomeFX checks which account still owns the failed request. If
the account changed before cleanup, HomeFX keeps the new connection
and reports the change instead of asking the new account to sign in
again. Development remains read-only and Preview stays synthetic.

## Cancellation during offline playback checks (0.17.48 candidate)

The [offline rehearsal](playback-plan.md) checks for cancellation again
after reading the account and clock. If the viewer cancels during those
checks, HomeFX blocks a pending handoff or discards progress from the
cancelled attempt. Preview stays synthetic, Development stays read-only
and real playback remains disabled.

## Show progress, selected lists and calendar (0.17.49 candidate)

The [show dashboard](show-dashboard.md) validates each series once and
chooses highlights without sorting whole episode lists. The combined
[catalogue](selected-catalogue.md) skips list reads when the selection is
empty or exceeds five lists. The [calendar](calendar-contract.md) checks
matching timestamps once per validation step and rejects grouped episodes.
Development remains read-only and Preview stays synthetic.

## Kodi shutdown during Trakt account checks (0.17.50 candidate)

When Development Video detects shutdown during an account check, it
skips pending list saves, search dialogs and [widget](widgets.md)
submissions. Previously saved choices remain in place. If Kodi already
received a row, the skin may still show it after an unsuccessful refresh.
Preview stays synthetic and Trakt access remains read-only.

## Movie progress and catalogue browsing (0.17.51 candidate)

Development Video reuses checked [movie metadata](combined-movies.md)
when adding watched and paused progress. Widgets now distinguish pauses
and episode air times within the same second. The [catalogue](selected-catalogue.md)
sorts only matching titles in date folders and skips sorting for membership
checks. [Title search and related movies](catalogue-workloads.md) use less
memory during validation. Preview stays synthetic and Trakt remains read-only.

## Trakt account changes and request cancellation (0.17.52 candidate)

Development Video keeps [Trakt reads](architecture.md) tied to the account
that opened the view, including [calendar](calendar-contract.md) requests
and later pages. If that account changes or its grant needs refreshing,
reopen the view. HomeFX clears cached data if its clock fails or moves
backwards. Trakt and the inactive [Real-Debrid adapter](provider-account-flow.md)
check for cancellation again after reading the clock. Preview stays synthetic
and Development stays read-only.

## Account changes during sign-in and disconnect (0.17.53 candidate)

The [account flow](provider-account-flow.md) skips stale disconnect prompts
and withholds the device code if Kodi starts shutting down during dialog
setup. Trakt checks cancellation and expiry again before polling for a
token. The offline [Real-Debrid rehearsal](playback-plan.md) stops if
the account changes before a read or refresh. Preview stays synthetic
and Development stays read-only.

## Cancelling Trakt sign-in during a poll (0.17.54 candidate)

HomeFX allows one [sign-in poll](provider-account-flow.md#trakt-sign-in-cancellation)
at a time per Trakt session. If cancellation succeeds before HomeFX saves
the connection, a delayed response cannot reconnect the account. If the
save finishes first, the account stays connected. Preview stays synthetic
and Development stays read-only.

## Browsing episodes and large search results (0.17.55 candidate)

Preview uses the same date throughout episode browsing. Trakt calendars
reject conflicting titles for the same show, and large searches wait
until you choose to jump before building page ranges. Widgets stop if
Kodi shuts down while the loading dialog opens and avoid closing the
same directory twice. Preview stays synthetic and Development stays
read-only.

## Closing Preview folders once (0.17.56 candidate)

If Kodi reports an error while closing a folder, Preview no longer tries
to close it again or shows a misleading profile error. This also covers
cancelled searches and interrupted widget listings. Preview stays synthetic.
In the separate read-only Development build, menus stop adding rows when
Kodi shuts down or declines a row.

## Keeping Trakt list choices and progress consistent (0.17.57 candidate)

Development checks for shutdown before saving list choices and keeps a
folder tied to the account that opened it. HomeFX rejects inconsistent
page totals and conflicting progress values for the same pause, even
when a newer pause arrived first. Preview stays synthetic and Development
stays read-only.

## Keeping discovery and episodes tied to the original widget (0.17.58 candidate)

Development keeps title searches, similar movies and episode browsing tied
to the account and list that opened the widget. HomeFX rejects conflicting
episode identities in pause history and skips loading or empty-result
dialogs when Kodi signals shutdown. Preview stays synthetic and Development
stays read-only.

## Sign-in expiry and cancellation (0.17.59 candidate)

The shared sign-in flow checks device-code expiry before saving a grant
and skips updates to a cancelled dialog. The inactive Real-Debrid adapter
discards cancelled sign-ins even if local cleanup fails. An unexpected
success response without a usable link leaves resolution uncertain and
does not trigger a retry. Preview stays synthetic and Development stays
read-only.

## Incomplete Trakt pages and interrupted widgets (0.17.60 candidate)

HomeFX checks the page size reported by Trakt so a full page with a
lower limit cannot pass as a complete list without a page count.
Follow-up reads stay with the original account. Widgets stop preparing
items if Kodi shuts down during creation and skip checks on unopened
dialogs. Preview stays synthetic and Development stays read-only.

## Saved list changes and watched movie order (0.17.61 candidate)

Development rechecks the account and saved list order before showing
choices, counts or removal prompts. Checking saved lists no longer
fetches the list index twice when the cache is empty. Watched movies
released on the same day now sort by their full UTC release time,
newest first. Preview stays synthetic and Development stays read-only.

## Continue watching details and paged search (0.17.62 candidate)

Development checks that the chosen title still belongs in Continue watching
and loads details only for that title. Search formats labels as you open
each page. A calendar window with no future time left skips the Trakt
request. Preview stays synthetic and Development stays read-only.

## Episode pages and movie comparisons (0.17.63 candidate)

Development checks the full selection for conflicts and adds show details
only to episodes on the requested page or detail screen. Movie comparisons
sort the list once and keep that order across all filters. Preview stays
synthetic and Development stays read-only.

## Catalogue and combined movie details (0.17.64 candidate)

Development releases uncached list responses before reading the next
list. Combined movie views reuse validated rows for watch progress.
Opening a movie checks the entire filtered selection for a unique match
without sorting it again. Preview stays synthetic and Development stays
read-only.

## Single-list browsing and episode order (0.17.65 candidate)

Development checks every page of a saved list and creates only show
links in the shows view. Movie details check all matching titles without
sorting them again. Episode lists reuse season and episode numbers for
sorting and still reject duplicate IDs or episode numbers within a season.
Preview stays synthetic and Development stays read-only.

## Continue watching series names and provider recovery (0.17.66 candidate)

Development shows and searches the series name when the latest pause
provides one, without an extra request. In the offline provider rehearsal,
a grant that needs refreshing at the final check requires a fresh account
check and source confirmation. HomeFX discards the choice without sending
the link. Preview stays synthetic and Development stays read-only.

## Episode labels, saved-list search and Trakt refresh (0.17.67 candidate)

Season folders opened from a feed now show episode numbers and the series
name when available. Local search keeps filters and folder actions tied
to the displayed titles when the loading dialog closes. If you switch
Trakt accounts during a failed refresh, Development avoids asking you to
sign in again for the replacement account. Preview stays synthetic and
Development stays read-only.

## Season and Discovery episode labels (0.17.68 candidate)

Season folders and episode details in Development now show season and
episode numbers so you can tell identical titles apart. Discovery keeps
the numbers even when the series name is missing. The offline provider
rehearsal reports an account change if you switch accounts during a
failed refresh. Preview stays synthetic and Development stays read-only.

## Unnamed episodes and provider recovery (0.17.69 candidate)

When Trakt returns a null episode title in a season, Development keeps the
show available and displays the episode number with **Title unavailable**.
The offline provider rehearsal reports when a failed refresh requires a
new sign-in. A local cooldown before refresh preserves the existing grant.
Preview stays synthetic and Development stays read-only.

## Reconnecting accounts and checking seasons (0.17.70 candidate)

When a saved connection can no longer be used, HomeFX asks whether to
request a new sign-in code. Opening season zero in Development includes
watch history for specials. If an episode belongs to the wrong season,
HomeFX stops before requesting history. Preview stays synthetic and
Development stays read-only.

## Clearing outdated pauses (0.17.71 candidate)

When the latest progress resets to 0% or reaches 100%, Development
removes the earlier pause from Continue watching and progress views.
Watch history still determines watched status. The offline recorder
prevents copying a playback or resume decision for a second use.
Preview stays synthetic and Development stays read-only.

## Filtering mixed lists and handling account changes (0.17.72 candidate)

Development still checks every movie and show in a mixed list but builds
rows only for the requested type. The offline recorder treats a disconnect
or an expired grant as an account change. It discards the old source
choice without trying to resolve it. Preview stays synthetic and
Development stays read-only.

## Matching pauses to episodes (0.17.73 candidate)

Development stops loading progress if a pause conflicts with the episode
ID, show, season or episode number in Trakt metadata. The offline recorder
rechecks the file and account before using subtitle controls. Preview
stays synthetic and Development stays read-only.

## Unnamed paused episodes (0.17.74 candidate)

Development keeps eligible episodes in the pause list when Trakt returns
a null title. It uses the season and episode number unless another record
for the same pause supplies a title. The offline Next episode rehearsal
rejects every file offered for the previous episode. Preview stays
synthetic and Development stays read-only.

## Paged lists and discovery (0.17.75 candidate)

Development validates all returned titles but builds only the visible
rows for unfiltered list pages, title searches and related movies. The
offline recorder reports an uncertain start if it loses track of the
attempt during startup. Preview stays synthetic and Development stays
read-only.

## Saved titles and Discovery details (0.17.76 candidate)

Development checks every current reference but builds a display row only
for the matching saved title or Discovery result. Missing or ambiguous
matches stop the lookup. The offline recorder treats startup as uncertain
while file verification is pending or if it fails. Preview stays synthetic
and Development stays read-only.

## Opening seasons from Next aired (0.17.77 candidate)

Development rechecks the account after preparing season and episode
folders from Next aired. It avoids a second copy of each episode row.
The offline recorder verifies the file and account again before seeking
to a resume position. Preview stays synthetic and Development stays
read-only.

## Large catalogue views (0.17.78 candidate)

Development uses less memory for large catalogues by building display
rows only for the requested results. It still checks all titles for
conflicts. The offline recorder checks for account changes during
subtitle controls. Preview stays synthetic and Development stays
read-only.

## Checking partial episode information (0.17.79 candidate)

Development checks the season and episode numbers on Trakt pauses even
when only one number is available. The offline recorder blocks stale
subtitle and resume actions if the account changes while another player
event is still being handled. Preview stays synthetic and Development
stays read-only.

## Catalogue membership and sign-in recovery (0.17.80 candidate)

Development uses the same ordered list memberships to count titles and
identify their first source. In the offline Real-Debrid tests, delayed
cleanup from an earlier sign-in leaves a newer attempt intact. Cancelling
before the final device code request stops it. Preview stays synthetic
and Development stays read-only.

## Combined movie pages and expired sign-in codes (0.17.81 candidate)

Development uses less memory for combined movie pages by building display
rows only after filtering and paging. The offline Real-Debrid sign-in
flow discards a code that expires before it arrives. A new attempt requires
an explicit sign-in request. Preview stays synthetic and Development stays
read-only.

## Single-list movie pages and Trakt sign-in (0.17.82 candidate)

Development uses less memory when browsing movies from one saved list.
It filters progress before building rows for the requested page. Trakt
sign-in now counts the request time against the device code lifetime.
HomeFX skips display and polling if the code has already expired.
Preview stays synthetic and Development stays read-only.

## Selected episode pages and sign-in timeouts (0.17.83 candidate)

Development counts every eligible episode across selected shows but
keeps fewer rows in memory for early pages. Trakt sign-in checks code
expiry again after the final cancellation check and respects shutdown
or timeout during a failed code request. Preview stays synthetic and
Development stays read-only.

## Saved episode details and provider recovery (0.17.84 candidate)

Development uses less memory when opening saved episode details across
multiple shows. It checks all candidates and restores only the chosen
show for season browsing. The offline Real-Debrid rehearsal rejects late
sign-in codes and detects account changes before suggesting a refresh.
Preview stays synthetic and Development stays read-only.

## Seasons from Continue watching and the calendar (0.17.85 candidate)

Development checks the episodes in a season against all known episode
IDs and numbers from the source feed. Earlier episodes remain available
when a future episode has yet to appear in the season. The offline
recorders keep the player reserved if an account change or lost callback
leaves startup uncertain. Preview stays synthetic and Development stays
read-only.

## Opening seasons across midnight (0.17.86 candidate)

Development checks Continue watching and calendar episodes against
the same time it uses for season counts, even if a show airs while the
folder loads. Controls from an abandoned offline recording session can
no longer seek or change subtitles on a replay. Preview stays synthetic
and Development stays read-only.

## Switching accounts during a list read (0.17.87 candidate)

Development stops a list read if the Trakt account changes, keeping
titles and watch history from different accounts separate. The offline
recorder rejects resume positions from another session or an earlier
stop that a newer recording has superseded. Preview stays synthetic
and Development stays read-only.

## List choices and saved widgets (0.17.88 candidate)

Development keeps list names, saved choices and widgets tied to the
Trakt account that opened them. Switching accounts during a read stops
the old selection from overwriting saved choices. The offline recorder
blocks delayed Next episode prompts from a previous recording. Preview
stays synthetic and Development stays read-only.

## Interrupted widget reads (0.17.89 candidate)

If opening a nested folder fails and clears the account information
for a pending widget, Development stops that read without refreshing
credentials. The offline recorder now tracks tagged and captured player
events in one sequence so a valid stop can follow a tagged start.
Preview stays synthetic and Development stays read-only.

## Saved list widgets and playback privacy (0.17.90 candidate)

Development uses less memory when copying cached list information for
widgets. The offline recorder withholds the previous playback position
if the account changes or a replay replaces the recording during a
progress check. Preview stays synthetic and Development stays read-only.

## Large saved lists and sign-in recovery (0.17.91 candidate)

Development stops measuring a list once it exceeds the cache limit and
still validates every title. The offline Real-Debrid sign-in flow checks
for account changes, cancellation and timeout when a device code request
fails. Preview stays synthetic and Development stays read-only.

## Checking Continue watching links after a refresh (0.17.92 candidate)

When history refreshes during season browsing, Development checks that
the episode selected in Continue watching still has an unfinished pause
and has not been marked watched. The offline recorder blocks subtitle
changes while it verifies a possible file switch. Preview stays synthetic
and Development stays read-only.

## Consistent Continue watching checks (0.17.93 candidate)

Development checks all refreshed pauses before narrowing the list to
one show. Season folders and direct episode details now use the same
limits and identity checks. The offline recorder blocks resume seeks
while it verifies a possible file change. Preview stays synthetic and
Development stays read-only.

## Checking Trakt pages before further reads (0.17.94)

Development checks each page of lists, search results and related movies
before requesting the next one. Invalid data stops the read without
showing partial results. The offline Real-Debrid rehearsal checks for
cancellation before sending a link for resolution. Preview stays
synthetic and Development stays read-only.

## Reusing search results (0.17.95)

[PR #245](https://github.com/susanto-dev/homefx/pull/245) merged as
`1ddb17df9c0c80387a919ec86906cde34963c7cf`. [Pages verification](https://github.com/susanto-dev/homefx/actions/runs/52444017532)
matched all 454 published files.

Development Video can change a Continue watching query within the same
scope, including after a miss. Combined saved-list search shows personal
and liked memberships in title details. Both reuse the loaded results.
The separate containing-lists folder still requests fresh membership.
No account data or query text is added to links. Preview stays synthetic.

## Correcting searches (0.17.96 candidate)

Development Video can search loaded list names and titles again after
a miss or from the results. The same list scope stays selected.
Queries stay local. The picker holds more display fields for narrow
searches until it closes. Preview remains synthetic.

## Season folder memory (0.17.97)

Development Video counts episodes while validating a selected or discovered
show. It no longer keeps every episode display row to build those season
folders. History, pause, identity, list and profile checks still apply.
Feed joins that need individual rows retain them. The shared code also
changes the Preview ZIP. Preview stays synthetic.

The [offline comparison](../tests/test_season_summary_cost.py) uses 50
seasons of 100 fabricated episodes in reverse order. One host run measured
3,826,900 versus 907,961 peak incremental Python bytes for full projection
and direct counting. Median join times over ten runs were 35.24 and 25.69 ms.
This excludes network, Kodi rendering and Android startup. Request counts
are unchanged. Device results remain open.

## List menu commands (0.17.98)

Development Video builds the paged and full list shortcuts once per render.
Each title keeps its own context menu, details and discovery links. The
[menu tests](../tests/test_paged_titles_ui.py) cover repeated opens and
filtered pages. The commands expire with the directory. No account cache,
new request or widget URL change is required. Preview remains synthetic.

With 1,000 fabricated movies in the widget benchmark, URL builds fell from
5,000 to 3,002. Both versions made 13 simulated GETs. Over ten alternating
pairs on one host, median time fell from 136.75 to 113.81 ms. A separate
sample measured peak traced Python allocations of 4,040,071 and 3,681,031
bytes respectively. Kodi doubles exclude device rendering and real network
latency. Measure first usable render, memory, cancellation and focus on
Android before drawing conclusions about TV performance.
