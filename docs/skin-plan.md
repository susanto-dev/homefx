# HomeFX Skin implementation plan

[Skin estimates and dependencies](progress.md#optional-skin)

[Owner decisions R10 and R11](decisions.md#2026-12-29--homefx-skin)
extend [B10](backlog.md#browsing-and-personal-library). This is an optional
Kodi 21 skin in development. There is no skin download or installation step.
Use the [existing widget setup](widgets.md) for current releases.

## What the viewer sees

| Tab | Main task | Remote behaviour |
|---|---|---|
| Home | Resume, see the next episode and browse pinned rows | Start with mixed titles. Filter by Movies or Series without changing tabs. |
| My List | Browse personal, private and public lists | Preview a list, identify its creator and pin it locally. Distinguish an owned public list from someone else's list. |
| Search | Find titles or playlists | Try local names and creators first. Make any future online lookup explicit. |
| Settings | Manage Home and account privacy | Reorder, hide, restore or remove rows without editing Trakt. Keep Kodi settings accessible. |

Left and Right move between tabs. Down enters the active section. Up returns
to its tab. Keep the selected tab and card when returning from details.
Loading one row must not start playback or provider discovery. A playlist
entry is metadata and conveys no permission to play anything.

## Parallel batches

The first three batches can be tested independently. S04 connects them.
Keep the existing Video and recovery work moving alongside this track.

| Batch | Scope and dependencies | Evidence needed to finish |
|---|---|---|
| S01 | Original four-tab layout, independent | [Home.xml](../skin/1080i/Home.xml) and [focus tests](../tests/test_skin_home.py) cover the static 1080p sample. Check Kodi rendering, Back, safe areas and focus on TV later. |
| S02 | Playlist discovery and preview, independent | [Catalogue](../tools/skin_playlists.py) and [tests](../tests/test_skin_playlists.py) cover synthetic owner, public, foreign private and revoked lists. Verify real Trakt identifiers, permissions, pagination and limits separately. |
| S03 | Local row controls, after S02 | [Row model](../tools/skin_home.py) and [tests](../tests/test_skin_rows.py) cover preview, pin, order, hide, restore and remove in memory. [Restart checks](#reopen-a-saved-home) use private temporary profiles. Verify actual device storage separately. |
| S04 | Connect S01–S03 with an offline Video adapter | [Focus adapter](../tools/skin_view.py) and [journeys](../tests/test_skin_view.py) map XML controls to safe headers and restore reordered rows by ID. [Saved folders](#open-a-saved-video-folder) now exercise Video readers offline. Test on Kodi. |
| S05 | Public list discovery and personal list refresh, after S02 and S04 | [Reference previews](../tools/skin_reference.py) and [refresh tests](../tests/test_skin_rows.py) exercise creator, visibility and revocation changes. Verify real URL formats and permission responses separately. Keep online access gated. |
| S06 | Home performance and artwork, after S04 | [Visible row checks](../tests/test_skin_window.py) bound the local work. Measure cold and warm startup, time to first usable row, request counts and peak memory. Check account isolation before any cache reuse. Use original placeholders until artwork rights are verified. |
| S07 | Details, progress and return navigation, after S04 and playback batches 2–6 | Test Continue Watching, Next, episode details and explicit source choice with the recording player. Recheck history corrections and return focus. |
| S08 | Kodi integration, after S04 | Provide fonts with documented rights, required windows, settings, accessible controls and a safe path back to the previous skin. Verify offline packaging separately from Preview. |
| S09 | Acceptance after S05–S08 | Owner TV checks, privacy after restart, large mixed lists, disconnect, rollback and distribution review. Check package capacity and immutable history before any release. |

## Current evidence and limits

### Open a saved Video folder

[Visit a pin](../tools/skin_folder.py) with the fabricated Video preferences
and library from the [folder tests](../tests/test_skin_folder.py). Clear
old labels while loading. Only a current Home pin matching an already
saved Video selection can open. Resolve its opaque reference by list ID.
Filter the guarded mixed list before slicing 20 cards and compare their
identities in order with Home. The rehearsal accepts up to 2,000 titles.

Back restores the same pin after a reorder. Replace the whole view on
failure or withdrawal, including adjacent labels. The guard checks local
access. Remote changes, asynchronous Kodi windows, focus and rendering
still need separate verification.

For a loaded 2,000-item mixed folder the adapter keeps duplicate indexes
and only the 20 requested cards. It still checks identities on every page
and across hidden kinds. Using the alternating movie and series fixture in
`test_skin_folder.py`, the median peak across five isolated visits to mixed
page 100 fell from 524,559 to 235,953 bytes against `ffe2e0c`. Collect
garbage before each visit and trace Python allocations with the list
already prepared. Including a fresh library read, peak allocation held
at 1,867,953 bytes. No consistent end-to-end speedup was observed.

The offline adapter follows Home, My List and Search focus IDs. A lost
selection leaves focus unset instead of opening a neighbouring row.
Discard previous labels on every refresh, including unavailable and empty
results. The adapter returns plain display data. No Kodi window is running.

The XML uses static sample labels and symbolic fonts HomeFXTitle, HomeFXMenu
and HomeFXText. It has no add-on manifest and does not call the Python model.
The offline catalogue uses synthetic creator identifiers and limits each
snapshot to 100 lists, 2,000 entries per list and 10,000 total. It filters
before paging in groups of 20. These are rehearsal limits. No API quota or
TV performance has been established.

Run `python3 tools/run_tests.py --pattern 'test_skin*.py'` from the repository
root. These checks need no Kodi installation, credentials, provider or network.
[Playback checks](playback-plan.md#implementation-batches) stay separate.

## Preview a public list and refresh Home

S05 accepts only a fabricated reference of the form
`https://trakt.tv/users/<creator>/lists/<numeric-id>`. A preview matches
both creator and ID in a supplied catalogue. It never fetches the URL or
pins the list automatically. An explicit pin rechecks the same view, creator
and public visibility. Refreshing the view invalidates that choice. Private lists, including owned ones, stay out of this public
path. Use the private section of My List to browse your own private lists.
A public reference format for real Trakt lists still needs verification.

On refresh, keep row order and visibility for the same accessible list
and creator within the same account generation. A withdrawn list or a
replacement creator loses the old pin. Returning to an earlier snapshot
cannot restore access. `HomeRows.refresh` changes memory only. For a saved layout,
use [the editor](#reopen-a-saved-home) so a withdrawal survives restart.

S06 prepares two rows by default and allows one to four per call. The
[offline adapter](../tools/skin_view.py) requests up to 20 cards per visible
row, then rechecks the headers and local edit marker. Discard the entire
response on a change, even when a replacement has identical headings.
The next window starts at a list ID. If that list disappears, return to
the row chooser without opening a neighbour.

With 100 synthetic lists of 100 entries each, the first two rows required
two local preview calls and returned 40 cards. This bounds presentation
work after loading the catalogue. It does not measure network, rendering,
cache or TV startup time.

## Show a saved movie pause

The [offline reader](../tools/skin_local_progress.py) can show one
verified local pause on a reopened Home movie card. Use a visible saved
pin and the same page of its matching Video list. To browse beyond
20 cards, request one visible row by list ID with the desired page
(2–100). Filter before slicing. Back restores that page and card.
An empty later page loses focus without reopening the first page.

Supply trusted
fixture readers for the same profile and an explicit local grant for
the exact movie and file. The layout and stop must share the same
private directory. After the interactive checks, read the current Home
scope from a separate local flag. That flag, the Video account and the
saved list probes must be pure local reads.

The [restart rehearsal](../tests/test_skin_local_progress.py) saves a
127-second stop in Video. After reopening Home and the private journal,
the card shows “Resume at 2:07 · Local”. A new rewind changes the label
to 1:08. A duration mismatch asks for review. A hidden saved pin, changed
profile, revoked list, changed file or replaced checkpoint withholds
the position. These checks cover one synchronous presentation. Refresh
before displaying again. No position comes from the card itself.

To compare activity under R9C, supply an optional pure local
`read_trakt` probe. It reads fabricated evidence twice, once to choose
a label and again before returning it. It never contacts a service.
The same title needs a matching local pause or completion first.
A stable empty result preserves local evidence. A failed probe or a
different result withdraws the label. Tied times with different
positions ask the viewer to choose. See the [saved Home examples](progress.md#compare-progress-on-saved-home-cards).

This adapter only returns a display value. Kodi rendering, startup
latency and changes during asynchronous display still need device checks.
It does not prompt, seek or create a new playback route.

For a show on the selected page, [choose an aired episode](../tests/test_skin_local_episode.py)
before requesting a label. The series filter and mixed window check
the original show card against the saved Video list. Reopen the measured
pause for the chosen episode ID and exact local grant. Recheck series
membership before returning the label. The show alone never selects an
episode or authorizes a file.

## Return from details

S07 uses the [original visible card](../tools/skin_details.py) to open a
[details panel](../tools/skin_panel.py). Back restores the same filtered
window, row and card. If the card is ambiguous, the list changes or the
profile loses access, clear the panel and return to the chooser.

The [progress view](../tools/skin_progress.py) uses the same resume choice
as Video. A corrected snapshot replaces the old position. Conflicting
positions and incompatible editions show a prompt without an offset.
For a series, show Next only after reconciling a completed episode with
the supplied successor and series snapshot. Keep the requested pair
fixed across card and account checks. Read the latest series state
after the final check so a newly watched episode cannot appear as Next.
Recheck access to the selected row locally before display. A layout
change or withdrawn pin requires a fresh panel. Never treat a series row as
playable. A playable flag or a pause dated after the snapshot blocks Next
and episode selection.

[Panel tests](../tests/test_skin_panel.py) simulate a correction, revocation
and profile change. This display does not request a source or start a player.

### Confirm Next

[Home Next](../tools/skin_next.py) asks the viewer to confirm a fresh
details panel. Back leaves the source picker closed. Confirmation selects
only the episode. The viewer must still request and choose a source.
Recheck both episode IDs, airing times, viewing status and story order
through recorder entry. Reject older snapshots and corrected history
that changes the offer. Manual replay remains available separately.

[Offline cases](../tests/test_skin_next.py) follow a cross-season choice
through a local recording and a single return to the filtered Home row.
Kodi focus, live progress and real playback remain unverified.

## Record a local choice

In the S07 [offline handoff](../tools/skin_source.py), a separate user
action opens a picker for authorized local fixtures only. For a show,
[first choose an episode](../tools/skin_episodes.py) from an account-bound
snapshot of aired regular episodes. A watched episode can be selected again.
The source chooser checks the episode before and after the picker and once
more at the recorder. After the last card and cancellation checks, validate
the retained series again without another read. A withdrawn choice cannot
start another source.
An uncertain dispatch stays blocked without replay.

Hold the dispatch callback handle. After its terminal event is accepted,
consume the [return to Home](../tests/test_skin_return.py) once. A delayed
callback from a different attempt cannot take focus. Clear the panel on
loss of access. Never restore a neighbouring title when the row disappears.

All paths are fabricated. The recorder saves the chosen fixture in memory
without opening a file. This exercise covers neither online discovery nor
Kodi rendering. TV navigation, Kodi profile storage and real timing
remain unverified.

## Resume and subtitles on the same recording

S07 [rechecks the progress snapshot](../tools/skin_resume.py) for the
selected card at AV start. Displayed progress alone cannot establish a
local bookmark. Match it to a measured stop on the previous attempt with
the same file and title. A resume choice requires a separate recorded
position sample to verify the landing. No seek is issued.
[Resume checks](../tests/test_skin_resume.py) bind the choice and landing
to the recorder and file reader captured at dispatch. The same path on a
replacement recorder cannot establish continuity.

An explicit [subtitle request](../tools/skin_subtitles.py) opens a simulated
Kodi dialog. Home supplies no service credentials or downloads.
Opening it ends the startup resume prompt opportunity. Back leaves the
recording alone. Sign-in, quota and throttling outcomes show fixed guidance.

The [combined rehearsal](../tests/test_skin_controls.py) checks that the
dialogs cannot overlap. A captured stop closes both controls immediately.
Only delivery of the matching terminal event allows a return to Home.
Check timing, actual service messages and remote focus on Kodi separately.

## Reopen a saved Home

The [offline editor](../tools/skin_restart.py) uses a separate trusted
temporary POSIX directory per synthetic account generation. Start with a
fresh, complete catalogue. A network error, a search result or a partial
page cannot establish that a pin has been withdrawn. Do not pass those
to the editor. There is no connection to a real profile or Trakt.

Save local edits explicitly. The [layout](../tools/skin_layout.py) records
ordered matching keys and whether each row is visible. It omits titles,
raw creator names, account and list IDs, and credentials. Matching keys
are derived from the profile, account generation, list ID, creator and
public or private status. They are sensitive and provide no encryption.

Supply a fresh, complete catalogue to `SavedHome.refresh`. It replaces
the view and invalidates old previews. It also prunes withdrawn pins from
the saved layout, including hidden pins. A change of creator or public
visibility breaks the saved match even for the same numeric ID. Pending
local additions, removals, visibility and order changes still require an
explicit save. A metadata-only refresh checks the saved revision without
rewriting the layout. On conflict or uncertain storage, reopen the editor.

Reopening looks up current labels and prunes pins without an exact match.
Even a later grant then requires a new pin. A stale editor cannot overwrite
a newer [checkpoint](../tools/skin_store.py). Before replacement, check that
the local revision and access to every pin, including hidden rows, survived
the last profile probe. On a failed or uncertain save,
discard the editor and reopen before editing again. Do not retry automatically.
[Restart tests](../tests/test_skin_restart.py) cover these transitions.
Real storage, disconnect cleanup and device recovery still need verification.

## Search a title and preview its lists

In the [offline Search adapter](../tools/skin_search.py), use the same
All, Movies and Series controls for playlist names, creators and title
queries. Title search checks accessible local entries only. It matches
literal text without case sensitivity, combines duplicate media IDs within
each kind and returns up to 20 titles per page. When names differ, display
the first matching name and include every accessible list for that title.
A movie and a series can have the same numeric ID.

Select a title to see its containing lists. Choose one to preview that
list in its own order with the active filter. My List also opens
[previews](../tools/skin_list_preview.py) directly. Show creator and
visibility before a separate local pin action. Neither route follows or
edits a Trakt list. On a lost result or account change, discard the old
screen. If a playlist disappears during preview, recheck the search
page before showing it. The chosen list may still contain the same ID
under an unrelated name after the matching list disappears.
Never substitute a nearby title or a new creator at the old ID.

[Offline journeys](../tests/test_skin_search.py) include an unpinned
private list, saving the layout and reopening Home. The [catalogue tests](../tests/test_skin_title_search.py)
cover the 10,000-entry limit. Kodi text input, rendering and online search
remain outside this rehearsal.

## Choose a personal source from Home

The [offline picker](../tools/skin_source.py) also rehearses R5 from the
selected movie or explicitly chosen episode. A scoped request reads only
Local, Supplied or Cloud. A combined request reads all three in that order.
Unknown groups remain unavailable. No external reader is installed.
A changed grant, card or account interrupts selection. A link or playlist
entry alone cannot authorize recording.

The two recording targets accept authorized local fixtures and already
playable synthetic media.example links. Direct links bypass resolution.
Host and Cloud choices stay unavailable here and cannot redirect to a
local file. Neither recorder opens a file or URL. Both support returning
to the original card after the matching terminal notification. Resume and
subtitle controls in this adapter still apply only to the local recorder.
Both routes reject a replaced recorder or a terminal event captured
during final confirmation. Neither case creates a return target.

The [timing checks](../tests/test_skin_discovery.py) use a fabricated clock.
Local, Supplied and Cloud take 3, 5 and 100 simulated nanoseconds. The first
combined match arrives at 3, but the picker opens at 108. Choosing Supplied
alone takes 5. These illustrate reader costs and exclude user input time.
They are not device or network measurements.

## Check a list or viewing change from Home

The [offline action target](../tools/skin_actions.py) reopens the exact
movie, show or selected episode on the same account generation before and
after each fixture prompt. Losing access retires that target. A Home view
allows one dialog at a time across list, history and source choices.

- [List actions](../tools/skin_lists.py) apply to a movie or whole show.
  Choose Watchlist or a separately verified owned list. Pinning a public
  playlist never grants permission to edit it. Confirm the change and
  check membership after an uncertain result. Any retry requires fresh
  evidence and a separate confirmation.
- [History corrections](../tools/skin_history.py) require a movie or an
  explicitly selected episode, complete viewing history and a single
  reporter. [Home and Video](../tools/selection_history.py) recheck
  ownership as soon as a prompt or recording callback returns. A later
  profile check cannot restore a lost confirmation. Read back an
  uncertain receipt before any separate retry.
  Check the episode ID independently of the series ID. Recheck
  remaining plays after a lost acknowledgement. This screen offers no
  automatic replay or bulk removal.

These simulations use private temporary checkpoints and fabricated readers
and recorders. The [cross-dialog tests](../tests/test_skin_actions.py)
exercise access loss and nested actions. No Trakt changes, live reporting
or Kodi commands are connected. Rehearse actual remote navigation and
service acknowledgements separately before activation.

## Measure the first Home row

Run `python3 -m tools.skin_performance` in a standalone process. The cold
pass builds a catalogue from 100 fabricated public and private lists with
10,000 mixed titles and restores an in-memory layout. The warm pass reuses
those rows and checks access again. Both must return the first 20 cards
and a continuation to the next row. Each reads one page.

Compare elapsed nanoseconds, header reads and profile checks across runs.
A separate pass traces peak incremental Python allocations so tracing does
not affect the timing sample. These figures exclude fixture creation,
disk access, network requests, Kodi startup, artwork and TV rendering.

A stable Home window resolves pinned headers once. Each visible page
still checks access. If a row disappears during preparation, compare the
headers again and discard a changed window. A new profile needs a fresh
catalogue.

In 101 alternating local runs against `965ceaf` with the same 10,000
synthetic titles, warm windows returned the same pages with fewer scans.
Times are medians. Peak bytes come from a separate traced pass.

| Warm window | Header reads before → after | Profile checks | Time (µs) | Peak bytes |
|---|---:|---:|---:|---:|
| One row | 3 → 1 | 8 → 6 | 198 → 136 | 18,116 → 12,440 |
| Four rows | 6 → 1 | 20 → 12 | 375 → 249 | 27,095 → 20,717 |

Cold first-row time moved from 1.57 to 1.47 ms. Peak allocation stayed
at 46,628 bytes. Verify on Kodi separately.

## Measure local title search

The same command reports first and last pages for a broad match, a single
match and a miss on a fresh catalogue. Each sample validates the IDs and
containing lists. Timing and allocation passes each check the profile
twice. The catalogue retains no search index between calls.

On a local Python run with 100 synthetic lists and 10,000 entries,
the following peak incremental bytes were traced after garbage collection.
Each range gives the medians of two runs of 51 alternating calls per version.
These samples compare the search algorithm with the previous full identity
map at `9680fa2`. They exclude rendering and network access.

| Query and page | Previous bytes | Revised bytes | Previous median µs | Revised median µs |
|---|---:|---:|---:|---:|
| Title, 1 | 861,478 | 17,206 | 2,576–4,111 | 657–890 |
| Title, 500 | 861,478 | 861,974 | 4,471–5,275 | 3,832–3,916 |
| Title 9999, 1 | 856,979 | 2,225 | 3,848–4,244 | 2,491–2,644 |
| absent, 1 | 856,239 | 1,781 | 2,403–2,964 | 545–808 |

A fully matching prefix can now settle the page inside a list. Otherwise
an earlier name may refer to a later match. Preserve that earlier position
and collect memberships across all accessible lists. A broad last page
still needs the whole matching set. The table above describes the earlier version.

A follow-up against `ce878aa` uses positive movie IDs and negative show
IDs only inside the temporary lookup. Both input IDs are strictly positive.
The second pass still collects every accessible membership. On CPython
3.12.14, 31 alternating calls per version with the same fixtures gave these
medians. Each timing pass ran without tracing. A separate allocation pass
followed garbage collection. The comparison checked kinds, IDs, names and
list memberships in order.

| Query and page | Previous bytes | Revised bytes | Previous µs | Revised µs |
|---|---:|---:|---:|---:|
| Title, 1 | 17,206 | 7,718 | 915 | 736 |
| Title, 500 | 861,974 | 530,494 | 3,141 | 2,558 |
| 1, 100 | 374,946 | 273,594 | 2,585 | 2,173 |
| Title 9999, 1 | 2,225 | 2,113 | 1,953 | 1,745 |
| absent, 1 | 1,781 | 1,781 | 755 | 744 |

Repeat on the target hardware before drawing conclusions about TV latency.

### Preview a title shared by many lists

[Search preview](../tests/test_skin_search.py) checks all current memberships
by ID. Only the chooser needs labels for every list. Opening a preview formats
the selected title and list header, preserving the six profile checks and
one page read in the stable case.

In a separate local comparison against `122f940`, one title appeared in
100 synthetic lists of 100 entries each. Across two trials of 101 alternating calls per
version, median preview times fell from 1.593–1.677 to 1.006–1.039 ms. The median of
five separately traced allocation peaks fell from 41,168 to 19,422 bytes.
A one-list control showed little change. This measures local preview work
only, excluding Kodi rendering and network waits.

## Future offline entry

Keep the [phone trial](playback-plan.md#phone-airplane-mode-check) in Video.
If later approved, expose its Downloads or Offline Library folder through
an optional My List shortcut. Keep all four existing tabs. Do not scan
storage or start transfers when Home or a widget loads.

## Unified Search and return

[A2, B2 and C2](decisions.md#2026-12-31--search-to-video-and-cinematic-home)
keep the installed skin independent. The current XML remains a layout
study. The following Python journeys exercise the proposed interaction.

1. [Type locally](../tools/skin_unified_search.py) against the prepared
   catalogue. Cancelling or submitting a blank query needs no account read.
   Keep movie and series IDs distinct. Display at most 20 titles per page.
2. Only Search Trakt examines a separate in-memory fixture of up to 2,000
   titles. The explicit lookup keeps the query and media filter. It does
   not simulate network timing or guarantee that a live search is complete.
3. [Open details](../tools/skin_search_details.py). Recheck the profile and
   exact title. Progress can inform the display but cannot select an episode.
   Choose an aired episode before requesting a personal source for a show.
4. [Exercise Video](../tests/test_skin_search_details.py) with a recording
   player. Keep the source request separate from the resume choice. Return
   to the original page and title. Discard stale or withdrawn selections.

### Measure the new Search path

Run `python3 -m tools.benchmark_unified_search` from the repository root.
Three offline CPython 3.12.14 trials used 101 timings and five separate
allocation samples per case. Each path used one catalogue read and two
profile checks on 100 lists containing 10,000 synthetic titles.

| Query | Previous CPU median range | Unified CPU median range | Median peak bytes for both |
|---|---:|---:|---:|
| First page | 0.572–0.701 ms | 0.554–0.786 ms | 8,542 |
| Page 500 | 2.016–3.176 ms | 1.994–3.172 ms | 531,478 |
| No match | 0.512–0.603 ms | 0.518–0.587 ms | 2,765 |

The first page took 0.085 ms more CPU in one trial. The other two
trials were slightly faster. No consistent speed change is established.
An explicit fixture search on page 100 scanned once. Opening details
and returning restored index 15 without rescanning that fixture.
Local details and return used three catalogue reads to recheck access.

Before accepting C2, compare cold and warm first usable rows, input to
focus, artwork memory, cancellation and Back on the same device and
dataset. Limit artwork work to visible cards. Never start source discovery
on focus. Retain a lightweight display if artwork is slow or unavailable.
Investigate regressions before rollout. These host checks exclude Kodi
rendering, network waits, file access and TV input.

### Browse one response

The [session](../tools/skin_search_session.py) keeps references to the
matching titles for one explicit synthetic response. Use Next, Previous
or a media filter without repeating the lookup. Up to 2,000 titles can
match. Only the visible page needs display labels. A different filter
returns to page one. Back rechecks the original local filter and page.
Close and discard pages and details on exit, access loss or cancellation.

[Paging tests](../tests/test_skin_search_session.py) cover a series search
from local page two, overlapping movie and series IDs, a withdrawn list
and all 100 synthetic pages. With 2,000 hits the first screen formats
20 labels. The full traversal formats 2,000 in total.

### Measure the layout study

The [four-tab XML](../skin/1080i/Home.xml) uses plain text captions
and a filter-specific feature while artwork is unavailable. Only tabs
and filters receive focus. The [Search example](progress-workloads.md#preview-the-first-local-search-match)
features the first local result under the query and keeps the explicit
Trakt action separate from local filtering.
The XML does not invoke the Python rehearsal or send a query.

On CPython 3.12, parse the in-memory XML bytes with ElementTree.fromstring
101 times, timing each with process_time_ns. Separately trace five parses
with garbage collection before each and compare the median peak. The
37-control baseline at 754c9bb took about 0.19 ms and 124 KB. The
73-control version took about 0.38 ms and 224 KB. The prototype costs
more to parse even without textures. Keep that cost out of installed
Video and compare rendering and navigation on Kodi before acceptance.

## Choose visible lists

In [Settings](../tests/test_skin_visibility.py), start with none and
pick two of 100 pins, show all or cancel. To preserve hidden exceptions,
[narrow the checked rows](remote-journeys.md#narrow-home-without-restoring-hidden-lists).
Order and pins survive visibility changes. Save separately. This changes
only the local layout. Settings shows all pins, creators and visibility.

### Remote shortcuts

The [remote rehearsal](../tests/test_skin_remote.py) starts on the Home
tab. This is a Python interaction model. The separate static XML study
still focuses the filters and does not dispatch actions.

| From Home | Keys | Result |
|---|---|---|
| First mixed card | Down | Focus the first card directly |
| Details | Down, Select | Show details without searching for sources |
| Filter first | Select, Right or Left, Down | Enter Movies or Series without loading the mixed page first |
| Return from details | Back | Recheck the exact row, page and title |

Down into a mixed window reads at most two pages of 20 cards each.
Hidden pins still need membership checks to handle withdrawn access.
Home checks all pins for withdrawals and returns at most the requested
rows plus one continuation. See the [latest measurements](progress-workloads.md#open-one-row-among-100-pins). Restoring nonempty pins still collects all headers. Do not assume
constant cost for arbitrary list counts.

### Cost of the first row

The earlier comparison measured one requested row against `04c8dd3` using the same 100 lists and
10,000 titles as the [first-row measurement](#measure-the-first-home-row).
On CPython 3.12.14, alternate 101 timings per version with perf_counter_ns.
Collect five separate peak allocation samples after garbage collection.
Measure reads separately. Figures show median before → after.

| Pinned / visible | Warm headers returned | Warm µs | Warm peak bytes | Cold µs |
|---|---:|---:|---:|---:|
| 3 / 3 | 100 → 3 | 42.6 → 30.0 | 8,024 → 4,498 | 763 → 739 |
| 100 / 3 | 100 → 3 | 49.2 → 32.9 | 8,024 → 4,618 | 902 → 877 |
| 100 / 100 | 100 → 100 | 51.8 → 37.4 | 8,024 → 5,458 | 888 → 835 |

Both paths read one page with six warm or eight cold profile probes.
Cold peak allocation rose by eight bytes in each case. The timings
exclude real storage, network, artwork and Kodi rendering. Check these
costs with a remote before accepting the design on a device.

### Find pins in Settings

The [offline picker](../tools/skin_visibility.py) shows ten labels at a
time without opening title pages. Clear the current selection, filter by
name or creator, check a list and repeat. A new filter keeps previous
checks. Clear and All affect the whole selection, even when filtered.
Apply stages the edit in saved order. Save persists it. Back cancels the
picker. A profile change or withdrawn pin stops the interaction.
[Tests](../tests/test_skin_visibility_picker.py) select lists 98 and 1
from 100 without paging through the other 98.

### Navigate a large Home

Compare with 63716ab on CPython 3.12.14 using 100 fabricated lists of
100 titles. Alternate 101 samples per version. Cold figures include
restoring the in-memory layout and requesting one mixed row.

| Pins | Median µs before → after | Peak bytes before → after |
|---|---:|---:|
| None | 682 → 424 | 38,847 → 29,568 |
| First three | 657 → 426 | 38,967 → 29,568 |
| Last three | 708 → 622 | 38,967 → 29,568 |
| All | 765 → 703 | 47,404 → 36,785 |

Header matching stops once every saved pin is found. Late or missing
pins can still require the whole catalogue. Hiding keeps a saved pin.
Reopening the editor from temporary POSIX storage with all 100 pinned
took 1.93 → 1.52 ms without opening Home.

With all 100 visible, [remote navigation](../tools/skin_remote.py)
retains up to two rows of 20 cards while browsing. Every move checks
access. Opening details and returning both read fresh data. Two trials
gave these ranges of medians. Peak allocations use the median of five
separate samples after garbage collection, excluding fixture setup
and any previously displayed window.

| Keys | Preview reads | Time before → after in ms | Peak bytes |
|---|---:|---:|---:|
| First Down | 2 → 2 | 0.056–0.062 → 0.059–0.064 | 8,923 → 8,923 |
| Then 19 Right | 38 → 0 | 1.714–1.884 → 0.184–0.191 | 31,072 → 3,694 |
| Instead 99 more Down | 296 → 98 | 16.299–16.590 → 6.472–6.725 | 156,363 → 71,927 |

First entry was slightly slower. These local measurements exclude
Kodi rendering, remote input latency, artwork and service requests.

### Return to a filtered search

Keep the session open during the [Video journey](../tests/test_skin_search_journey.py).
One explicit synthetic lookup supplies 82 hits. Filter to Movies, open
a title on page two, cancel source selection or choose a local recording
fixture. A matching stop restores that selection once. Page three uses
the same response. Back from either the result or session rechecks local
page two and closes the session. Changing the page or selection retires
the previous return target. No focus change starts playback.

### Type locally and choose an episode

The [Search controller](../tools/skin_typing.py) keeps the latest text and
filter until the interface calls flush once per input turn. It introduces
no timer. In the [typing tests](../tests/test_skin_typing.py), five edits
in one turn need one local read and two profile checks. Search Trakt
adds two checks and one synthetic scan. Filtering and paging reuse the
response. Back reads the local page again. New text retires earlier cards
and details. This measures calls, not hardware keyboard latency.

On a Search series, [Next](../tools/skin_next.py) now offers the same
verified successor as Home. Explicit confirmation chooses the episode.
The viewer can still decline or pick manually. A separate Video action
is required to choose a personal source. Changing the filter while the
source picker is open prevents recording.

### Choose a source with the remote

[From Home](../tests/test_skin_remote_source.py), press Down and Select
for details. Only the current panel accepts a source request. A series
requires a separate aired episode selection. Cancelling leaves the panel
available. After acceptance the model waits for the matching terminal
callback before it can restore the exact card once. Losing access clears
the return. This rehearsal uses recording fixtures. Real callback delivery,
device navigation and recovery from a missing stop remain unverified.

[Confirm Next](../tests/test_skin_remote_next.py) on either remote to
choose an aired episode. Declining clears the choice. A change in history
during confirmation prevents handoff. Source choice stays separate.

### One recorder across tabs

[Home and Search](../tests/test_skin_video.py) share a recorder when
the offline tab bar receives a cancellation probe. Select details, then
request sources. The [picker](../tests/test_skin_source_picker.py) shows
numbered local files and supplied links, check times and separate notices
for unsupported matches and failed checks. Back keeps details open.

[Recording status](../tests/test_recording_status.py) reports AV start
and terminal events separately per attempt. An unseen event becomes
pending on capture, even if never delivered. Completed deliveries without
acceptance leave it unconfirmed. Later duplicates cannot undo acceptance.
Only a matching accepted terminal event permits return. In the fixture,
stop at 65 minutes on Home, select the same movie in Search and choose
the newer Trakt position at 40 minutes. The recorder checks the landing
before a separate subtitle request. Switching tabs reads no new sources.
These observations cover one editor session, without Kodi or live Trakt.

### Compare saved positions

After a separate local source choice and recorded AV start, the
[starting position picker](../tools/skin_startup.py) shows the verified
position, origin and UTC activity time when available. Matching positions
share a row. Start from beginning and Cancel remain distinct. A media
mismatch shows relative edition and duration information without exposing
file or edition identifiers. Choosing that resume row needs confirmation.

The [recording journeys](../tests/test_skin_startup.py) check the separate
landing observation, subtitle dialog and return to Search or Home.
Opening subtitles first closes the prompt opportunity. Opening them
inside a resume choice fails. No dialog issues a seek or starts playback.

### Deep Search memory

Run `python3 -m tools.benchmark_unified_search` with the same mixed
10,000-title fixture as the earlier Search comparison. Compare 869627b
with separate movie and series maps that reuse integer IDs. Three runs
per version on CPython 3.12.14 used 101 timings and five separately
traced peak samples per case. Each query still used one catalogue read
and two profile checks.

| Case | Median CPU range before → after in ms | Median peak bytes before → after |
|---|---:|---:|
| First page | 0.869–0.917 → 0.886–0.973 | 8,542 → 8,795 |
| Page 500 | 2.539–3.348 → 2.731–2.802 | 531,478 → 370,606 |
| No match | 0.859–0.887 → 0.919–0.946 | 2,765 → 2,893 |

Deep-page peak allocation fell 30% for this mix. The saving depends on
how many series match. First-page and miss allocations rose slightly and
misses were slower. The [alias check](../tests/test_skin_deep_search.py)
covers a later name for an earlier title and withdrawal during the read.

### Choose a season and return to a saved title

[Search details](../tests/test_skin_search_info.py) format the selected
fixture's optional overview and Trakt rating with vote count. Local and
explicit results keep separate descriptions. Cards do not format the
description. The panel reuses the same fresh selection read for metadata.

[Saved Video progress](../tests/test_skin_saved_search.py) requires an
independent match to a saved visible pin, the current mixed list page and
the exact authorized file. A match on Search page one can belong to page
two of the list. An episode also requires a current explicit choice.
Retyping during the check discards the panel.

The [season picker](../tests/test_skin_seasons.py) lets Home and Search
present 50 seasons and then 24 episode labels in the 1,200-episode case.
It costs one additional local series read to recheck a selected season.
A single eligible season skips that menu. Episode and source selection
remain explicit. Older series snapshots invalidate the choice.

With 100 visible pins, revisiting cards 43 and 26 of the last two Series
rows from row 98 took two Down presses instead of 69 directional presses
in the [remote model](../tests/test_skin_remote.py). Each saved page needs
one preview. A shared visible window needs none. Leaving for Home or
filters clears the remembered positions.

One paired run of the unified Search benchmark against e2256ff used
101 timings and five peak samples on 10,000 titles without descriptions.
Local details and Back still needed three title reads and seven probes.
Median CPU time rose from 2.050 to 2.128 ms and peak allocation from
11,280 to 11,872 bytes. The explicit response retained index 15 without
another scan. Its details and Back rose from 0.068 to 0.074 ms. These
costs exclude fixture setup, rendering and service latency.

### Move between four tabs

The [offline tab bar](../tools/skin_tabs.py) opens only the chosen section.
The [integrated checks](../tests/test_skin_tabs.py) use 100 synthetic lists.
Cycling through all four tabs makes zero profile probes. This Python model
does not register a Kodi window or change the XML study.

| Starting at Home | Keys | Outcome |
|---|---|---|
| Home | Down | Focus the first available card |
| My List | Right, Down, Down, Select | Preview the focused list before any explicit pin |
| Search | Right, Right, Down | Enter local text input without scanning a Trakt fixture |
| Settings | Left, Down, Select | Open the visibility picker with a supplied dialog |

Settings uses the same saved editor as Home. Apply stages a change.
Save persists the layout separately. Selecting only row 99 of 100 and
returning to Home needs just one title preview. The Privacy control is a
navigation placeholder. It performs no account operations.

On [My List](../tools/skin_list_remote.py), use Up and Down for individual
headers and Left and Right for ten at a time. Preview pages hold up to
20 titles. Back restores the selected list before leaving the filter.
Pinning is a separate local edit.
On 100 lists of 100 titles, reaching the last list from the My List tab,
previewing and returning took 14 keys with ten Right presses versus 103
keys with single steps. Header scans fell from 101 to 12 and profile
checks from 206 to 28. Both routes read one preview. Each header scan
still reads all accessible summaries and formats up to ten labels.

On [Search](../tools/skin_search_remote.py), Left and Right move among
cards and pages. Up opens filters. Down from local cards focuses Search
Trakt. Only Select there reads an explicit fixture. A rehearsal opens the
second result, chooses a local recording and delivers a stop. The same
card is restored once. Back and Up restore the earlier local focus.
The whole journey scans the fixture once. Tab navigation cannot dismiss
a pending recording. A missing terminal callback remains a device risk.

From a local card, Select opens details in one key with two additional
local reads and five profile checks. Down, Select, Select opens the first
explicit Trakt detail in three keys with one fixture scan, nine profile
checks and no additional local reads. These counts exclude text input.

The current Search panel can explicitly request a verified saved position
from the same editor. The new panel replaces the old one. Returning to
the card retires both. Supply query_label for display and keep the raw
query for keyboard edits only. Neither value is saved.

### Find and position a list

From a completed local title search, use matching_lists to look for the
same text in list names and creators. This separate local action respects
the movie or series filter. It opens no title previews until Select.
A creator can match even if no title matches. Back checks the earlier
card again. An empty match cannot send a Trakt request on Select.
Use My List for explicit pinning. Changing text closes the list preview.

In Settings, [reorder](../tests/test_skin_order.py) can filter to pin 99,
select it, preview First and apply. Hidden rows keep their visibility
and count toward absolute destinations. Cancel discards the preview.
A separate Save persists the staged order. A profile switch or a missing
pin during the edit prevents applying an outdated position.

The [header rehearsal](../tests/test_skin_list_remote.py) now reuses one
local set of headers while the section stays open. The two paths to the
100th list described above each scan headers once when access is stable.
The 14-key route still makes 28 profile checks, the 103-key route 206.
Each reads one preview. A withdrawal requires a fresh lookup by list ID.
Leaving the section clears the headers and query.

Three alternating CPython 3.12.14 trials against 7fccea5 used 101 CPU
timings and five separate peak samples per route, including closing the
section. With 100 mixed lists of 100 titles, the single-step median
fell from 3.734–5.411 to 0.677–1.034 ms. Jumps fell from 0.453–0.697
to 0.239–0.393 ms. Both incremental peaks fell from 8,230 to 7,714
bytes. Fixture construction, storage and rendering were excluded.
Moving pin 99 to first took four dialog replies, at most two header
scans and no previews. The four replies exclude text entry and Save.

### Manage distant pins

From a My List filter or header, [submit a name or creator](../tests/test_skin_list_find.py).
For 100 lists with 100 titles each, Down, submit, Select, Pin and Back
returned to the match in three remote keys plus submission and Pin,
excluding text entry. Page steps took 14 keys and single steps 103.
Finding a match scanned headers once and opened
no titles. Select read one preview. Pin checked the same preview again.
The full sequence made two header scans and 14 profile checks. Back
again clears the query. Search cannot pin a list. In its preview, Select after
[Find](progress-workloads.md#open-a-match-and-retry-one-reader) or
[choose a visible title](progress-workloads.md#choose-a-visible-title-without-typing)
to see details. Opening details reads no sources. Back first restores
the selected title, then the list header and the original search.

In Settings, [remove local pins](../tests/test_skin_unpin.py) from Display.
Check rows across filters and review them in Home order, ten at a time.
[Keep](remote-journeys.md#correct-home-settings) removes a row from review.
Use Undo in Display or Reorder before applying changes.
Apply on the last page stages the removal. Save separately. A rehearsal
selected two pins across two filters in six replies without opening any
titles. Removing even a hidden pin leaves the underlying list intact.
The [restart check](../tests/test_skin_tabs.py) keeps list 99 on Home
and all 100 lists in My List.

On Home, [refresh saved details](../tests/test_skin_remote_saved.py)
only for the current movie or explicitly chosen aired episode. Supply
the same editor and a separate verified Video checkpoint and grant.
Replace the old panel and request sources separately.

On either remote, read the current panel again after changing an episode
or cancelling the picker. The old episode's saved label disappears.
[Search checks](../tests/test_skin_saved_search.py) cover both changing
from episode two to one and cancelling without leaving the result.

### Reach a distant result

[Home details](../tests/test_skin_rich_home.py) format the selected
overview, rating and votes on Select. In a 100-pin fixture with 100 titles
per list, Down, Down, Select and Back used two, zero, two and two local
preview reads respectively. Only Select formatted a description. A saved
position refresh keeps it while access remains valid.

[Jump](../tests/test_skin_search_jump.py) takes a page number from a
focused result. With 1,983 matches, reaching result 1,981 from the first
card took one jump command instead of 1,980 Right presses. Local scans
fell from 99 to one. This excludes page entry. For a response already
opened with Search Trakt, [pick_page](../tests/test_skin_page_picker.py)
offers up to ten ranges and then up to ten pages. A short final page
keeps the closest available slot. Back from the prompt keeps focus after
an access check. The picker makes no additional fixture request.

Run `python3 -m tools.benchmark_skin_journey` for the [full rehearsal](../tests/test_benchmark_skin_journey.py).
In 31 runs with 10,000 loaded local titles and a 2,000-title fixture,
median wall times were 0.85 ms for coalesced typing, 0.69 ms for explicit
fixture lookup, 0.12 ms for details, 0.62 ms for cancelling a source choice
and 1.46 ms for choosing and recording. Each source prompt used one reader.
Cancellation recorded nothing. Stop restored Movies page two, ninth card,
once. Back and Up restored the second local card. There was one local scan
during typing, one on return and one explicit fixture scan. These are model
measurements excluding user input time, network, playback and Kodi rendering.

### Confirm a starting point and choose a track

In the [tab rehearsal](../tests/test_skin_video.py), start a fabricated
local recording and compare editions. For a mismatch the viewer can
select a resume row and [confirm separately](../tests/test_skin_startup_confirm.py).
The second prompt shows the selected position, its origin and the
relative edition and duration evidence. Recheck the card and progress
before asking and again on acceptance. Matching media, Cancel and Start
from beginning need no second prompt. A suggestion never issues a seek.

After a separately measured landing, request an [embedded track](../tests/test_skin_tracks.py)
by index. Numbered language codes distinguish duplicates. Unrecognized
stream names display as Unknown. A preferred language is only a hint.
A single stream list belongs to the first accepted local title and file.
A different recording cannot inherit them. A recorded selection does not
confirm visible subtitles. There is no retry or automatic subtitle search.

Either remote defers focus return while a dialog is open. A delivered
stop permits one return to the original card after dismissal. Manual
track choice and subtitle search share the startup reservation, so neither
can interrupt the resume confirmation. Device behavior remains untested.

### Open one distant Home row

From the Home filter, [pick a row](../tests/test_skin_row_picker.py).
Choose a group of ten if needed, then one visible pin. A movie filter
omits series-only lists. Hidden rows stay hidden. Closing either prompt
reads no titles. The chosen window initially contains only that row.
Up from the first visited row returns to the filter.

From a card, [visit its saved Video folder](../tests/test_skin_remote_folder.py)
explicitly. Loading rechecks the current profile before the saved list
read. Back restores the exact page, row and card. A changed revision
or withdrawn pin clears the display. Choosing row 100 and opening the
folder read that row twice, once to display it and once to verify it.
The rehearsal read the saved list once and no neighbouring titles.

For a prepared Movies selection with 100 visible pins and a single movie
per pin, [the folder adapter](../tests/test_skin_folder_cost.py) built
headers twice instead of five times against 6378c05. That reduced label
formatting from 500 to 200 while retaining 14 Home profile probes, three
Video snapshots and three guard calls. A withdrawal adds a fresh pin scan.
On CPython 3.12.14 the median fell from 1.40 to 0.52 ms over 101 alternating
visits per version after warmup with a preloaded Video result. This excludes
initial selection, storage, network and rendering.

### Limit Home and Search work

In Settings → Display, filter by a nonblank label and use **Only matches**
to replace the checked set or **Hide matches** to subtract from it.
Both affect every matching page. Review the totals and adjust individual
checks before Apply. Save separately to keep the change after restart.
The [100-pin rehearsal](../tests/test_skin_visibility_matches.py) changes
50 checks in three replies without opening title previews. Back discards the dialog.

In Search, typing stays local. On **Search Trakt**, the [offline reader](../tests/test_skin_search_loading.py)
can show loading before one explicit request. Cancel during loading skips
the read. Cancel on return discards the response before scanning it.
A failed read keeps the local selection available for retry. Only a valid
empty response means no results. Cancellation checks run between callbacks
and cannot interrupt a blocked reader.

On Home or Search details, keep the combined source picker for the
usual path. Optionally choose Local media, Supplied links or RD Cloud
first. [Back at that step](../tests/test_skin_source_groups.py) reads nothing. A scoped failure cannot launch a
different search. The user still chooses a source and a starting point
separately. Only a recording player receives a selection.

Run `python3 -m tools.benchmark_skin_journey` for a synthetic comparison.
Across 31 visits with 100 lists, 10,000 local titles and 2,000 fixture
titles, median local time was 0.81 ms. Cancellation during loading took
0.028 ms with zero requests. Cancellation after one request took 0.025 ms
with zero response scans. Explicit retry took 0.64 ms with one request
and one scan. Selecting Local media and recording took 1.79 ms with one
local read and no other provider reads. Stop restored the ninth result
on page two. Back and Up restored the second local card. These timings
exclude user input, network waits, device rendering and real playback.

### Switch subtitle menus across recordings

For [successive local recordings](../tests/test_skin_track_fixtures.py),
supply a tuple of `LocalTracks` as `track_fixtures` on the offline tab
bar. Each entry pairs a movie or exact episode with one fabricated local
file and its ordered streams. This replaces the single stream list option.
The title alone or the same file on another title cannot select a menu.
Changing a stream during selection withdraws the choice. Missing entries
clear the previous menu. Returning to an earlier recording requires a
fresh handle and a new explicit track choice. Supplied links and Cloud
results never receive local tracks.

### Jump within a preview or season

With a list preview open in My List or local Search, use the optional
[page picker](../tests/test_skin_list_page_picker.py). Each prompt
has at most ten choices. From page one of 1,983 synthetic titles, two
prompts reached page 100 with one preview read and ten profile checks.
Stepping took 99 Right presses, 99 preview reads and 396 checks. Cancel
keeps the preview after rechecking access. [Back in Search](../tests/test_skin_search_list_pages.py)
returns through the list header to the same local card. No pin changes.

On Home or Search show details, the optional [episode ranges](../tests/test_skin_episode_ranges.py)
narrow the aired episodes in story order, within a season if selected.
Use actual episode numbers at each end so gaps do not change the target.
Skip ranges at 25 or fewer choices. Even a single episode requires a
separate choice. Source selection and Next remain independent.

For 5,000 synthetic episodes in reverse order, reaching the last one
offered 2, 10 and 10 ranges, then 25 episode labels. Rechecking the
series after each range raised local snapshot reads from two to five.
Median selection time across 11 visits rose from 17.0 to 48.9 ms on
this host. The flat path remains available. These figures exclude input
time, rendering and network access. Never translate those local checks
into one service request per prompt.

### Keep artwork inside the focused row

[Home](../tests/test_skin_remote_artwork.py) and [Search](../tools/skin_search_remote.py)
return text without waiting for artwork. The optional offline pass accepts
only the current card view. It checks the focused title first, then nearer
neighbours, within one row or page of up to 20 cards. A missing or failed
lookup leaves its placeholder. Matching movie and series numbers are
distinct. Reuse ends with the pass unless a [stable palette](remote-journeys.md#slide-a-strip-of-posters)
covers overlapping slots on the same view. Cancel or
lost access discards all swatches. No path, image, URL or query enters the
[synthetic reader](../tools/skin_artwork.py).

Using the 100-list, 10,000-title fixture from `tools.skin_performance`,
open Home and separately flush a mixed Search for “Title”. Across 101
warm passes with a constant swatch and no cancellation, median time was
0.21 ms on Home and 0.12 ms on Search. Each pass used 20 swatch reads,
84 local profile probes and zero additional preview reads. A separate
traced pass peaked below 4 KiB in each case. Those probes must remain
local. These costs exclude the already loaded page, artwork decoding,
network, Kodi rendering and device memory. Synchronous cancellation can
stop the next read only. No artwork rights or device result is implied.

### Reuse a validated episode list

For a local source that replaces its entire series on refresh, pass an
[episode index](../tests/test_skin_episode_index.py) to the existing
episode chooser. Publish one complete snapshot for a single profile,
generation and show. This detaches validated aired options in story order.
Publish again after corrections and withdraw on loss of access. Invalid,
empty or older input removes the previous options. An in-place edit to
the original list cannot update this index. Use the ordinary reader for
sources that mutate their rows.

For the [long season](#jump-within-a-preview-or-season) case, include
selection and a separate explicit local recording choice. With 5,000
episodes in reverse order, choose the last item in each menu. Across
11 visits per route on this host, median processing time fell from
157.3 ms to 15.2 ms including index preparation. Both routes made nine
local series reads. A separate traced pass peaked at 927,896 bytes
with mutable rows and 463,256 bytes with the index, excluding the original
fixture. The index keeps the prepared options until withdrawal or refresh.
These figures exclude user input, rendering, hardware and service calls.

### Choose a saved start

[Home and Search journeys](../tests/test_skin_saved_startup.py) now
reopen the saved Video stop after an explicit local source choice and
the first recorded AV start. Search requires one named saved pin.
An episode also needs its original airing and identifier. The card's
progress label never supplies an offset. The viewer can choose a position,
start over or cancel. A different cut requires confirmation. A later
independent sample must match the decision. No choice issues a seek,
starts playback or edits the stop. Return restores the page or query.

For an offline timing check, create a fresh SavedStartupTests fixture per
visit. Open a later Home page or a Search series, start the recording and
reset the list counter. Time decide with row zero or Back, then time land
at 127 seconds separately after row zero. Stop and verify focus. After
two warmups, 11 visits per case gave these host medians in milliseconds.

| Case | Back | Choose resume | Verify sample |
|---|---:|---:|---:|
| Home movie on page two | 25.1 | 41.7 | 17.3 |
| Search episode | 27.6 | 42.1 | 20.0 |

Back read one local list once. Resume read that list twice and landing
once more, with zero service requests. These figures include file checks
and synthetic callbacks. They exclude viewer time, Kodi and rendering.

### Jump through local titles

From a [Home card](../tests/test_skin_home_page_picker.py), open the
page picker for the current pin and filter. Choosing page 100 in two
replies loaded just its 20 titles. Up and Down restored the previous row
and the destination. Back from details restored the selected slot.

From a [local Search result](../tests/test_skin_local_page_picker.py),
choose a range, a smaller range if needed, then the destination. Each
prompt has at most ten choices. A single remaining page opens directly.
Counting runs only on request, with the same alias and duplicate rules
as normal Search. Cancel keeps the card unless access changes.

With five lists of 2,000 movies matching “night”, time the first card of
page one to the first card of page 500 after the initial local search.
The median of three arrow runs was 1,206 ms for 9,980 Right events and
19,960 local profile checks. Across 31 fresh visits each, picker replies
4, 9, 9 (zero-based) took 4.76 ms and cancelling the final prompt took
1.90 ms. Both used 12 profile checks and zero Trakt requests. A completed
jump counted matches once and projected one destination. Separate traced
peaks were below 435 KiB excluding loaded fixtures and the original page.
These host timings exclude rendering and the viewer's input time.

### Choose a saved pin from Search

From a movie or a selected episode, [pick a list](../tools/skin_saved_pin.py)
to check saved Video progress. Match by media type and ID, even when a
public title differs from its local name. Only offer pins visible in both
the saved and current layouts. A single match still needs a choice. Back
keeps the details panel without reading the Video list or checkpoint.

[The recording journey](../tests/test_skin_saved_pin_flow.py) carries
that choice into the first local startup without a second list prompt.
It verifies the same saved layout and membership again. Saving a new
layout, even with identical pins, invalidates the choice. Returning to
the results forgets it. Episode, source and resume choices stay separate.

In the [100-pin fixture](../tests/test_skin_saved_pin.py), each list
contained one alias of the same movie. Opening the chooser and selecting
the last option twice took about 1.3 ms on this host for both local and
explicit fixture results (31 trials after two warmups). One membership
scan, no preview loads or Video requests. This excludes the subsequent
progress read, rendering, viewer input and any network wait.

### Save a measured stop

[Home and Search](../tests/test_skin_saved_stop.py) can record a partial
stop in the private synthetic Video journal before returning to the
original card. A queued stop is insufficient. Require its delivery and
a measured position from the original file. If the viewer chose resume
or start over, verify the landing on the same edition and duration first.
A supplied source, error or episode replacement cannot save a local stop.

On page two, resume at 127 seconds, measure a rewind to 40 seconds and
stop. Reopen the profile to see 0:40. From Search, select a series, an
aired episode and one saved pin. Stop at 200 seconds and reopen the same
episode in a fresh session. A different episode ID has no claim on that
position. Confirm the independent sample and return to the Search card.

[First stop checks](../tests/test_skin_first_stop.py) distinguish the empty
initialization marker from a competing widget save. Recheck membership,
permission and recording identity before committing. Failure leaves
return available. This exercise uses temporary local files only. It
sends no service updates and makes no claim about device storage.

### Jump and return with a remote

From Home, use [Jump](../tests/test_skin_tab_jump.py) to choose a visible
row without opening its neighbours. From a card, use Jump again to choose
a page. My List previews and Search results share the page command. Each
dialog shows at most ten choices. Back from a cancelled row picker leaves
the Home tab focused. Settings still determines which pins appear.

With 100 visible pins and 1,983 movies in the last pin, reaching the first
card on page 100 took two commands, four dialog replies and two previews.
The same destination took 100 Down and 1,980 Right events with 199 previews.
Replies exclude movement within dialogs. No hardware key is assigned.

Unified Search now [stops collecting cards](../tests/test_skin_card_projection.py)
at the requested window. It skips playlist membership collection until
needed. A late matching alias can still require checking the full catalogue.
A second profile probe checks access before display.

Run `python3 -m tools.benchmark_skin_journey` on the saved-stop baseline
and this change. Across three alternating runs of 31 synthetic visits per
revision, median local time fell from 1.012 to 0.085 ms and Back from
1.060 to 0.128 ms (medians of run medians). The workload used 100 lists,
10,000 local titles and 2,000 fixture titles. Local and Back each scanned
once. Cancelling before lookup read nothing. Explicit lookup made one
fixture request. Returning restored result nine on page two and then
local result two. These host timings exclude device rendering and input.

### Choose a last Home row

In Settings → Display, clear the text filter and choose **Keep through
here** on a checked row. Review the checked count and adjust individual
rows before Apply. Save separately. Earlier hidden pins stay hidden and
later rows remain available in Settings. The edit only changes current
checks. It sets no permanent cap on future pins.

In the [remote rehearsal](../tests/test_skin_trim.py), 100 pins with
99 visible rows became three visible rows in two replies, including
Apply. Settings made two header reads and no title previews. Reopening
after Save retained the custom order and all 100 pins. Cancelling the
review left the prior selection intact.
