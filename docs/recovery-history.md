# Earlier HomeFX recovery evidence

These estimates describe their original checkpoints. See [current progress](progress.md) and the [backlog](backlog.md) for remaining work.

## Recording and Search

### Local title search

[Search allocation](skin-plan.md#measure-local-title-search) fell from
861,974 to 530,494 peak bytes on page 500 of a synthetic 10,000-title
catalogue. S06 stays at 40% pending artwork rights and device measurements.
This measurement alone did not change the playback critical path.

### Manual subtitle selection

The [recording adapter](../tests/test_native_adapter_tracks.py) now carries
an explicit embedded track choice through to the same recording and back
to a reordered saved movie. Cancelling chooses nothing. A stop during the
setter leaves the result uncertain. The offline recorder cannot confirm
visible subtitles or synchronization, so P04 remains at 55%.

### Saved folder recovery and memory

T07 moves from 65% to 70%. The [recovery rehearsal](catalogue-workloads.md#recover-a-saved-folder)
checks the visible countdown, blocked sibling route and complete recovery
across fresh Video invocations. The 41-item mean rises from 62.62% to
**62.74%**. Hardware measurements and the persistent cache decision
remain open, so the hours and critical paths stand.

S04 stays at 55%. A [smaller display window](skin-plan.md#open-a-saved-video-folder)
cuts the peak allocation for an already loaded list. The full list read
still dominates peak memory.

## Development Video

### Readiness after PR #191

#### Read-only browsing and recovery through PR #191

- **Fewer reads.** [Continue watching](../tests/test_continue_library.py)
  skips detail requests for watched movies. A fixture with 50 watched
  movies needed only the pause and watched-history reads. The
  [combined catalogue](selected-catalogue.md#updates-and-limits) skips
  list discovery for empty or oversized selections and sorts only matching
  titles in date folders.
- **Account changes and shutdown.** [Trakt reads](architecture.md) stay
  tied to the account that opened a view, including later pages. Reopen
  the view after an account switch or required refresh. [Account checks](provider-account-flow.md)
  suppress stale prompts. [List selection](../tests/test_trakt_list_ui.py)
  stops an uncommitted save on shutdown and preserves a completed save.
- **Verification.** Use the [test index by scenario](../tests/README.md)
  and [release notes](recent-releases.md) to match checks to features.
  [Offline workloads](catalogue-workloads.md) measure request counts and
  local processing. Skin timing and focus still need the TV checks above.

### Comparing views and recovering saved rows (PRs #126–137)

- **Build and recovery (#126–129, #133).** The phone guides show the
  verified download identifiers. [Check installed files](install.md#check-the-installed-video-build)
  against the local build record, inspect the shared Trakt wait offline
  and confirm before dropping missing selections. The list and catalogue
  timers separate initial lookup from content loading.
- **Finding lists and titles (#130–132).** [Find a list by name](widgets.md#find-a-saved-list-by-name),
  distinguish matching names by saved position or check for missing
  positions without replacing the selection. Search one list or compare
  titles across lists with UTC date filters.
- **Calendar and pauses (#134–135).** [Browse seven UTC dates](calendar-widget.md#browse-by-utc-date)
  on the personal calendar or narrow it to selected shows. Separately,
  [find a paused title](continue-widget.md#find-a-paused-title) across
  the account. This reads history and matches movie or episode titles locally.
- **Progress (#136–137).** Compare eight [movie groups](combined-movies.md#compare-movie-groups)
  or eight [show groups](show-dashboard.md#compare-the-eight-groups)
  from one confirmed load per comparison. [Browse unwatched episodes by show](selected-series.md#browse-unwatched-episodes-by-show)
  in story order. Offline, comparing the eight show groups took 36 GETs
  versus 288 for opening each folder separately. The episode browser took
  46 versus 138 for three folders. Saved widgets still refresh independently.
  Device latency and focus remain unverified.

### Saved rows and account recovery (0.17.38 through 0.17.41)

The [personal calendar](calendar-widget.md) can filter episodes to selected
shows. The [catalogue](selected-catalogue.md#separate-movies-and-shows-01740)
offers separate movie releases and show premieres. Both use metadata without
reading watch history. The picker builds the folder choices together from
one local snapshot and checks the account again before returning them.

[Login checks](provider-account-flow.md) preserve the existing grant when
replacement confirmation times out. [Request deadlines](trakt-authentication.md)
include connection setup and quota checks. The [offline widget workload](widget-load.md)
shows how a row can be busy while another refreshes the same login. Verify
[reopening on TV](testing-on-tv.md#follow-up-checks-once-the-row-works)
without disconnecting.

### Progress and recovery (0.17.33 through 0.17.37)

#### Source checkpoint after PR #94

[PR #94](https://github.com/susanto-dev/homefx/pull/94) merged at `3edfca5`.
See the [publication record](releases.md#verified-publications-through-pr-98)
for the 0.17.37 baseline.
Development Video added [movie progress filters](combined-movies.md),
[show availability and pause views](show-dashboard.md), four
[episode date windows](selected-series.md) and separate movie and episode
[Continue watching rows](continue-widget.md). [Personal calendar](calendar-widget.md)
tiles and details show UTC air times.

#### Readiness after PR #94

The [offline ten-show workload](progress-workloads.md#local-work-during-rendering)
used 99 preference transactions per render, down from 195, with the same
36 simulated GETs. The [restart tests](testing-on-tv.md#what-the-offline-restart-tests-cover)
distinguish a local cooldown before token refresh from a server rejection
after dispatch. Neither test measures TV performance. [Playback guards](playback-plan.md)
and Trakt writes remain offline only.
