# Complete project backlog

[63% across 41 items · 152–268 hours left](progress.md)

## Owner rulings and next work

Follow [product boundaries](decisions.md#2026-12-29--product-and-distribution-boundaries)
without downloads.
[Movie return and account recovery](progress.md#returning-to-a-saved-movie)

- **P01, P03–P06** — Add the [Galaxy S23 airplane mode check](playback-plan.md#phone-airplane-mode-check)
  to the authorized local milestone. Keep managed offline copies deferred.
- **B10, Q04** — Log device, Kodi, skin, dataset and cache state.
  Time cold first widget, warm reload, long lists, selection
  and handoff. Compare requests, memory, focus and cancellation.
  Keep audits off startup.
- **R5** — [Discovery](../tests/test_source_discovery.py) blocks search
  on view loss. A profile switch blocks title reads and the picker.
  A changed empty list or clock failure blocks automatic search.
- **G02, G03, Q01, Q02, R02, R03** — Follow the [brand and release review](security.md#brand-and-release-review).
  Public guide wording verified after #285. Keep artwork rights,
  third-party terms and the R7 licence decision open.

B04, B11 and T07 share a [midnight recovery check](progress-workloads.md#recover-across-midnight).

Verify [Kodi widgets](widgets.md) before the optional skin.
B10 and Q04 [platform checks](development.md#platform-verification)
reject alternate entry points.

B10, P04 and Q04 compare first open and reopen for saved widgets and paged
folders. Verify [movie return](playback-plan.md#return-to-a-selected-list),
Back, focus, timing and memory on device. [Episode return](playback-plan.md#return-to-a-selected-episode)
covers changed progress, filters and disconnects. Time seasons and episodes separately.
P01 and P03 cover [Video sources](playback-plan.md#personal-sources-from-a-saved-video-row)
and [tagged local selection](progress.md#personal-menu-to-local-recording). R4 and R5 cover [Cloud](playback-plan.md#existing-cloud-download-from-video)
confirmation and return. A [host link](playback-plan.md#supplied-host-link-from-video)
requires a one-use action. A lost reply blocks resubmission across restart.
P05 connects [resume](progress.md#tagged-resume-and-return) to
[continuous viewing and Next](progress.md#from-a-recording-to-next)
offline. Verify landing and callback attribution on TV.
P03 rejects swapped readers and late samples on Video. Home also checks
[terminal events at dispatch](../tests/test_skin_discovery.py).
[Supplied media](../tests/test_direct_media.py) and Cloud reject a
replacement reader even on the same URL. Live playback stays off.
P04 and P05 bind [Video controls](playback-plan.md#local-video-controls-after-av-start)
to both resume attempts. Block detached readers and pending samples before
landing reads. Recheck Cloud rights locally for [provider controls](playback-plan.md#manual-tracks-on-supplied-media-and-cloud)
and D05 grants after the final Video probe. R9C rehearses [Trakt resume](playback-plan.md#resume-on-supplied-media-and-cloud)
on both routes. Recheck saved rows and recorder identity before reads, prompts and landing.
Keep local bookmarks local. Verify landing, subtitles, focus and
cancellation separately on Android.
P04 and P05 also cover [a measured local stop across a simulated restart](playback-plan.md#reopen-a-local-recording-after-restart).
[Last-view checks](../tests/test_widget_target.py) block stale history, list,
subtitle, stop and resume actions after profile changes. Verify offline resume on the Galaxy S23
after approval. Managed copies remain deferred.
R9C also [compares a reopened stop](../tests/test_widget_restart_comparison.py)
with a separate synthetic Trakt observation when available. A newer local
rewind can invalidate a completion. A changed activity during a private
read cancels the pending choice or landing. Verify actual device timing
and cross-device freshness separately.
For R9C, [completion checks](../tests/test_widget_retirement.py) now reopen
the local profile after a verified completion, pause or ambiguous result.
Verify storage failures and the actual resume prompt separately on device.
P05 and P06 require [completion evidence](playback-plan.md#completion-from-a-saved-video-row)
from the original recorder. Reject detached readers through acknowledgement.
[Next](progress.md#next-from-a-personal-source) rechecks both episodes.
[Home Next](skin-plan.md#confirm-next) needs TV focus checks. Keep autoplay off.
D05 rechecks the saved row and grant before Cloud recording.

[HomeFX Skin R10 and R11](decisions.md#2026-12-29--homefx-skin) add a parallel
[skin track](skin-plan.md#parallel-batches). S01–S03 run offline.
[Local Search](skin-plan.md#search-a-title-and-preview-its-lists) previews by ID.
S04 [opens saved folders](skin-plan.md#open-a-saved-video-folder). [S05 and S06](skin-plan.md#preview-a-public-list-and-refresh-home)
cover previews, [saved refresh](skin-plan.md#reopen-a-saved-home) and visible rows.
[Home windows](skin-plan.md#measure-the-first-home-row) scan headers once while stable.
[Search](skin-plan.md#measure-local-title-search) now uses 38% less peak
memory on the last broad page in the local sample. Verify on TV.
[S07](skin-plan.md#return-from-details) rejects future pauses and withdrawn episodes.
[R5 personal discovery](skin-plan.md#choose-a-personal-source-from-home) now measures scoped and combined
fixture reads from Home. External discovery and real playback remain disabled.
[Explicit local selection](skin-plan.md#record-a-local-choice) now exercises the recording player
and returns to the original filtered card after a correlated stop.
[Home controls](skin-plan.md#resume-and-subtitles-on-the-same-recording)
pin resume and subtitles to the original recorder and reader.
Verify rendering, discovery and distribution separately. [Saved rows](skin-plan.md#reopen-a-saved-home)
survive a simulated restart. Verify storage and disconnect on device.

The [first seven rulings](decisions.md#2026-12-29--owner-rulings-r1-through-r7)
and [R8B and R9C](decisions.md#2026-12-29--r8b-and-r9c) settle direction. The [follow-up batches](playback-plan.md#follow-up-batches)
track implementation and verification within existing items. Keep live
actions disabled and MIT unchanged pending the relevant checks.

### Recovery after interrupted confirmation

R2 and R3 [guard journal access](playback-plan.md#recovery-during-confirmation)
against reentry and delayed initialization after loss. A nested list choice
fell from 254 to 0.03 ms median in five synthetic runs. Verify on Android.

[Saved Video actions](playback-plan.md#account-actions-from-saved-video-rows)
share offline recovery. R2 supports whole shows from lists. [List replies](../tests/test_list_restart.py)
claiming success with a retry delay stay pending until readback.
R3 checks the reporter before reads and retries. Never replay an
unacknowledged Mark watched. [Ambiguous corrections](../tests/test_history_restart.py)
survive restart. Check new records for damage before reading history.
Verify widget focus and cancellation on device.

[Home card actions](skin-plan.md#check-a-list-or-viewing-change-from-home) now rehearse R2 and R3
with private restart checkpoints. Verify real service and device behavior separately.

- R3 keeps a correction pending when a competing reporter appears during
  the action or readback. Verify the exact remaining plays after restart
  with exclusive reporting restored. If the last reporter check fails
  before the first submission, release the unsent reservation only for
  the same profile. A vetoed retry retains the original uncertain result.
  [Restart tests](../tests/test_history_restart.py) also cover failed cleanup.
- R4 [rejects changed Cloud dialog titles](../tests/test_widget_cloud.py)
  before readback. [Host checks](../tests/test_direct_restart.py) cover
  pending resolution at account lookup and confirmation, shutdown during
  journal reads and late account changes. Cancellation before dispatch
  leaves no marker. A lost reply blocks replay across restart.
  A blocked choice cannot authorize a second submission. A second picker
  [checks the durable marker](../tests/test_direct_overlap.py) during the
  simulated response without waiting on the first request's journal lock.

See the [recovery checks](playback-plan.md#recovery-during-confirmation).
G01 also has [updated package evidence](licence-review.md#offline-development-package-check)
for both Development builds. MIT remains in force.

### Offline selection checks

- P01 and Q04 [check mutable grants](playback-plan.md#measuring-discovery-waits)
  once per poll per title. [Picker](progress.md#offline-dispatch-and-picker-timing) and [first sample](progress.md#time-to-first-sample).
- P01 stops a personal or external read when the selected title changes
  during the account check. A profile change also stops further personal
  reads, cancels a pending host choice and prevents restoring the previous
  profile’s focus or reading resume data for its callback, even when both
  profiles share a generation. Keep external
  wait time separate from discovery.
- P01 and Q04 [check for shutdown](../tests/test_source_discovery.py)
  after the final view probe. Count reads but no selectable result if
  the picker cannot open. [Video tests](../tests/test_widget_discovery.py)
  retain first match and failed waits. Busy requests preserve timing.
- S03 [rejects stale saves](skin-plan.md#reopen-a-saved-home) after pin
  withdrawal or an edit during the last account check.
- P03 and P04 [discard a timer sample](../tests/test_native_sampling.py)
  on pause, recorder replacement or a changed file or timer reader.
  Verify pause and bookmark delivery on device.
- P04 [binds each track index](../tests/test_native_adapter_tracks.py) to its dispatch. [Check both reader and setter](../tests/test_native_tracks.py).
  Pin player and file reader from source choice through subtitles. A control
  change during dispatch leaves the outcome uncertain. Never retry automatically.
- P06 checks completion before Next approval and source choice.
  Lost access stops series reads. Lost reporting ownership ends the
  [offer](progress.md#next-on-a-long-show). Checking all 5,000 fixture rows again
  used 0.46 MB peak in Python, down from 2.82 MB.

See the [offline checks](playback-plan.md#offline-selection-checks).
Device checks remain open.

### Changes during confirmation

For R2, [retry after restart](../tests/test_list_restart.py) checks whether
the original add landed or ownership changed. An echoed list ID cannot prove
access on first use or retry. A blocked retry stays pending until readback.
New pending records detect accidental changes to the destination, title,
kind or operation before recovery reads any list.
For R4 and R5, [source handoff](../tests/test_source_handoff.py) must keep
the same title and provider profile from selection through resolution.
P06 keeps Next and return focus bound to the completed recorder and
reader. Live list changes and playback remain disabled.

B05 and B06 recheck rows after account probes. Home and Video skip history
reads for new prompts while corrections or reports are pending. P05 drops
interrupted pause reports but keeps the recording. Check focus and callbacks on TV.

### Resume and Next follow-up

P06 checks the [episode ID](../tests/test_native_return.py) from Continue,
a selected episode or an approved series handoff before prompting. A
conflicting show ID blocks the offer. After return to the list, verify on
device that a delayed Next request cannot reopen the prompt.

The [offline review](playback-plan.md#completion-and-resume-evidence)
now covers different cuts and durations, early pauses and malformed
position readings. P05 still needs device evidence for timing, focus
and the actual position after a confirmed choice.

P05 and P06 now have [offline handoff checks](playback-plan.md#completion-and-resume-evidence).
On TV, compare an accepted resume with the first measured position and
check that correcting watched history during an offer blocks the next start.

### Read-only search follow-up

Development checks the account again after the last cancellation poll
before revealing [timing results](catalogue-workloads.md#optional-timing-check-on-the-tv).
A simulated disconnect discarded the previous account's totals.

Change a query within the [calendar week](calendar-widget.md),
[movie group](combined-movies.md) or [episode group](selected-series.md).
The offline checks cover a new search after a miss and preserving the
original page. Navigation added no requests after loading 1,000 calendar
episodes, 9,000 movies or 960 unwatched episodes in separate fixtures.
On TV, check that cancelling a replacement retains focus and Back returns
to the original group or day selector.

[Repeat searches](catalogue-workloads.md#repeating-a-search) cover a miss
and a narrower second query at the single-list and combined limits.
On TV check memory and focus after cancelling a replacement query. The
saved-list name finder exits on cancel, while title search keeps its page.

B02, B04, B07 and T07 share two device checks. Correct a typo with
[Change search](continue-widget.md#find-a-paused-title) and verify the
scope and focus. In [combined search](selected-catalogue.md), compare
Lists at search time with a fresh containing-lists folder. Check Back
from details before opening the folder, which ends the search.

### Viewing corrections and source timing

The [offline history picker](../tests/test_history_prompt.py) distinguishes
viewings by ID when the latest timestamps tie. Confirmation explains
whether another play keeps the title watched. No automatic retry follows
a lost response. The [discovery benchmark](playback-plan.md#measuring-discovery-waits)
separates the first match from the first selectable choice. A timeout
alone never triggers external search.

### Package capacity

B10 and Q04 [reuse list shortcuts](recent-releases.md#list-menu-commands-01798)
within a single render. Check first usable render and focus on Android with
the existing widget URLs. Preview 0.17.98 uses 112 of 128 records. Reserve
one of the 16 remaining slots for a Video revert. The [skin inventory check](licence-review.md#skin-prototype-and-published-archives)
confirms that these archives do not include the prototype layout or fonts.

### Reconciliation after PR #240

[Main at f0044c2](https://github.com/susanto-dev/homefx/commit/f0044c274ad272e55b45fb5670a150bcdfe87c51)
contains Preview 0.17.94 and 108 of 128 package records. Since #234, saved rows use
less cache memory, Trakt validates pages before fetching more, and offline
provider and playback checks handle interrupted sign-in, stale resume and
subtitle events, and cancellation before resolution.

| Work remaining | Items | Next evidence |
|---|---:|---|
| Device and browsing checks | 18 | Restore one saved row, compare lists and history with consent, then test Preview upgrades on a disposable profile. |
| Native playback and provider sessions | 10 | Check callback identity across local, supplied and provider routes. Verify local media on TV before trying an authorized provider link. |
| Lists, corrections and reporting | 4 | Verify corrections and reporting across restarts without replaying uncertain actions. |
| Access, optional adapters and rights | 4 | Complete the [licence review](licence-review.md). Keep Trakt private and Umbrella optional. |
| Release and security safeguards | 5 | Maintain dependency audits and rollback checks. Verify private findings when available. |

The [item mapping](#what-remains-across-the-41-active-items) counts each item
once. No further policy choice blocks offline work. Device evidence, service
consent and rights clearance remain separate from passing automated tests.

- **R5** — [Source menu scenarios](../tests/test_personal_sources.py) cover
  personal checks. Matches and unknown Cloud results block automatic
  external search. [Timed local-only selection](../tests/test_source_discovery.py)
  skips other readers. [Cloud selection](../tests/test_cloud_selection.py)
  checks the download before and after confirmation. [Cloud callbacks](../tests/test_cloud_handoff.py)
  survive menu row reuse after dispatch while owner and rights checks continue.
  [Supplied synthetic media](../tests/test_direct_media.py) goes directly
  to a recorder. Host links require separate confirmation.
  [Provider rehearsals](playback-plan.md#provider-handoff-rehearsals)
  check existing cloud media in a recorder and block replay of an
  uncertain host request after restart. Live cloud playback remains off.
  Reconciliation still needs reliable provider evidence. Measure end-to-end latency separately on TV.
- **R2** — [List recovery](../tests/test_list_recovery.py) covers explicit
  movie and show changes. The [destination picker](../tests/test_list_prompt.py)
  excludes followed lists and shows owned IDs to distinguish duplicate names.
  Fresh membership must match both the media
  type and Trakt ID before manual retry. The
  [restart rehearsal](../tests/test_list_restart.py) checks pending changes
  in a private fixture without resending them. Verify durable storage and
  account isolation on the device before enabling writes.
- **R1 and R3** — [Reporting](../tests/test_session_reporting.py) guards
  file identity and [corrections](../tests/test_history_correction.py)
  preserve earlier plays. [History recovery](../tests/test_history_restart.py)
  checks a private checkpoint against fresh history after restart. Never
  replay an uncertain mark. The optional [reporting checkpoint](../tools/reporting_restart.py)
  blocks further reports across a restart after an uncertain acknowledgement.
  It keeps no media details. [Conflicting changes](../tests/test_completion_restart.py)
  stay blocked across restarts. Manual review remains necessary.
- **R8B and R9C** — [Recorded stops](../tests/test_completion_review.py) at
  identical progress follow the simulated Trakt reply. [Resume choices](../tests/test_resume_choice.py)
  cover rewinds, clock conflicts and later completion. The [prompt](../tests/test_resume_prompt.py)
  discards changed positions. [Restart checks](../tests/test_completion_restart.py)
  keep an uncertain completion from starting the next episode. [Played time](../tests/test_viewing_evidence.py)
  excludes tagged seek gaps and pauses. Verify Trakt’s exact
  boundary and the cross-device prompt before live use.
- **R7** — All 111 published packages use MIT. The [source comparison](licence-review.md#retained-source-comparison)
  matched 4,454 members and identifies the earlier source for Preview 0.8.0. The [Kodi branding review](licence-review.md#kodi-branding-and-distribution)
  covers add-on names and publisher identification. HomeFX rights remain open. [Tool notice sampling](licence-review.md#remaining-release-file-notices)
  covers all 32 locked names, including separate terms for bundled data. Verify historical notices
  independently of future licence text before considering relicensing.
  The [distribution review](licence-review.md#future-release-notices-and-source-access)
  found project-level links. Check exact release source access and mark
  permissions before any transition.

## Source checkpoint after PR #234

[PR #234](https://github.com/susanto-dev/homefx/pull/234) merged on
28 December 2026 UTC at [`9e13a7b`](https://github.com/susanto-dev/homefx/commit/9e13a7bd55a9bf12c9bca1d78501ea8ff4a32f27).
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/52412464645)
matched all **426 public files** (56,720,707 bytes).
The [inventory at that commit](https://github.com/susanto-dev/homefx/blob/9e13a7bd55a9bf12c9bca1d78501ea8ff4a32f27/releases/inventory.json)
contains synthetic Preview **0.17.88** and repository **0.2.0**.
It uses **102 of 128** package records, leaving **26** for releases and rollbacks.
Development Video remains a separate, read-only Trakt build.

Jump to the [next TV checks](#next-checks-in-order),
[changes since PR #223](#changes-since-pr-223), [detailed backlog](#how-to-read-the-backlog),
[recent Development Video changes](#recent-development-video-changes)
or [milestone archive](milestone-archive.md).

## Readiness after PR #234

**TV checks are deferred.** The owner saved a real list and browsed more than
100 movies in Development Video. The next device milestone is restoring one
[saved row](testing-on-tv.md#what-the-offline-restart-tests-cover) and its focus
after a full Kodi restart. Preserve the working login, list selections and
current home layout. The separate Development program passed
its own account lifecycle.

### What remains across the 41 active items

Each item appears once below under its main remaining check or decision.
The item counts include ongoing safeguards and do not measure completion.

| Next step | Items | Evidence or decision needed |
|---|---|---|
| Restore one row on TV | B02, B10, T01, T03, R01, Q04 | Confirm the installed build, restart without setup and record focus, Back and both load times. |
| Check browsing and performance | B03, B04, B07, B08, B09, B11, T02, T04, T05, T07 | Compare two lists and [filtered search](../tests/test_catalogue_search_journey.py). Check [movie filters](progress-workloads.md#combined-movie-filters) and [episode rows](progress-workloads.md#saved-episode-rows-across-midnight) against known history. Test account switching separately with consent. |
| Verify Preview upgrades | B01, R03 | Preview 0.17.4 passed private storage on TV. [Old demo URLs reopen offline](../tests/test_preview_restart.py). [Check origin and updates](testing-on-tv.md#repository-update-checkpoint) on a disposable profile. |
| Verify native playback | P01, P03, P04, P06 | Review a gated Kodi adapter before any device trial. The [recording player](playback-plan.md#offline-local-playback) cannot establish actual callback identity, subtitle visibility or return focus. |
| Prepare a Real-Debrid trial | D01–D06 | Confirm registration, entitlement, storage, quota and recovery before approval. [Simulated direct links](playback-plan.md#offline-evidence-for-the-direct-path) do not establish live access. |
| Verify list and history changes | B05, B06, T06, P05 | Verify explicit consent, single-play correction, readback after lost responses and HomeFX-only reporting for its sessions. Remote writes stay disabled. |
| Review public access and third-party use | T08, P02, G01, G02 | Confirm licensing and service terms before widening access. Umbrella remains optional. |
| Maintain releases and security | R02, Q01, Q02, Q03, G03 | Preserve rollback capacity, compare dependency inventories, investigate advisories and complete the Kodi checker review. Private alert counts remain unverified. |

### Next checks in order

1. Follow the [short TV check](testing-on-tv.md) on Kodi 21.2. Open one tile,
   go Back, quit Kodi fully and time the row on restart and immediate reopen.
   If it disappears or asks for setup, stop before reconnecting. Keep only
   build identifiers, fixed result categories, focus behavior and timings.
2. If the row is slow or missing, [check the local connection and wait](widgets.md#check-the-local-connection)
   first. After any wait, [check the saved positions](widgets.md#check-which-lists-the-row-uses)
   before changing choices. For a slow row, [time one list](catalogue-workloads.md#one-selected-list)
   and record lookup and content times separately from skin rendering.
3. Once the row works, add a second row. Compare **Shared** with **Only in
   one list**. Try [one-list and combined search](selected-catalogue.md#search-with-the-keyboard)
   and check focus after opening details and going Back.
4. Only with the account holder's permission, compare one known movie or
   show with its progress group. Check whether **Next** and **Continue**
   identify the expected episodes. Stop on a failed history read. Keep
   unknown status separate from confirmed unwatched episodes.

**Decisions before activation.** [Native Kodi playback](playback-plan.md#implementation-batches)
is the primary path. [Umbrella](umbrella-feasibility.md) is optional and
[CocoScrapers](source-feasibility.md) remains deferred. Verify HomeFX owns resume
and reporting only for its own playback before enabling writes. Public Trakt access
and a [Real-Debrid device trial](playback-plan.md#next-bounded-real-debrid-milestone)
each need separate approval. [TMDB artwork](tmdb-artwork.md) remains deferred.

### Changes since PR #223

- **Large lists.** Development uses less memory to [find a title’s lists](catalogue-workloads.md#finding-the-lists-that-contain-a-title)
  and open filtered pages. In separate offline samples, peak Python allocations
  for page one fell from 7.24 to 3.70 MB across [10,000 movies](progress-workloads.md#memory-for-large-combined-movie-lists)
  and from 4.61 to 1.24 MB across [5,000 episodes](progress-workloads.md#memory-for-selected-episode-pages).
  Both views still check all titles. TV load times remain unverified.
- **Saved widgets.** [Calendar and Continue watching](../tests/test_feed_series.py)
  check episode numbers against the source feed and use one time for the
  entire folder, even across midnight. Switching accounts during a read
  stops old [list choices](../tests/test_trakt_list_journey.py) from replacing
  the new account’s selections or mixing watch history.
- **Sign-in and playback.** Trakt and the offline Real-Debrid flow discard
  device codes that arrive expired. The recording player rejects [resume
  positions from another session](../tests/test_native_resume_lineage.py)
  and [late Next prompts](../tests/test_native_series_journey.py). These tests
  do not establish live provider access or Kodi playback.

### Build and publication evidence

#### Source checkpoint after PR #223

[PR #223](https://github.com/susanto-dev/homefx/pull/223) merged at
[`cd1822e`](https://github.com/susanto-dev/homefx/commit/cd1822eb50b9b33ff51de39b11aace38cfbeca96).
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/52379290102)
matched 382 public files (49,415,281 bytes). The [inventory](https://github.com/susanto-dev/homefx/blob/cd1822eb50b9b33ff51de39b11aace38cfbeca96/releases/inventory.json)
used 91 records for Preview 0.17.77 and repository 0.2.0.

#### Readiness after PR #223

The first TV check still required a full Kodi restart with one saved row.
Account switching and playback recovery had only been exercised offline.

#### Changes since PR #202

- **Continue watching and episode history.** [Opening a paused title](continue-widget.md)
  now loads metadata only for that title. With 50 synthetic pauses, a detail
  took four logical reads and the full folder took 54. Series names and
  episode numbers distinguish similar titles. [Progress views](show-progress.md)
  reject conflicting episode identities and clear older pauses after a reset
  or completion. Watch history still determines watched status.
- **Browsing large lists.** Movie comparisons sort once across filters.
  [Paged search](paged-browsing.md#offline-page-workload) still validates the
  complete response. With 2,000 synthetic search results, peak Python
  allocations fell from 3.32 MB to 2.33 MB at the same 20 simulated GETs.
  TV startup and navigation times remain unmeasured.
- **Account recovery.** [Saved list choices](../tests/test_development_video_selection.py)
  and [Next aired folders](../tests/test_feed_series.py) check the account
  again before showing results. [Provider checks](playback-plan.md#offline-evidence-for-the-direct-path)
  distinguish a local wait that preserves a grant from a failed refresh that
  requires signing in again. D05 checks for a new pending resolution
  during the final view check before a Cloud read.
- **Offline playback.** The recording player rechecks the account and file
  before subtitle changes or a resume seek. P04 also checks for a terminal
  callback between the final validation and recording a track choice.
  [Next episode offers](playback-plan.md#resume-and-next-episode-offers)
  reject files offered for the previous episode. A lost startup acknowledgement
  leaves the outcome uncertain. No live playback or automatic retry is enabled.

#### Changes since PR #191

- **Trakt sign-in and navigation** ([#192](https://github.com/susanto-dev/homefx/pull/192),
  [#195](https://github.com/susanto-dev/homefx/pull/195),
  [#196](https://github.com/susanto-dev/homefx/pull/196)). Duplicate sign-in
  polls and late saves after cancellation are blocked. Search uses less
  memory and the Development menu stops on shutdown without closing a
  directory twice.
- **Lists, episodes and Continue** ([#198](https://github.com/susanto-dev/homefx/pull/198),
  [#199](https://github.com/susanto-dev/homefx/pull/199),
  [#202](https://github.com/susanto-dev/homefx/pull/202)). Reads recheck
  the opening account and selection. Incomplete progress or contradictory
  pause pages stop the view. [Reopening after an interruption](../tests/test_trakt_show_progress.py)
  reads fresh history instead of showing an empty result.
- **Offline playback and provider recovery** ([#193](https://github.com/susanto-dev/homefx/pull/193),
  [#194](https://github.com/susanto-dev/homefx/pull/194),
  [#197](https://github.com/susanto-dev/homefx/pull/197),
  [#200](https://github.com/susanto-dev/homefx/pull/200),
  [#201](https://github.com/susanto-dev/homefx/pull/201)). Recording tests
  check callback ownership, subtitle changes, resume targets and startup
  deadlines. Device-code expiry blocks late authorization. An unusable
  success response after link submission leaves the outcome uncertain
  and never triggers an automatic retry.

#### Source checkpoint after PR #202

[PR #202](https://github.com/susanto-dev/homefx/pull/202) merged on
28 December 2026 at [`eedde68`](https://github.com/susanto-dev/homefx/commit/eedde68774aef1c7cd47a273badda4a74e44f5c5).
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/52312552281)
matched all **314 public files** (38,254,087 bytes).
The [inventory at that commit](https://github.com/susanto-dev/homefx/blob/eedde68774aef1c7cd47a273badda4a74e44f5c5/releases/inventory.json)
contains synthetic Preview **0.17.60** and repository **0.2.0**.
It uses **74 of 128** package records, leaving **54** for releases and rollbacks.

#### Readiness after PR #202

The owner had browsed more than 100 movies in Development Video. A saved
row and its focus after a full Kodi restart still needed device testing.

#### Source checkpoint after PR #191

[PR #191](https://github.com/susanto-dev/homefx/pull/191) merged at
[`69d0454`](https://github.com/susanto-dev/homefx/commit/69d045427f282bc9002765b992be421b3fc5978a).
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/52280807005)
matched 286 public files (33,699,982 bytes). The [inventory](https://github.com/susanto-dev/homefx/blob/69d045427f282bc9002765b992be421b3fc5978a/releases/inventory.json)
used 67 records for Preview 0.17.53 and repository 0.2.0.

#### Source checkpoint after PR #141

[PR #141](https://github.com/susanto-dev/homefx/pull/141) merged at `254b5dc`.
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/51456108635)
matched all 238 public files (25,966,990 bytes) for Preview 0.17.41 and
repository 0.2.0.

#### Source checkpoint after PR #137

[PR #137](https://github.com/susanto-dev/homefx/pull/137) merged at `01b673d`.
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/51414833332)
matched all 238 public files (25,961,982 bytes).

#### Source checkpoint after PR #125

[PR #125](https://github.com/susanto-dev/homefx/pull/125) merged at `5be6a97`.
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/51340217804)
matched 238 public files (25,937,632 bytes).

#### Readiness after PR #125

List selection and browsing had passed on TV. Restoring a saved skin row
and its focus after restart remained unverified.

#### Earlier publications

[PR #115](https://github.com/susanto-dev/homefx/pull/115) merged at `8792a32`.
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/51274435161)
matched all 238 public files (25,922,284 bytes) for synthetic Preview 0.17.41
and repository 0.2.0. The inventory used **55 of 56** package records.

[PR #83 merged](https://github.com/susanto-dev/homefx/pull/83) at
`6008df3` with synthetic Preview 0.17.32 and repository 0.2.0. [Publication](https://github.com/susanto-dev/homefx/actions/runs/51111911974)
verified 202 public files (20,171,387 bytes). Validation, CodeQL, security
and configuration checks also passed. The #81 deployment was superseded
and the #82 Pages run was cancelled.

[Development Video](development-video.md) uses a separate profile, manual ZIP
updates and read-only Trakt browsing. Its displayed version stays at 0.1.0.
Match the complete filename and SHA-256, then
[compare the runtime fingerprint on TV](install.md#check-the-installed-video-build).
The diagnostic program has a third profile. Its login and restart results apply
only to that program.

[PR #80 publication](https://github.com/susanto-dev/homefx/actions/runs/51101399060)
verified 198 public files for 0.17.31. Earlier verified checkpoints include
[#71](https://github.com/susanto-dev/homefx/actions/runs/50964634442)
with 190 public files for 0.17.29 and
[#74](https://github.com/susanto-dev/homefx/actions/runs/51079266185)
at `88b75a5` with 194 files for 0.17.30.
The [release record](releases.md) retains the earlier 0.17.24 verifier failure
and subsequent scoped checks. See also [tooling maintenance](security.md#december-2026-tooling-maintenance).

**Historical capacity check.** The 0.17.41 inventory used 55 of
[128 package records](release-preparation.md#package-limit-and-rollback).
The [full rehearsal](release-preparation.md#rehearse-a-full-preview-offline)
added 73 synthetic packages, rejected record 129 and verified the local
artifact. Reserve rollback capacity and check the [staged proposal](release-preparation.md#rehearse-the-staged-proposal)
against both record and byte limits before release.

## How to read the backlog

Find the acceptance criteria by area in [Browsing](#browsing-and-personal-library),
[Trakt](#trakt-and-account-data), [Real-Debrid](#real-debrid),
[Sources and playback](#sources-and-playback) and
[Distribution, quality and governance](#distribution-quality-and-governance).

Implemented means code exists. Published means release bytes are hosted.
TV results apply only to the reported journey. Mocked or inactive integrations
cannot be used in Kodi. Public Preview remains synthetic. Development Video
supports read-only Trakt journeys. Public live access, remote writes, direct
TMDB, provider adoption and live playback activation remain separate decisions.

## Recent Development Video changes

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

### Filtered local search and saved widgets (0.17.32)

[B07 local search](selected-catalogue.md) now filters the loaded matches by
kind or list count. The query stays on the device while list contents come
from Trakt. Details return to the result. Opening a folder ends the search
and rechecks the list references. Browsing a show's seasons can read history.

[PR #82](https://github.com/susanto-dev/homefx/pull/82) reopens a saved URL
in fresh processes using the built Development Video ZIP, a retained test
profile and simulated Kodi and Trakt responses. The [restart tests](testing-on-tv.md#what-the-offline-restart-tests-cover)
cover a three-page, 237-movie fixture, refresh, incomplete reads, recovery and
stale links after account replacement. The tests supply the URL themselves.
The skin still needs to save and restore it on TV.

### Selected title membership (0.17.31)

[PR #80](https://github.com/susanto-dev/homefx/pull/80) adds **Only in one
list** and **Show containing lists**. Membership is scoped to the selected
lists. A title can leave Shared and still appear in All. The [catalogue
guide](selected-catalogue.md) covers paging, revalidation and return paths.
[PR #75](https://github.com/susanto-dev/homefx/pull/75) added the optional
catalogue timer. Neither feature requires a history read.

### Selected title dates (0.17.30)

B02, B05 and B09 add [four date folders](selected-catalogue.md) for existing
selected titles in Development Video. Validate release and premiere metadata,
ordering, saved rows and refresh behavior on TV. Regional rules, list writes
and playback remain outside this read-only release.

### Selected title catalogue (0.17.29)

B02 and B07 add [selected title widgets and local matching](selected-catalogue.md).
The four views and typed search fetch list metadata without watch history.
Live list coverage, navigation and device timing remain pending.

### Merged show progress (0.17.28)

B02, B03, B04 and T05 add [one progress tile per selected show](show-dashboard.md),
with aired counts, next episode, filtered widgets and season browsing.
[PR #69](https://github.com/susanto-dev/homefx/pull/69) merged after
[package comparison tooling #68](https://github.com/susanto-dev/homefx/pull/68).
Live progress coverage, navigation and timing checks
remain pending.

### Merged selected episode views (0.17.27)

B02, B03, B04 and T05 add [four episode views across selected lists](selected-series.md)
with paging and season browsing. The existing Next aired row, account-wide
Continue and personal calendar remain available. [PR #67](https://github.com/susanto-dev/homefx/pull/67)
merged after [release capacity tooling #66](https://github.com/susanto-dev/homefx/pull/66).
Live coverage, navigation, restart and timing checks remain pending.

### Merged combined movie progress (0.17.26)

B02, B04 and T04 add [one movie widget across selected lists](combined-movies.md).
The five movie filters share existing progress rules. Combined views deduplicate
overlapping movies and recheck membership on each open.
[PR #64](https://github.com/susanto-dev/homefx/pull/64) merged, followed by
[installation guidance #65](https://github.com/susanto-dev/homefx/pull/65).
Live entitlement, skin navigation, restart and timing checks remain pending.

### Merged 0.17.25 navigation changes

B02 and B07 add [long-list shortcuts](paged-browsing.md) and a
[typed-search page picker](title-search.md) in Development Video. Complete
provider reads still precede display paging. Existing widget paths stay valid.
[PR #61](https://github.com/susanto-dev/homefx/pull/61) merged. TV checks
remain pending. See the [release record](releases.md).

## Browsing and personal library

| ID | Item | Status | Remaining work / acceptance |
|---|---|---|---|
| B01 | Single repository, video add-on, Kodi 21 Python manifest | Kodi 21 manifests and packages build offline. TV reported Kodi 21.2 and Python 3.11.7 | Check Preview installation through repository 0.2.0 on a clean profile. Keep the Development Video profile separate |
| B02 | List widgets and folder browsing | Real selection, save and 100+ movies passed. The [name finder](widgets.md#find-a-saved-list-by-name) reached the last of [100 saved lists](catalogue-workloads.md#find-a-saved-list-by-name) offline with three GETs. [Catalogue](selected-catalogue.md) adds Shared, Only in one list and containing lists | Verify one skin row after restart. Check finder focus and folder handoff, then overlap and full-list return paths with two rows |
| B03 | Shows, seasons and episodes | Development Video offers seasons, cross-season filters and a [show dashboard](show-dashboard.md). The [interactive comparison](show-dashboard.md#offline-comparison) matched all eight rows with 36 simulated GETs versus 288 for separate opens | Compare live counts, unknown states and next episode. Check season navigation and refresh |
| B04 | Continue, unfinished and next aired | [Combined movies](combined-movies.md), [selected episodes](selected-series.md), [paused title search](continue-widget.md#find-a-paused-title), per-show and account-wide feeds use read-only progress. The [show browser](selected-series.md#offline-comparison) matched three widget views offline with 46 GETs versus 138 for separate opens. Season jumps and title searches reused the same snapshot | Verify season and search focus on TV, ordering and partial progress separately from Next. R9C · Check the latest verified resume suggestion without automatic seeking |
| B05 | Save movies and browse upcoming titles | Preview saves demo movies locally. Development date views read existing lists. Trakt list adds have offline tests only | R2 · Test explicit Watchlist and owned-list changes, removal confirmation and uncertain outcomes. Check upcoming titles |
| B06 | Manual mark watched | Local demo overrides work. Remote history addition is inactive | R3 · Verify undo latest and remove selected viewing preserve earlier plays. Keep bulk deletion disabled |
| B07 | Title search | [Local matching](selected-catalogue.md) keeps the query on device. Offline, [one saved list](catalogue-workloads.md#search-one-saved-list) took 23 GETs for 2,000 matches versus 103 for 10,000 across five lists. [Trakt metadata searches](title-search.md#offline-workload) send the query to Trakt and took 21 GETs for 2,000 titles offline. Paging added none | Check keyboard and list picker cancellation, result focus and paging on TV. Verify folder actions recheck references and end local search |
| B08 | Similar movies | [Related movie lookup](title-discovery.md) shipped in 0.17.19. Results are metadata only | Check relevance, entitlement and return navigation on TV |
| B09 | Release dates and sorting | [UTC date views](selected-catalogue.md) include separate movie and show rows. Both local searches can split mixed upcoming and released matches by kind without another read | Check filter focus, missing dates and the inclusive 30-day boundary. Decide regional release rules separately from source availability |
| B10 | Skin and home layout | [Four-tab prototype and playlist batches](skin-plan.md) alongside [existing widgets](widgets.md) | Connect public and private rows, check focus and account isolation. Keep existing skin support and verify chooser labels on TV |
| B11 | Upcoming personal episode calendar | The [personal calendar](calendar-widget.md) supports the whole account or selected shows only. The [day picker](calendar-widget.md#browse-by-utc-date) supports local week search and page jumps. Offline checks covered 1,000 episodes and 112 matches without another request | Check date and episode focus on TV, entitlement and coverage. A selected-show intersection cannot establish a complete schedule |

### Concurrent local demo edits (published in 0.17.2)

The reproduced stale-dialog lost-update bug is repaired with serialized, field-scoped
mutations. A selection save retains unrelated watched and movie-list changes made
while its dialog was open. Cancellation performs no edit, and reset deliberately
clears all demo fields. Backend contention and unsafe-path checks plus adapter
interleaving tests cover fabricated data. Actual TV behavior remains pending.
The JSON format is unchanged; all writing invocations must use the updated runtime.
This repair does not alter private account stores or enable live services.

## Trakt and account data

| ID | Item | Status | Remaining work / acceptance |
|---|---|---|---|
| T01 | Device login, refresh, protected token store, HTTPS/session guards | Program authorization, rotation and restart passed on TV. Offline tests cover [interrupted Video refresh](testing-on-tv.md#what-the-offline-restart-tests-cover) and [Trakt TLS verification](../tests/test_transport_tls.py) | Verify Video persistence without a new login. Live denial, expiry and interrupted refresh remain unverified |
| T02 | Account connect/cancel/switch/disconnect UI | Program cancellation and disconnect passed. Development Video has independent account controls | Check Video switching and revocation separately under consent. Preserve the working account for widget checks |
| T03 | Personal/liked lists and saved account-bound selections | Owner saved a real list. The [saved list check](widgets.md#check-which-lists-the-row-uses) flagged positions 1 and 100 offline and preserved all 100 links. [Save confirmations](development-video.md#protect-existing-list-choices) protect missing choices and warn before clearing all. [Fresh-process tests](testing-on-tv.md#what-the-offline-restart-tests-cover) reject stale links after account replacement | Check saved selection and row restoration in the actual skin |
| T04 | Movie watched and paused reads | A [missing pause page](progress-workloads.md#combined-movie-filters) suppressed all tiles offline. Reopening after recovery restored 40 qualifying movies. The [movie comparison](combined-movies.md#offline-comparison) covered 9,000 distinct movies and 180 local matches in one group with no extra requests for search, paging or details | Check entitlement and filter accuracy. Distinguish a failed read from an unwatched title |
| T05 | Read-only Trakt views | Development Video offers per-show, combined and account-wide feeds | Check calendar coverage and watched progress independently of successful list browsing |
| T06 | Live history/list actions | Single-item list and history requests tested offline. No live action UI | R2–R3 · Verify account and consent, reconcile lost responses before manual retry and keep live writes gated |
| T07 | Persistent metadata cache, shared rate limiting and performance | [Five 2,000-entry lists](catalogue-workloads.md#five-large-lists-and-a-shared-cooldown) took 103 simulated GETs together and 23 for one list. [Recovery](catalogue-workloads.md#recover-a-saved-folder) restores 101 titles. [Local status](widgets.md#check-the-local-connection) shows the shared Trakt wait without another request | Verify recovery on TV. Compare [both timing stages](catalogue-workloads.md#optional-timing-check-on-the-tv) with one-row and two-row display times before choosing a persistent cache policy |
| T08 | Wider public Trakt application access | Development access for the owner and invited users only | R6 · [Remain private](activation-checklist.md) pending TV, privacy, terms, production approval and owner clearance |

## Real-Debrid

[PR #79](https://github.com/susanto-dev/homefx/pull/79) joined the fabricated
provider and playback tests. At `842a65d` a switch before resolution could
send the link under the replacement account. #80 binds resolution to the
confirmed credential generation. All six items below remain offline.


| ID | Item | Status | Remaining work / acceptance |
|---|---|---|---|
| D01 | Open-source device authorization and refresh contracts | Fabricated grant, polling and refresh tested | Register the application and verify pending and denial responses before live use. Keep user credentials private |
| D02 | Account/download/link-resolution contracts | Offline [download checks](provider-account-flow.md#reading-download-records-offline) cover 2,000 records in 20 pages and reject partial results. Pagination cannot guarantee a stable snapshot | Confirm entitlement and support for an explicitly authorized link. Downloads do not establish title identity |
| D03 | Separate private credential store and durable refresh claims | [Offline process tests](../tests/test_debrid_process_recovery.py) cover interrupted refresh, replacement and disconnect | Verify Android permissions, storage recovery and account isolation |
| D04 | Fixed-host bounded HTTPS/form transport | [Local TLS tests](../tests/test_transport_tls.py) reject untrusted certificates and hostname mismatches before sending HTTP headers. Fixtures cover forms and interrupted reads | Verify TLS, DNS, redirects and cancellation on a device |
| D05 | Session/login/refresh/read/resolve coordination | [Account changes](../tests/test_debrid_download_switch.py) stop paged reads. Cancellation preserves cooldowns and disconnects. [Direct recording](playback-plan.md#offline-evidence-for-the-direct-path) checks refresh at consent and disconnects through dispatch and subtitles. [Recovery checks](../tests/test_direct_recovery.py) distinguish resolution and player uncertainty | Verify atomic binding at dispatch. Reconfirm after account change |
| D06 | Real account UI and activation | Account flow and dialog adapter remain disconnected from live menus | R4 · Complete D01–D05, quota and revocation checks before a separately approved session trial, then one authorized link |

## Sources and playback

Follow the [seven native playback batches](playback-plan.md#implementation-batches).
The first source review deferred discovery. Continue native playback and
Real-Debrid recovery offline. TV testing remains deferred.

| ID | Item | Status | Remaining work / acceptance |
|---|---|---|---|
| P01 | Authorized source input/discovery | [CocoScrapers 1.0.45 deferred](source-feasibility.md) after review. [Synthetic picker](playback-plan.md#offline-local-playback) requires explicit selection | R5 · Verify personal matches skip external queries. Test enabled discovery on confirmed absence or manual request. Require rights and cancellation checks |
| P02 | Optional Umbrella handoff experiment | [Pinned route and licence inspection](umbrella-feasibility.md) complete. No adapter enabled | Verify installed provenance and supported interface before any handoff. Test a movie, episode and cancellation |
| P03 | Native playback coordination | [Local rehearsal](playback-plan.md#offline-local-playback) checks single dispatch, lost acknowledgement, account changes, stale events and the selected file. [Continue return](playback-plan.md#return-to-continue) finds a moved row offline | Verify the Kodi adapter can match real callbacks to the correct selection and account, including cancellation |
| P04 | Playback, subtitles, seek/resume, cancellation/errors | [Offline subtitle controls](subtitle-feasibility.md#offline-manual-controls) cover manual selection, search cancellation and pending stop, end or error during track choice | Check picture, sound, track identity and visibility, manual search, delay, seek, stop, errors and return navigation on TV |
| P05 | Resume and Trakt scrobbling ownership | [Offline resume prompt](playback-plan.md#resume-and-next-episode-offers) requires a measured stop from the preceding session dispatch with matching title, file and account | R1, R8B and R9C · Verify sole reporting, Trakt completion semantics, manual corrections and account-bound resume conflicts |
| P06 | Next aired episode / offer next aired unwatched | [Offline next offer](playback-plan.md#resume-and-next-episode-offers) requires a tagged end, a reconciled episode pair and a separate source choice. Recheck watched state after approval and source selection. [Widget Next](../tests/test_widget_next_choice.py) rejects a changed series, profile or play method without undoing completion | R8B · Reconcile completion before offering an aired successor. Check cancellation, failure and seek-only stops on TV |

## Distribution, quality and governance

[PR #76](https://github.com/susanto-dev/homefx/pull/76) added the rehearsal,
[#78](https://github.com/susanto-dev/homefx/pull/78) expanded the count limit
and [#81](https://github.com/susanto-dev/homefx/pull/81) added the offline
upgrade audit. Older tooling rejects inventories after record 48.


| ID | Item | Status | Remaining work / acceptance |
|---|---|---|---|
| R01 | Reproducible manual ZIP and public Pages preview | [Identify Preview and repository ZIPs](release-preparation.md#identify-downloaded-zips-offline) by digest. [Compare Development Video ZIPs](release-preparation.md#check-a-development-video-update-offline) for archive, runtime and Trakt app changes | [Check the installed files and build record](install.md#check-the-installed-video-build) on TV before recording widget evidence |
| R02 | Index, packages and checksums | [Staged rehearsal](release-preparation.md#rehearse-the-staged-proposal) checks the proposed packages, site and artifact together | Recheck count, byte and artifact limits for each proposal. Preserve all published package paths and hashes |
| R03 | Hosting, upgrades and rollback | [Upgrade audit](release-preparation.md#audit-an-upgrade-or-rollback-path-offline) reviews manifests and widget declarations across retained versions | Keep compatible rollback tooling. Test Preview origin, automatic updates and saved URLs on a disposable TV profile |
| Q01 | Python 3.11/3.12, manifests and packaging | Automated checks include [catalogue](catalogue-workloads.md) and [progress](progress-workloads.md) workloads, real package fixtures and restart tests | Keep both Python suites and repeatability checks. Measure device latency separately |
| Q02 | Weekly security/dependency/Action update checks and SHA pins | [Weekly graph comparison](security.md#compare-the-github-dependency-graph-with-main) checks Python and Action pins. [PR #186](https://github.com/susanto-dev/homefx/pull/186) updated checkout to v7.0.1 | Triage advisories, scan failures and graph warnings. Reconcile the older filelock entry against the lock. Alert counts remain unknown without authorized access |
| Q03 | Full Kodi add-on checker, pinned linter, package hash lock | Ruff, dependency hash locks and manifest checks in place. Full official checker pending | Review secure offline inputs and repository schema compatibility before claiming a full checker pass |
| Q04 | Device readiness and private reporting | Preview 0.17.4 storage, program lifecycle and real Video list browsing passed separately. The [phone checklist](widgets.md#check-a-saved-row-after-restart) separates skin timing from catalogue reads | Verify restart, Back and focus on TV. Share only [sanitized results](testing-on-tv.md#one-row-result-to-share) |
| G01 | Original-code licence | MIT notice retained for original code | R7 · GPL-3.0-only is conditional. Complete the [compatibility review](playback-plan.md#licence-compatibility-review) before changing MIT |
| G02 | Third-party source/assets and service compliance | [Tool provenance](tooling-licenses.md) documented. TMDB and third-party playback integration deferred | R7 · Document rights, obligations, attribution, brand policy and official release verification. Block unresolved conflicts |
| G03 | Public repository neutrality and secret hygiene | Public evidence excludes credentials and private watch data | Keep logs, screenshots, tokens and profiles out of issues, source and artifacts. Report fixed outcomes only |

## Historical milestone records

The original headings below link to each record in the [milestone archive](milestone-archive.md).
Use the [current backlog tables](#how-to-read-the-backlog) for open decisions and
the [short TV check](testing-on-tv.md) for the next device test.

### [Completed: Python target and installation guide]

### [Historical milestone: configuration preflight and local-edit repair]

### [Published diagnostic checkpoint: 0.17.3]

### [Next checkpoint: one real list in Development Video]

### [External inputs and decisions]

### [Published 0.17.4: directory setup and update recovery]

### [Published: isolated Development device-test artifact]

### [Verified delivery: install the Development test from HomeFX]

### [Published 0.17.5: activation-address compatibility and safe diagnostics]

### [Published 0.17.6: required Trakt request headers (historical repair)]

### [Current checkpoint: Development authorization and refresh passed]

### [Completed in PR #36: joined video entry]

### [Published candidate: one real list in Development Video]

### [Publication diagnostics follow-up]

### [Development delivery cleanup]

### [Current batch and next implementation boundary]

### [Change-aware CI batch]

### [Source clarity and HomeFX icon candidate]

### [Verified PR #42 and next metadata batch]

### [TMDB artwork preparation]

### [Current direction: Trakt movie progress, no TMDB wait]

### [Native Kodi identity candidate]

### [Selected-show cross-season unwatched candidate]

### [Development package cleanup]

### [Current MVP batch: widget picker, local build information and skin guide]

### [Test maintenance batch]

### [Selected-show progress batch and completion milestones]

### [Account-wide Continue Watching candidate]

### [Personal Upcoming calendar candidate]

### [Selected-title discovery candidate]

### [Combined selected-list Next aired candidate]

### [Paged title-browsing candidate]

### [Discovery-result season browsing candidate]

### [Episode-feed season browsing candidate]

### [Explicit title search in Development Video alongside Preview 0.17.24]

[Completed: Python target and installation guide]: milestone-archive.md#completed-python-target-and-installation-guide
[Historical milestone: configuration preflight and local-edit repair]: milestone-archive.md#historical-milestone-configuration-preflight-and-local-edit-repair
[Published diagnostic checkpoint: 0.17.3]: milestone-archive.md#published-diagnostic-checkpoint-0173
[Next checkpoint: one real list in Development Video]: milestone-archive.md#next-checkpoint-one-real-list-in-development-video
[External inputs and decisions]: milestone-archive.md#external-inputs-and-decisions
[Published 0.17.4: directory setup and update recovery]: milestone-archive.md#published-0174-directory-setup-and-update-recovery
[Published: isolated Development device-test artifact]: milestone-archive.md#published-isolated-development-device-test-artifact
[Verified delivery: install the Development test from HomeFX]: milestone-archive.md#verified-delivery-install-the-development-test-from-homefx
[Published 0.17.5: activation-address compatibility and safe diagnostics]: milestone-archive.md#published-0175-activation-address-compatibility-and-safe-diagnostics
[Published 0.17.6: required Trakt request headers (historical repair)]: milestone-archive.md#published-0176-required-trakt-request-headers-historical-repair
[Current checkpoint: Development authorization and refresh passed]: milestone-archive.md#current-checkpoint-development-authorization-and-refresh-passed
[Completed in PR #36: joined video entry]: milestone-archive.md#completed-in-pr-36-joined-video-entry
[Published candidate: one real list in Development Video]: milestone-archive.md#published-candidate-one-real-list-in-development-video
[Publication diagnostics follow-up]: milestone-archive.md#publication-diagnostics-follow-up
[Development delivery cleanup]: milestone-archive.md#development-delivery-cleanup
[Current batch and next implementation boundary]: milestone-archive.md#current-batch-and-next-implementation-boundary
[Change-aware CI batch]: milestone-archive.md#change-aware-ci-batch
[Source clarity and HomeFX icon candidate]: milestone-archive.md#source-clarity-and-homefx-icon-candidate
[Verified PR #42 and next metadata batch]: milestone-archive.md#verified-pr-42-and-next-metadata-batch
[TMDB artwork preparation]: milestone-archive.md#tmdb-artwork-preparation
[Current direction: Trakt movie progress, no TMDB wait]: milestone-archive.md#current-direction-trakt-movie-progress-no-tmdb-wait
[Native Kodi identity candidate]: milestone-archive.md#native-kodi-identity-candidate
[Selected-show cross-season unwatched candidate]: milestone-archive.md#selected-show-cross-season-unwatched-candidate
[Development package cleanup]: milestone-archive.md#development-package-cleanup
[Current MVP batch: widget picker, local build information and skin guide]: milestone-archive.md#current-mvp-batch-widget-picker-local-build-information-and-skin-guide
[Test maintenance batch]: milestone-archive.md#test-maintenance-batch
[Selected-show progress batch and completion milestones]: milestone-archive.md#selected-show-progress-batch-and-completion-milestones
[Account-wide Continue Watching candidate]: milestone-archive.md#account-wide-continue-watching-candidate
[Personal Upcoming calendar candidate]: milestone-archive.md#personal-upcoming-calendar-candidate
[Selected-title discovery candidate]: milestone-archive.md#selected-title-discovery-candidate
[Combined selected-list Next aired candidate]: milestone-archive.md#combined-selected-list-next-aired-candidate
[Paged title-browsing candidate]: milestone-archive.md#paged-title-browsing-candidate
[Discovery-result season browsing candidate]: milestone-archive.md#discovery-result-season-browsing-candidate
[Episode-feed season browsing candidate]: milestone-archive.md#episode-feed-season-browsing-candidate
[Explicit title search in Development Video alongside Preview 0.17.24]: milestone-archive.md#explicit-title-search-in-development-video-alongside-preview-01724
