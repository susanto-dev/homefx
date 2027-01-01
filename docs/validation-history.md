# HomeFX validation history

Use the [roadmap](progress.md) for current estimates and the
[backlog](backlog.md#how-to-read-the-backlog) for acceptance criteria.
The measurements, package counts and plans below describe earlier builds.
The [workload guide](progress-workloads.md) explains how to reproduce
the offline performance checks.

- [Release checkpoints](#build-and-publication-evidence)
- [Skin and Search estimates](#skin-and-search-estimates)
- [Saved list and history recovery](#saved-list-and-history-recovery)
- [Playback and rights evidence](#visible-cards-and-saved-next)

## Build and publication evidence

### Source checkpoint after PR #223

[PR #223](https://github.com/susanto-dev/homefx/pull/223) merged at
[`cd1822e`](https://github.com/susanto-dev/homefx/commit/cd1822eb50b9b33ff51de39b11aace38cfbeca96).
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/52379290102)
matched 382 public files (49,415,281 bytes). The [inventory](https://github.com/susanto-dev/homefx/blob/cd1822eb50b9b33ff51de39b11aace38cfbeca96/releases/inventory.json)
used 91 records for Preview 0.17.77 and repository 0.2.0.

### Readiness after PR #223

The first TV check still required a full Kodi restart with one saved row.
Account switching and playback recovery had only been exercised offline.

### Changes since PR #202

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

### Changes since PR #191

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

### Source checkpoint after PR #202

[PR #202](https://github.com/susanto-dev/homefx/pull/202) merged on
28 December 2026 at [`eedde68`](https://github.com/susanto-dev/homefx/commit/eedde68774aef1c7cd47a273badda4a74e44f5c5).
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/52312552281)
matched all **314 public files** (38,254,087 bytes).
The [inventory at that commit](https://github.com/susanto-dev/homefx/blob/eedde68774aef1c7cd47a273badda4a74e44f5c5/releases/inventory.json)
contains synthetic Preview **0.17.60** and repository **0.2.0**.
It uses **74 of 128** package records, leaving **54** for releases and rollbacks.

### Readiness after PR #202

The owner had browsed more than 100 movies in Development Video. A saved
row and its focus after a full Kodi restart still needed device testing.

### Source checkpoint after PR #191

[PR #191](https://github.com/susanto-dev/homefx/pull/191) merged at
[`69d0454`](https://github.com/susanto-dev/homefx/commit/69d045427f282bc9002765b992be421b3fc5978a).
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/52280807005)
matched 286 public files (33,699,982 bytes). The [inventory](https://github.com/susanto-dev/homefx/blob/69d045427f282bc9002765b992be421b3fc5978a/releases/inventory.json)
used 67 records for Preview 0.17.53 and repository 0.2.0.

### Source checkpoint after PR #141

[PR #141](https://github.com/susanto-dev/homefx/pull/141) merged at `254b5dc`.
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/51456108635)
matched all 238 public files (25,966,990 bytes) for Preview 0.17.41 and
repository 0.2.0.

### Source checkpoint after PR #137

[PR #137](https://github.com/susanto-dev/homefx/pull/137) merged at `01b673d`.
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/51414833332)
matched all 238 public files (25,961,982 bytes).

### Source checkpoint after PR #125

[PR #125](https://github.com/susanto-dev/homefx/pull/125) merged at `5be6a97`.
The [Pages verifier](https://github.com/susanto-dev/homefx/actions/runs/51340217804)
matched 238 public files (25,937,632 bytes).

### Readiness after PR #125

List selection and browsing had passed on TV. Restoring a saved skin row
and its focus after restart remained unverified.

### Earlier publications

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

## Time to first sample

Run `python3 -m tools.benchmark_tagged_startup` to trace a fabricated
episode from personal discovery through a local recording, tagged AV
start and the first accepted position and duration. Each column of host
times shows an independent median of seven runs in milliseconds. The
total excludes fixture setup and the picker body, including a simulated
30 seconds of viewer deliberation. Reader waits use a separate virtual clock.

| Choices | Virtual reader wait | To picker | Choice to recorder | Recorder to AV | AV to sample | Host total |
|---|---:|---:|---:|---:|---:|---:|
| One local | 4 | 0.21 | 0.25 | 0.04 | 0.10 | 0.57 |
| 20 local | 4 | 0.66 | 1.31 | 0.09 | 0.12 | 2.26 |
| 60 combined | 100 | 3.07 | 1.18 | 0.10 | 0.12 | 4.37 |
| 40 after cloud timeout | 510 | 1.99 | 1.35 | 0.11 | 0.12 | 3.74 |

Local scope skips both other readers. A cloud timeout leaves the
available personal choices intact. No case searched externally.
[Controls](../tests/test_tagged_startup.py) show that Back, local-only
timeout and revoked authorization stop before recording. A failed
position read stops before duration and yields no accepted sample.

AV and polling are immediate here. P01 and P03 still need device timing
and callback evidence. Host variance and simulated waits give no basis
to change the 62.89% estimate, hours or critical path.

## Skin and Search estimates


### Focused artwork rehearsal

[Limit artwork to one row or page](skin-plan.md#keep-artwork-inside-the-focused-row).
S06 moves from 55% to 60% after measuring requests, cancellation and
memory with synthetic swatches. The skin moves from 450 to 455 points
across nine items, taking B10 from 50% to 50.56% and the overall estimate
from 63.29% to 63.31%. Actual assets, decoding and device timing remain
open. Keep 156–280 hours overall and 35–63 hours on the critical path.

### Shorter remote journeys

[Jump to a list page or episode range](skin-plan.md#jump-within-a-preview-or-season).
S04 and S07 now cover a 100-page preview and 5,000 aired episodes
with bounded menus. Preview reads fell from 99 to one. The optional
episode path adds three local checks. Device navigation and timing
remain open, so B10 stays at 50%, the 41-item estimate at 63.29%,
remaining effort at 156–280 hours and the full path at 35–63 hours.

### Cancel Search and limit reads

[Filter Home and choose a source group](skin-plan.md#limit-home-and-search-work).
S03 stays at 75% because storage checks still need a device. S07 moves
from 75% to 80% with cancellation, retry and scoped selection rehearsed
through return. [Per-file track menus](skin-plan.md#switch-subtitle-menus-across-recordings)
also follow successive movie and episode recordings. Allow 4–8 hours instead of 4–9 for S07. The skin totals
450 points across nine items, taking B10 from 49.44% to 50% and overall
progress from 63.28% to 63.29%. The same P06 → S07 → S09 sequence sets
the upper estimate, now 63 hours instead of 64. Hardware timing remains open.

### Direct row and folder access

[Open one visible pin](skin-plan.md#open-one-distant-home-row) and
return from its saved Video folder without reading earlier rows. The
remote adapter now restores the exact card on a later filtered page.
S04 moves from 65% to 70% and 4–9 to 4–8 hours. The skin totals 445
points, moving B10 from 48.89% to 49.44% and the overall estimate from
63.27% to 63.28%. The route to S04 drops to 18–33 hours. P06 still
determines when S07 can finish, so the full path remains 35–64 hours.

### Manual recording controls

[Confirm a position and choose a track](skin-plan.md#confirm-a-starting-point-and-choose-a-track)
connects S07 to the P04 and P05 recording checks. A second resume prompt
is needed only for a position that requires media comparison. Manual
tracks remain separate from subtitle search. The P04, P05 and S07
estimates still include real landing, timing and playback evidence.
The dependencies and critical path hold.

### Details and long searches

[Home and Search](skin-plan.md#reach-a-distant-result) share description
formatting for one selected title. The measured journey now covers a
cancelled choice, a recording and a return to a later page. This completes
the offline integration step in S07, moving it from 70% to 75% and
5–10 to 4–9 hours. The nine skin items total 440 points, taking B10
from 48.33% to 48.89%. Counting B10 once moves the overall estimate
from 63.25% to 63.27%. The full chain falls from 36–65 to 35–64 hours
with unchanged dependencies. Kodi and provider checks remain open.

### Managing Home pins

[Find and remove pins](skin-plan.md#manage-distant-pins) covers My List
lookup, preview, local pinning, review and removal across filters and a
restart with only the chosen row visible. Home now also checks a saved
Video position on demand. S03 and S04 still need device storage, revocation
and navigation checks. The remaining effort and dependencies hold.

### Cross-tab resume

[One recorder across tabs](skin-plan.md#one-recorder-across-tabs) connects
Home and Search. Two explicit selections read local sources twice in total.
A late stop cannot redirect the second return. S04 and playback estimates
hold until device navigation and callback delivery can be verified.
The optional skin stays outside the critical path.

### Large list navigation

[Find and position a list](skin-plan.md#find-and-position-a-list) covers
local creator matches, moving a distant pin and returning from preview.
Repeated jumps to the last of 100 lists now need one header scan instead
of 12. The S02, S03 and S06 estimates hold pending permission checks,
device storage and hardware measurements. No dependency changed.

### Four-tab remote navigation

[One remote model](skin-plan.md#move-between-four-tabs) connects Home,
My List, Search and Settings without loading inactive tabs. S01 moves
from 60% to 65% and 6–11 to 5–10 hours after integrating tab navigation.
Skin progress rises from 47.78% to 48.33% (435 points across nine items).
Overall progress rises from 63.24% to 63.25%. B07 still determines
when S04 can finish. The critical path remains 36–65 hours.

### Saved progress in Search

[Details, seasons and saved positions](skin-plan.md#choose-a-season-and-return-to-a-saved-title)
now cover matching Video stops across different list and result pages.
S07 rises from 65% to 70%. The nine skin items reach 430 points,
moving B10 from 47.22% to 47.78% and overall progress from 63.22%
to 63.24%. Returning to two long rows took two remote presses instead
of 69 in the fixture. The remaining 5–10 hours for S07 and 36–65 hours
on the full path still depend on real playback and device verification.

### Search memory and startup choices

[Deep Search](skin-plan.md#deep-search-memory) reduced peak allocation
on mixed page 500 by 30% with a small increase on misses. The
[startup picker](skin-plan.md#compare-saved-positions) presents a separate
resume choice before subtitle search and checks return to the selected
title. S06 and S07 retain their estimates because the remaining work
depends on hardware, rendering and real callback evidence.

### From typing to Video

[Local typing and confirmed Next](skin-plan.md#type-locally-and-choose-an-episode)
and [remote source selection](skin-plan.md#choose-a-source-with-the-remote)
connect the offline controls to Video. S04 moves from 60% to 65% and
5–10 to 4–9 hours. That shortens the Search controls path to 18–34 hours.
The full 36–65 hour path still waits on playback and acceptance. Skin
progress moves from 46.67% to 47.22% (425 points across nine items).
Overall progress moves from 63.21% to 63.22%. Kodi input remains open.

### Choose what appears on Home

[Settings and remote navigation](skin-plan.md#choose-visible-lists) move
list selection out of daily browsing. A viewer can keep a few rows visible
without deleting the other pins. From Home, Down reaches a title directly.
Opening details still needs Select. Nothing starts playing on focus.

[Find pins in Settings](skin-plan.md#find-pins-in-settings) now supports
multi-page selection without loading titles. S03 stays at 75% pending
device storage checks. [Large Home](skin-plan.md#navigate-a-large-home)
moves S06 from 50% to 55% after measuring restart and repeated keys.
[Filtered Search return](skin-plan.md#return-to-a-filtered-search)
connects results to Video and back, moving S07 from 60% to 65% and
removing one hour of integration work from both estimates. Kodi and
actual callback timing remain open. Skin progress rises from 45.56% to
46.67% (420 points across nine items). Overall progress moves from
63.18% to 63.21%. The full path falls from 37–66 to 36–65 hours.

### First redesign update

| Change since the first redesign estimate | Completion | Remaining hours | Basis |
|---|---:|---:|---|
| **S01** layout | 60% | 7–13 → 6–11 | Featured title and caption positions are in the XML study. Actual rendering remains open. |
| **S03** Settings | 70 → 75% | 2–4 | One visibility edit with saved order and restart. Verify the editor on a device. |
| **S04** Home and Search | 60% | 6–11 → 5–10 | Local and explicit results now share selection and return logic. Connect the controls on Kodi. |
| **S06** performance | 40 → 50% | 7–12 → 6–11 | Measured catalogue work and XML cost. Artwork, hardware and network waits remain open. |
| **S07** details | 60% | 7–13 → 6–11 | The recording player covers separate source and resume choices. Verify real callbacks after approval. |

The nine skin estimates total 410 points, moving B10 from 43.89% to
45.56%. B10 counts once, so overall progress moves from 63.14% to
63.18%. The remaining work falls by 4–6 hours against the expanded
164–292 hour plan. The earlier 152–268 hour plan excluded the redesign.
The snapshots below describe earlier estimates.

### Filter an explicit search without another request

[Browse one response](skin-plan.md#browse-one-response) now covers 100
pages from one simulated lookup. Only the current page formats labels.
The [four-tab study](skin-plan.md#measure-the-layout-study) adds a featured
title and horizontal captions. Its XML took about 0.19 ms more CPU to parse
on the host. Kodi focus and artwork costs are still unknown. S01, S04 and
S07 remain at 60% pending integration. No change to the 164–292 hours or
38–68 hour critical path.

### Unified Search and Video details

[Search and return](skin-plan.md#unified-search-and-return) now connects
a local match or explicit fixture lookup to episode choice, personal
sources and the recording player. Back restores the selected card.
[Performance samples](skin-plan.md#measure-the-new-search-path) show
unchanged local peak allocations and read counts. Device timing is open.

The expanded design adds an estimated 12–24 hours to the previous plan.
Allow 4–8 for S01 layout, 2–4 for S04 Search controls, 3–6 for S06 artwork
and device performance, and 3–6 for S07 details and return. This reserves
the full preliminary allowance until integration shows which tasks overlap.
The extra S07 work extends the full critical path from 35–62 to 38–68 hours.
The existing widget milestone is independent. The previous estimates below
are historical. S04 and S07 stay at 60% and the mean stays at 63.14%
because XML integration and device checks are still outstanding.

## Visible cards and saved Next

In My List → Public, enter a [fabricated list reference](../tests/test_skin_remote_reference.py).
Check creator and visibility before Pin. Back returns to Public. Only
Settings → Save keeps a pin across restart. Reaching page 100 of a
1,983-title fixture took two dialog replies and two preview reads including
the opening page. No header scan or external request was needed.

On Home or Search, finish moving before asking for
[visible swatches](../tests/test_skin_visible_artwork.py). Supply the first
on-screen slot and capacity. Keep offscreen placeholders empty. On the
100-list fixture in `tools.skin_performance`, time 101 passes on the
first Home card and the first mixed local “Title” result with a constant
swatch. Reducing capacity from 20 to four cut reads from 20 to four and
local profile probes from 84 to 20. Median host time fell from 0.303 to
0.064 ms on Home and from 0.211 to 0.052 ms in Search. Neither needed
a new preview. These are synthetic palette slots without image decoding.

For [saved Next](../tests/test_skin_saved_next.py), reopen a completed
S1E2 and confirm S2E1 only after reconciling the complete aired series.
Use idle reporting and history journals. The optional activity reader
must be a pure local fixture probe. Confirmation alone reads no sources.
The Home test uses one list read and one local checkpoint read through
dispatch. Choose a separate authorized file and record a 67-second stop.
Reopen that episode and verify landing independently. The earlier
completion survives. A new rewind, correction or withdrawal cancels
the stale offer. No service report or player activation is involved.

## Tagged rewinds and personal sources

The [recording timer](../tests/test_skin_timer.py) pairs two synthetic
readers at source selection. A seek notification interrupts startup but
provides no position. Deliver it, then poll position and duration on the
same handle. A newer seek supersedes the pair. A raw offset cannot prove
a resume landing or replace the saved pause after a seek.

On a later Home page, land at 127 seconds, pause and rewind to 25 seconds
with two timer pairs in total. In Search, queue a scrub before delivering
the episode start and save 240 seconds after one pair. A stopped attempt
cannot supply a timer reading to a replay. There is no scheduled timer
or Kodi player in this exercise.

For [personal sources](../tests/test_personal_source_cost.py), compare the
previous and current group checks in alternating order on the same host.
Warm up with 11 pairs and measure 101 pairs with 20 authorized movie
fixtures in each requested group. Time to enter the picker fell from
714 to 598 µs for local Video, 2,542 to 2,349 µs for combined Video
and 2,405 to 2,217 µs for combined Home (medians). Use the movie fixture
in `tools.discovery_performance` and the combined Home setup in
`test_skin_discovery`. These figures cover host work only. A bad final
grant still invalidates its group without automatically searching elsewhere.

## Earlier saved positions

### Return to a later page on Home

On page two, [movie](../tests/test_skin_local_progress.py) and
[episode](../tests/test_skin_local_episode.py) details restore focus and
show the local 2:07 stop with one guarded Video list read per label.
The same show is second in the mixed row and first after filtering.
A reordered movie page withholds the stop. This expands S04 and S07
offline coverage. TV navigation and rendering still gate both estimates.

### Reopen a saved episode and keep a resume choice

On a pinned show, [selecting an aired episode](../tests/test_skin_local_episode.py)
can now show its measured local pause after restart. The series and mixed
views share the same check. An episode replacement at the same season
and number cannot inherit the position.

[Tagged Video](../tests/test_interleaved_restart.py) can now finish the
first movie's resume choice when a different title saves during the prompt
or before landing. With one save at each boundary, the synthetic rewind
to 40 seconds needs eight private reads and six activity probes, up from
six and six. There is still one prompt and one landing sample. The local
75-second case keeps its manual subtitle choice with no extra feed read.

S04 and P05 remain at 60% pending device checks. The mean at that
stage was 62.90%. The 152–268 hours and dependency order are unchanged.

### A saved Video pause on Home

S04 moves from 55% to 60%. A reopened Home card can now show the
[local position](skin-plan.md#show-a-saved-movie-pause) from a separate
Video recording. The rehearsal checks the saved layout and Video list
around the private read. That first rehearsal covered movies in the first window.

The nine skin estimates total 395 points, so B10 moves from 43% to 44%.
Counting B10 once at full precision moves the overall estimate from
62.89% to **62.90%**, still 63% rounded. No device check was retired.
The remaining 152–268 hours and 35–62 hour full critical path stand.

### Compare activity on restart

A [tagged saved movie](../tests/test_tagged_restart_comparison.py) stops
at 75 seconds. A newer verified rewind to 40 seconds in the fabricated
Trakt snapshot supplies the suggestion. One prompt and a separate timer
observation confirm the choice. Neither record changes. A newer verified
completion suppresses the prompt. A tie between different positions
offers both, with no default.

The successful rehearsal checks each record four times through consent
and twice more through landing. These are local comparisons with no
service requests. Explicit absence leaves the local pause eligible.
A failed probe or a changed snapshot withdraws the decision. The tagged
path needs an exact local pause or confirmed completion. It cannot establish cross-device
freshness or verify real seeks.

### Keep separate pauses

Previously a second movie displaced the first pause. In the [tagged
rehearsal](../tests/test_widget_tagged_retirement.py), both movies reopen
at their own positions, 75 and 215 seconds. Completing the first and
delivering its late stop leaves the second at 215 seconds. The [other
recorder](../tests/test_local_restart.py) also restores a movie and an
episode stopped at the same instant.

Each private fixture keeps up to 32 titles including retired positions.
At capacity it refuses a new title and still accepts a newer rewind for
an existing one. This bounds the experiment without choosing an eviction
policy. Each title retains one exact file and edition. A change during the
comparison itself still cancels the resume check. The older single entry lacks
a separate title key and keeps its original replacement rules through the
first successful write. A newer different title can replace that legacy
entry during conversion. Its timestamp survives as a lower bound for
new titles so a delayed stop cannot restore a completed pause.

P05 remains at the offline ceiling of 60%. Real reporting and device
checks still govern the 27–47 hour reporting path. No dependencies or
hours changed.

## Earlier playback and rights checks

[Backlog context](backlog.md#reconciliation-after-pr-240) · Historical evidence, including the package counts at the time of review.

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

## Saved list and history recovery

### Recover viewing corrections after a title disappears

[Saved Video](../tests/test_widget_history.py) can now check a lost
reply without selecting the original movie or episode. After Undo
latest, viewing 12 must be absent and viewing 11 must retain its
original time before the movie is reported as still watched. After
Mark watched, the episode can leave the unwatched list. Ambiguous
history stays pending. Neither check can repeat the change.

Each eligible check uses one simulated settings read and one trusted
history snapshot. An idle check makes no requests. The journal supplies
the title and the check requires the same profile and sole reporter.

B06 moves from 55% to 60% for offline correction recovery across
restart and removal of the original view. The 41-item mean moves from
63.02% to **63.14%**. Live confirmation and device evidence remain
outstanding. The 152–268 hours and 35–62 hour critical path still apply.

### Check Watchlist without a tile

A viewer can explicitly [check a pending Watchlist change](../tests/test_widget_lists.py)
after losing the original selection. The journal identifies the movie
or whole show. One simulated settings read verifies the account before
one trusted fixture supplies membership. No change is replayed. A
failed or incomplete answer, different title or changed session cannot
clear the entry. An idle check or a different destination needs no reads.

The fixture client has no Watchlist operation. This covers the local
decision only. T06 stays at 55% pending service evidence and consent.

### Recover an unpinned destination

A viewer can now choose the exact owned list independently of saved
widgets. [After restart](../tests/test_widget_lists.py), a renamed
destination with no remaining movie takes four simulated reads to
check, then none when idle. No widget is pinned and no change is
replayed. A whole-show add still needs the show itself. A movie
with the same ID or a liked list alone cannot confirm the change.

T06 moves from 50% to 55% because lost replies for owned lists can
now be checked even after both the source tile and widget disappear.
The account area moves
from 64% to 65% and the 41-item mean from 62.90% to **63.02%**.
Live consent, history checks and remote verification remain open.
The 152–268 hours, dependency order and 35–62 hour critical path hold.

### Recover a removal from an empty folder

After a lost removal reply, the original tile may be gone. A viewer can
now [check the saved destination](../tests/test_widget_lists.py) after
restart without reselecting the title. The offline check verifies the
account, saved selection and ownership, then reads the entire list.
It never repeats the change. Absence confirms the requested state,
without establishing which action caused it.

An empty folder takes four simulated reads. Two pages take five. A
second check after reconciliation makes none. A movie on page two
keeps the change unresolved. A show with the same number cannot stand
in for it. Incomplete pages, duplicate titles and withdrawn access
preserve the journal. B05 remains at 60% pending consent and
verification of real account behavior.
