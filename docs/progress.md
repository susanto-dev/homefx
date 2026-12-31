# HomeFX progress and dependencies

31 December 2026 · [Sprint baseline #340](https://github.com/susanto-dev/homefx/pull/340) · [Backlog and acceptance criteria](backlog.md#how-to-read-the-backlog)

**63.77% estimated engineering progress across 41 items.** The next device
milestone is one saved widget row that survives restart. Native playback
starts with one authorized local movie and one aired episode. Neither
milestone needs the optional HomeFX skin or a provider account.

| Area | Items | Mean progress | Remaining engineer-hours |
|---|---:|---:|---:|
| [Browsing and personal library](#browsing-and-personal-library) | 11 | 70% | 61–115 including skin |
| [Trakt and account data](#trakt-and-account-data) | 8 | 65% | 25–43 |
| [Real-Debrid](#real-debrid) | 6 | 47% | 22–37 |
| [Sources and playback](#sources-and-playback) | 6 | 54% | 25–42 |
| [Distribution, quality and governance](#distribution-quality-and-governance) | 10 | 72% | 21–40 |
| [Optional skin](#optional-skin) | 9 under B10 | 54% | 36–71 |
| **All work counting B10 once** | **41** | **64%** | **154–277** |

Allow **118–206 hours** outside the skin and **36–71 hours** for the
skin. Together that is roughly **20–35 eight-hour days** for one engineer.
This includes conditional experiments and one pass of recurring safeguards.
It excludes waiting for approvals, services, hardware or legal review,
future maintenance and major rework. No release date follows from these figures.

[Critical path](#critical-path) · [Owner decisions](#execution-waves-and-owner-decisions) · [Skin details](#optional-skin) · [Sprint evidence](#sprint-evidence)

## How to read the estimates

- Each percentage estimates progress toward the named acceptance checks.
  Use 0 for untouched work, 10–30 for investigation or disconnected scaffolding,
  35–60 for partial or offline behavior, 65–85 for integrated paths with gaps
  and 90–95 for repeatable checks awaiting final confirmation. Reserve 100 for
  accepted scope. These are planning judgments, independent of test pass rates.
- Average the percentages within each area and round once. B10 uses the unrounded mean
  of S01–S09. The project mean gives B10 one vote. Sum hours independently
  using the nine skin estimates in place of B10. The low end assumes a clean
  run and the high end allows a correction and retest.
- **Offline** means simulated behavior. **Built** means implementation or
  automation exists. **Trial** means some device evidence exists for the stated
  scope. **Hold** needs a decision or outside evidence. **Pending** has no
  accepted implementation. Every row has remaining work.
- **After** gives direct predecessors for the proposed verification order.
  **Feeds** lists their direct successors. A dash means no internal dependency
  in that direction. These are planning relationships, including conservative
  sequencing for shared device checks. They do not block independent fixture
  work or grant permission for live activity.

## Critical path

For each endpoint, add its hours to the longest incoming path. Calculate
each end of the range separately. Parallel branches finish before their join.
This model assumes independent capacity and immediate approvals. The hours
below are elapsed working time under those assumptions, excluding waits.

| Milestone | Longest chain of remaining checks | Hours |
|---|---|---:|
| Widget restart and timing | Q01 → R02 → R01 → B01 → T01 → T03 → B02 → T07 → Q04 | 19–32 |
| Local movie and episode | Q01 → R02 → R01 → B01 → P03 → P04 | 16–27 |
| Conditional provider trial | Q01 → R02 → R01 → B01 → P03 → P04 → D06 | 21–36 |
| Reporting through Next | Q01 → R02 → R01 → B01 → T01 → T02 → T06 → B06 → P05 → P06 | 27–46 |
| Conditional public access review | Q01 → R02 → R01 → B01 → T01 → T03 → B02 → T07 → Q04 → T08 | 22–38 |
| Search controls and guarded results | Q01 → R02 → R01 → B01 → T01 → T03 → B02 → B07 → S04 | 17–32 |
| Search through playback and return | Q01 → R02 → R01 → B01 → T01 → T02 → T06 → B06 → P05 → P06 → S07 | 30–54 |
| Full scope including skin | Q01 → R02 → R01 → B01 → T01 → T02 → T06 → B06 → P05 → P06 → S07 → S09 | 34–62 |

**Search to playback.** B07 now explicitly feeds S04. Search can be
rehearsed separately while the full interaction waits for the S04 adapter,
P06 playback and conditional D06 trial to join at S07. S08 runs alongside
S07. Both must finish before S09. These milestone times overlap. Do not
add them to the project hours. T04 ties T02 on the path into T06.

**Full-scope constraint.** The account and history branch reaches P05 later
than the local player branch in this model. S07 then waits for P06 and the
provider branch for full coverage. S09 also needs working Kodi windows,
device evidence, rights and rollback. If access remains private or provider
approval is deferred, report those paths as held. The existing widget path
can proceed independently. [Playback batches 2–6](playback-plan.md#implementation-batches)
govern S07. The local-only rehearsal can skip D06.

## Execution waves and owner decisions

1. **Parallel preparation.** Recheck the build and package inventory, inspect
   the dependency graph, review rights, rehearse provider storage and transport,
   and work on S01 and S02 independently. Continue local source checks.
2. **First device evidence.** With owner approval, verify the installed build,
   restore one saved row, then measure cold and warm loads. Separately review
   the native adapter and test explicitly authorized local media. Keep managed
   copies and external source adoption deferred.
3. **Conditional journeys.** Keep Preview synthetic and Development read-only.
   Require separate consent for real accounts, playback, provider resolution
   and writes. Verify lost-response recovery before enabling any retry.
   S05, S06 and S08 can advance alongside playback after S04.
4. **Acceptance.** Check the selected paths on device. Record skipped paths
   explicitly. Keep Trakt private under R6 and MIT in force under R7 until
   [access](activation-checklist.md) and [rights](licence-review.md) checks
   have their respective approvals. Umbrella is optional.

## Evidence and maintenance

[Earlier validation](progress-workloads.md#validation-through-the-first-roadmap-review)
and [sprint evidence](#sprint-evidence) separate prior measurements from
the current estimates. [Automatic Pages verification for #367](https://github.com/susanto-dev/homefx/actions/runs/53018630294)
matched 466 public files and 63,407,656 bytes. The dependency graph
included all 37 local pins and another filelock version. Private alerts
remained inaccessible.

On each scope change, update the dated evidence, stage, effort and edges
together. Recalculate the means, both hour totals and longest chains after
checking for missing IDs and cycles. Retain the original IDs and record
owner choices in [decisions](decisions.md).

## Browsing and personal library

[Detailed evidence and acceptance criteria](backlog.md#browsing-and-personal-library)

| Item | Progress | Hours | After | Feeds | Evidence | Remaining check |
|---|---:|---:|---|---|---|---|
| B01 Installation | 85% | 2–3 | R01 | T01, P03, R03 | **Built** · Kodi 21 manifests and separate ZIPs | Install Preview from repository 0.2.0 on a clean profile. Check Development stays separate. |
| B02 Widgets and folders | 80% | 2–4 | T03 | B07, B09, T07, Q04 | **Trial** · Saved list and 100+ movies exercised | Reopen one saved widget row after restart. Verify finder focus, folder handoff and overlapping lists. |
| B03 Shows and episodes | 75% | 3–5 | T05 | B04 | **Built** · Season browsing and cross-season filters | Compare counts, unknown progress and refresh against a known series. |
| B04 Continue Watching | 70% | 3–5 | B03, T04 | P06 | **Built** · Combined movie and episode rows | Verify partial progress, order and season focus separately from Next. |
| B05 Save and remove | 60% | 3–6 | T06 | — | **Offline** · Fresh ownership and [empty folder recovery](#recover-a-removal-from-an-empty-folder) | Verify owner, membership and removal consent. Recover a lost reply without replay. |
| B06 Viewing corrections | 60% | 4–7 | T06 | P05 | **Offline** · [Readback after view loss](#recover-viewing-corrections-after-a-title-disappears) with one reporter | Undo one viewing by ID. Prove earlier plays survive and damaged records block reads. |
| B07 Title search | 75% | 2–4 | B02 | B08, S04 | **Built** · Local matching and paging | Cancel keyboard and picker. Restore result focus and check folder actions. |
| B08 Similar movies | 70% | 2–3 | B07 | — | **Built** · Related movie lookup | Check relevance, entitlement and Back on TV. |
| B09 Dates and sorting | 75% | 2–3 | B02 | — | **Built** · UTC filters for missing and upcoming dates | Check inclusive day 30 and missing dates. Keep regional rules open. |
| B10 Home layout | 54% | 36–71 subtotal | S09 | — | **Offline** · Existing Kodi widgets first. Optional original four-tab prototype | Use B02 for the current widget path. See S01–S09 for the separate skin rollout. |
| B11 Episode calendar | 70% | 2–4 | T05 | — | **Built** · Personal and selected-show views | Compare coverage, dates, entitlement and focus on TV. |

## Trakt and account data

[Detailed evidence and acceptance criteria](backlog.md#trakt-and-account-data)

| Item | Progress | Hours | After | Feeds | Evidence | Remaining check |
|---|---:|---:|---|---|---|---|
| T01 Trakt login | 80% | 3–5 | B01 | T02, T03, T04 | **Trial** · Program login, rotation and restart | Verify Video persistence, denied access, expiry and interrupted refresh. |
| T02 Account controls | 75% | 2–4 | T01 | T06, T08 | **Trial** · Program cancellation and disconnect | Check Video switch and revocation with consent. Protect existing selections. |
| T03 Saved lists | 80% | 2–3 | T01 | B02, T05 | **Trial** · Real list saved in Video | Restore the correct account and selection across a restart. |
| T04 Movie progress | 70% | 2–4 | T01 | B04, T06 | **Built** · Watched and paused read guards | Check entitlement and missing pages. Never classify a failed read as unwatched. |
| T05 Read-only views | 70% | 3–5 | T03 | B03, B11 | **Built** · Show, combined and account views | Compare calendar coverage and watched progress independently. |
| T06 Account changes | 55% | 6–10 | T02, T04 | B05, B06 | **Offline** · [Owned folder readback](#recover-an-unpinned-destination) and guarded manual retry | Review isolated write adapter and obtain consent. Verify uncertain responses by readback before manual retry. |
| T07 Cache and limits | 70% | 4–6 | B02 | Q04 | **Built** · Five-list workload and recovery after a late page limit | Measure cold and warm reads, memory and rate-limit recovery on hardware. |
| T08 Wider access | 20% | 3–6 | G02, Q04, T02 | — | **Hold** · Private Development access only | Document privacy and terms, obtain production approval and separate owner release decision. |

## Real-Debrid

[Detailed evidence and acceptance criteria](backlog.md#real-debrid)

| Item | Progress | Hours | After | Feeds | Evidence | Remaining check |
|---|---:|---:|---|---|---|---|
| D01 Provider authorization | 45% | 3–5 | D04 | D02, D05 | **Offline** · Grant polling and refresh fixtures | Confirm registration and test denial, pending and expiry after approval. |
| D02 Account and links | 45% | 3–5 | D01 | D05 | **Offline** · Synthetic download and resolution checks | Confirm entitlement and exact authorized link separately from title identity. |
| D03 Private storage | 55% | 3–5 | — | D05 | **Offline** · Process recovery and durable claims | Check Android permissions, crash recovery and account isolation. |
| D04 Provider transport | 55% | 3–5 | — | D01, D05 | **Offline** · Local bounded TLS and form tests | Validate fixed hosts, DNS, redirects and cancellation on device. |
| D05 Session coordination | 55% | 5–8 | D01, D02, D03, D04 | D06 | **Offline** · Cloud and host grant rechecks through handoff | Verify atomic account binding and reconfirm changed accounts. Block replay on uncertainty. |
| D06 Provider trial | 25% | 5–9 | D05, P04 | S07 | **Hold** · Disconnected account dialogs | Check quotas and revocation. Seek session approval, then separate approval for one authorized handoff. |

## Sources and playback

[Detailed evidence and acceptance criteria](backlog.md#sources-and-playback)

| Item | Progress | Hours | After | Feeds | Evidence | Remaining check |
|---|---:|---:|---|---|---|---|
| P01 Personal sources | 60% | 4–7 | — | P03 | **Offline** · Measured reader waits and cancellation before title disclosure | Verify authorized local input and measured waits. Errors block automatic search. External sources remain gated. |
| P02 Umbrella option | 15% | 3–6 | G02, P03 | — | **Hold** · Route and licence inspection | Only if adopted, verify provenance and a supported movie, episode and cancel path. |
| P03 Native callbacks | 65% | 6–9 | P01, B01 | P02, P04 | **Offline** · [Tagged manual seeks](#seek-and-restart-evidence) and timer reads through replay | Review the Kodi adapter. Verify exact file, cancellation, unrelated callbacks and return focus. |
| P04 Local playback | 55% | 5–9 | P03 | D06, P05 | **Offline** · [Show and hide subtitles](subtitle-feasibility.md#offline-manual-controls), seek and stop on the active profile | Verify movie and episode picture, audio, subtitle timing, errors and Back. Check S23 airplane mode. |
| P05 Resume and reporting | 70% | 4–7 | P04, B06 | P06 | **Offline** · [Confirmed completion across tabs](#completion-from-search-to-home) and independent timer evidence | Verify one reporter, conflict choice and completion semantics after corrections. Require separate write consent. |
| P06 Next episode | 60% | 3–4 | P05, B04 | S07 | **Offline** · Successor, series revision and original play method checked through dispatch | Check verified completion, seek-only stop, cancellation and failure before Next. |

## Distribution, quality and governance

[Detailed evidence and acceptance criteria](backlog.md#distribution-quality-and-governance)

| Item | Progress | Hours | After | Feeds | Evidence | Remaining check |
|---|---:|---:|---|---|---|---|
| R01 Preview distribution | 90% | 1–2 | R02 | B01 | **Built** · Reproducible ZIPs and automatic Pages | Compare installed Video files and version with the hosted build. |
| R02 Package integrity | 90% | 1–2 | Q01 | R01 | **Built** · Immutable inventory, hashes and index | Check count and byte ceilings on the next candidate. Reserve rollback space. |
| R03 Upgrade and rollback | 75% | 3–5 | B01 | S09 | **Built** · Offline upgrade and saved URL checks | Test origin, updates and rollback on a disposable profile. |
| Q01 Build matrix | 95% | 1–2 | — | R02, Q03 | **Built** · Python 3.11 and 3.12 and repeatable builds | Repeat both checks on the next runtime candidate. |
| Q02 Dependency review | 80% | 2–4 | — | — | **Built** · Locked graph and scheduled scans | Reconcile the graph-only filelock entry and obtain authorized alert evidence. |
| Q03 Kodi checker | 55% | 3–6 | Q01 | — | **Built** · Ruff, manifests and hash locks | Review offline inputs and schema compatibility before claiming full checker coverage. |
| Q04 Device evidence | 60% | 3–5 | B02, T07 | T08, S09 | **Trial** · Earlier TV storage and browsing checks | Capture sanitized restart, focus, Back, memory and timing evidence for the current build. |
| G01 Original-code rights | 45% | 2–4 | G02 | — | **Hold** · MIT remains in force | Confirm contributor rights, compatible notices and source terms before any GPL decision. |
| G02 Third-party compliance | 40% | 4–8 | — | T08, P02, G01, S09 | **Hold** · Package provenance and brand review | Clear artwork, service terms, attribution and official distribution rights with documented evidence. |
| G03 Public hygiene | 85% | 1–2 | — | — | **Built** · Public guides and evidence omit private data | Check next artifacts and reports for identifiers, logs, secrets and misleading branding. |

## Optional skin

[Detailed evidence and acceptance criteria](skin-plan.md#parallel-batches)

| Item | Progress | Hours | After | Feeds | Evidence | Remaining check |
|---|---:|---:|---|---|---|---|
| S01 Four-tab layout | 65% | 5–10 | — | S04 | **Offline** · Static 1080p XML and [remote model](skin-plan.md#move-between-four-tabs) | Verify Kodi rendering, safe areas, remote navigation and Back. |
| S02 Playlist catalogue | 55% | 3–5 | — | S03, S04, S05 | **Offline** · Synthetic visibility and preview cases | Verify Trakt IDs, permissions, pagination and limits. |
| S03 Row controls | 80% | 2–4 | S02 | S04 | **Offline** · [Filter visible pins](skin-plan.md#limit-home-and-search-work), reorder and restart | Check persistence and isolation on actual device storage. |
| S04 Video adapter | 80% | 3–7 | B07, S01, S02, S03 | S05, S06, S07, S08 | **Offline** · [Remote folder return](skin-plan.md#open-one-distant-home-row) and [saved stop and restart](skin-plan.md#save-a-measured-stop) | Verify loading, denial, revocation and Back on Kodi. |
| S05 Discovery and refresh | 55% | 3–6 | S02, S04 | S09 | **Offline** · Saved refresh prunes withdrawals independently of pending edits | Verify public URLs, private refresh and revoked access with consent. |
| S06 Performance and artwork | 70% | 6–11 | S04 | S09 | **Offline** · [Focused swatches](skin-plan.md#keep-artwork-inside-the-focused-row) and [shared-title preview measurements](skin-plan.md#preview-a-title-shared-by-many-lists) | Measure hardware latency, requests and memory. Verify asset rights before replacing placeholders. |
| S07 Details and return | 85% | 3–8 | S04, P06, D06 | S09 | **Offline** · [Rich details and page return](skin-plan.md#reach-a-distant-result), confirmed Next and [scoped source choice](skin-plan.md#limit-home-and-search-work) | Verify episode choice and focus after playback batches 2–6. Skip provider work for local-only rehearsal. |
| S08 Kodi integration | 0% | 7–12 | S04 | S09 | **Pending** · No installable skin manifest | Supply licensed fonts, windows, settings, accessibility, packaging and a safe switch back. |
| S09 Skin acceptance | 0% | 4–8 | S05, S06, S07, S08, G02, R03, Q04 | B10 | **Pending** · Device and release review outstanding | Verify privacy, disconnect, mixed lists, rollback, rights and capacity before distribution. |

## Sprint evidence

[Display and Search](progress-workloads.md#review-rows-and-artwork-together)
now need fewer separate actions. [Video page return](progress-workloads.md#reuse-a-restored-video-page)
avoids a second library read. Device checks still set the schedule.

### Control display work and return to an episode

[S06](progress-workloads.md#choose-how-much-artwork-to-load) can keep
five captions with zero or one swatch read. [B07](progress-workloads.md#browse-a-local-query)
reduces repeat scans. [P01](progress-workloads.md#show-the-current-source-check)
lets the viewer cancel before the next reader. [Episode return](progress-workloads.md#keep-the-selected-episode-filter)
retains the original filter. Hardware timing and account checks still
govern the estimates.

### Less work on long lists

[Visible order](progress-workloads.md#reorder-visible-home-rows) preserves hidden slots.
[Paging](progress-workloads.md#page-through-a-mixed-list) and [movie details](progress-workloads.md#return-to-a-saved-movie-detail)
save local work. [Subtitle ranges](progress-workloads.md#choose-a-native-subtitle-range)
use two extra reads.

### Review staged rows and return to one title

[S03 and S06](progress-workloads.md#review-just-the-rows-on-home) each
gain five points for integrated sparse selection through restart and
featured strips across Home, Search and list previews. Skin moves from
480 to 490 points across nine items, or 54.44%. Counting it once moves
the overall estimate from 63.74% to 63.77%. [Continue and native timing](progress-workloads.md#return-to-one-continue-detail)
reduce the work on return and reject interrupted observations. They do
not settle Kodi attribution. Device gates, dependencies and hours hold.

### Share the focused poster

[S01 and S06](progress-workloads.md#share-the-focused-poster) reuse the
focused swatch for the feature or omit artwork altogether. This adds
offline display evidence. Rendering and hardware costs remain open.

### Choose a title or start over

[S07](progress-workloads.md#choose-a-visible-title-without-typing)
reaches the last visible title in two replies without typing.
[P05](progress-workloads.md#restart-a-recording-from-zero) checks a
fresh rewatch after a saved landing. Real remote input and callback
timing remain open, so estimates and dependencies hold.

### Find a title inside a list

[S06](progress-workloads.md#open-one-row-among-100-pins) returns two
headers for one row even with all 100 pins visible.
[S07 and P01](progress-workloads.md#open-a-match-and-retry-one-reader)
cover details and return from a specific list and a single failed reader
retry. Device timing, access and focus checks still govern the estimates.

### Verify two episodes separately

[P05, P06 and S07](progress-workloads.md#complete-the-chosen-successor)
cover a second completion and an explicit third offer. Home retains the
episode label across redraws. The same hardware and account checks remain.
The estimates and dependency order hold.

### Keep local Search responsive

[B07 and S06](progress-workloads.md#return-from-local-title-details) avoid
three repeat scans for details and Back. Page 500 took under 0.12 ms at
the median in two host runs. On-device display work still needs timing.

### Completion from Search to Home

P05 moves from 65% to 70%. Earlier runs compared saved observations.
The [current rehearsal](progress-workloads.md#observe-a-saved-completion) produces the
completion from a tagged Search recording, retires the exact saved pause
and checks it after restarting in Home. Independent timer evidence and
one confirmed synthetic response are required. A missing response leaves
reporting pending across restart. It cannot trigger another submission.

Confirm S2E1 separately and then choose an authorized fixture. P06 stays
at 60% until callback identity, episode freshness and remote focus can
be checked on hardware. No service or device check has been removed.
The 40 rows excluding B10 now total 2,560 points. With B10 at
480 ÷ 9, the project moves from 63.62% to 63.74%, still 64% rounded.
The 154–277 hours, dependencies and 34–62 hour critical path hold.

### Reopen a reordered feed

[B04 and Q04](progress-workloads.md#reopen-continue-watching-after-a-reorder)
now cover a mixed episode moving from first to last. Binding and return
avoid 150 identity builds together. The unchanged 58 reads per open
still need device measurements.

### Find within a list

[Preview, artwork and track counts](progress-workloads.md#find-a-title-and-choose-a-track)
cover B07, S06 and S07. Device input and rendering still determine
acceptance. The 34–62 hour critical path holds.

### Keep the selected list

[Display, Search and saved Next](progress-workloads.md#fewer-prompts-on-long-lists)
reduce mixed-list replies from 36 to three, avoid repeated scans at the
last card and carry the chosen pin into a confirmed successor. S03, S06
and S07 still need device storage, timing and return checks. Hours and
dependencies hold.

### Choosing from a long menu

[Remote list and source choices](progress-workloads.md#remote-list-and-source-choices)
cover a 100-list jump and a 40-source choice without reading neighbouring
previews or rescanning groups. P01, S04 and S07 still need hardware,
permission and remote checks. Estimates and critical path hold.

### Limit a large Home in Settings

[Keep through here](skin-plan.md#choose-a-last-home-row) trims the
visible rows in pin order, including across pages. S03 remains at 75%.
The local edit reuses existing persisted checks. Storage isolation and
remote usability still need device evidence. The critical path holds.

### Rewind before returning

[Measured rewinds and source selection](progress-workloads.md#tagged-rewinds-and-personal-sources)
connect P03 and S04 to independent Home and Search timer pairs. P01
avoids repeating title validation for every menu item. Estimates and
dependencies hold. The next evidence needs actual callback attribution,
device timing and authorized media.

### Visible cards and saved Next

[Public preview, artwork and Next](progress-workloads.md#visible-cards-and-saved-next)
move S05 from 50% to 55%, S06 from 60% to 65% and S07 from 80% to 85%.
A single Home or Search journey now covers confirmation, a new file,
a measured pause and return. Reusing that journey cuts an hour from
the clean S07 estimate. Keep the upper bound for device corrections.
The same P06 → S07 → S09 path now takes 34–62 hours.

The nine skin rows total 480 points, moving B10 from 51.67% to 53.33%.
The other 40 rows total 2,555 points. Overall progress moves from
63.58% to 63.62%, still 64% rounded. S05 and S06 keep their hours
for live permissions, licensed artwork and hardware checks.

### Remote navigation and local Search

[Jump and return](skin-plan.md#jump-and-return-with-a-remote) cut preview
reads from 199 to two on the long Home path. Local Search now skips
membership work, saving about 0.93 ms per first window in the rehearsal.
S06 and S07 retain their estimates. Hardware latency, licensed artwork,
remote bindings and device focus checks remain. Dependencies are unchanged.

### Save and reopen a local stop

[The local round trip](skin-plan.md#save-a-measured-stop) covers a first
stop, a shorter rewatch, a reopened episode and a competing widget save.
S04 moves from 75% to 80% and 4–7 to 3–7 hours. Reusing the Video journal
removes an hour of adapter work in a clean run. Device storage and focus
still need verification. The nine skin items total 465 points, moving
B10 from 51.11% to 51.67% and overall progress from 63.56% to 63.58%.
The S04 route is now 17–32 hours. P06 still controls the 35–62 hour
critical path. Reporting and watched history remain separate.

### Saved pin selection

[Search to saved Video](skin-plan.md#choose-a-saved-pin-from-search)
now lets the viewer pick a matching visible pin once and retain it
through source choice and resume. One membership scan and two replies
reached pin 100. S04 remains 75% pending Kodi integration. S07 still
needs real focus and return checks. No dependency or hour change.

### Local page picker

[Home and Search](skin-plan.md#jump-through-local-titles) now reach
pages 100 and 500 with two and three picker replies respectively. No
offscreen previews or Trakt calls were needed. S04 and S07 already allowed
for direct jumps. Replacing numeric page entry with a compact remote
picker leaves the device work, estimates and dependencies unchanged.

### Saved startup

[Choose a saved start](skin-plan.md#choose-a-saved-start) now connects
a Home or Search recording to the private Video stop, explicit choice,
independent sample and return. Back needs one local list read. S04 moves
from 70% to 75% and 4–8 to 4–7 hours. The adapter still needs device checks.
The skin totals 460 points across nine items, moving from 50.56% to 51.11%.
Overall progress moves from 63.55% to 63.56% (64% rounded). S04 reaches
18–32 hours. P06 still determines the 35–62 hour path through S07 and S09.

### Seek and restart evidence

[Separate a manual seek from a measured landing](#manual-seeks-and-saved-activity).
P03 moves from 60% to 65% after covering paused rewinds, delayed callbacks
and stop before landing. P05 also moves from 60% to 65% after comparing
a saved local position with a separate Trakt pause and completion across
Video, Home and Search. Both use fabricated evidence.
The [long-season comparison](skin-plan.md#reuse-a-validated-episode-list)
reuses validated options through recording while preserving all nine
local series reads. This does not remove any device checks.

Allow one fewer hour at the high end for each item. P03 shortens the
local rehearsal path. P05 shortens the full path to 35–62 hours because
the history branch still reaches P05 later. Overall progress moves from
63.31% to 63.55%, with 156–278 hours remaining. Real callback attribution,
device timing and service permissions remain open.

### Manual seeks and saved activity

The [tagged recorder](../tests/test_native_adapter_evidence.py) accepts
a manual seek notification only for one identified recording. Its target
cannot prove the new position. Wait for delivery and then use the next
independent timer pair as a landing. A second scrub replaces the previous
pending one. Never credit the skipped interval. Stopping before a measured
landing withholds the old pause. A manual seek cannot verify a pending
resume even if the reported position matches.

On [saved Video restart](../tests/test_restart_progress.py), a fixture
can now supply both a verified Trakt pause and an independently confirmed
completion. Require the exact episode ID for the pair. Compare both with
the local record under R9C. A newer completion retires an older pause.
A later rewatch can provide a new position. Keep ambiguous clocks visible
as a choice and recheck the evidence before accepting a landing.

[Home and Search](../tests/test_skin_saved_search.py) use the same comparison
for saved labels. Changing even the older record during the check withdraws
the label. The display cannot initiate playback, authorize a seek or change
the checkpoint. This remains a synchronous rehearsal with fabricated
records. It does not establish Kodi callback attribution or service access.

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

### Compare progress on saved Home cards

A reopened [movie](../tests/test_skin_local_progress.py) or an explicitly
[selected episode](../tests/test_skin_local_episode.py) can show a newer
40-second rewind instead of the 127-second local stop. One list read and
one journal read establish the selection and local evidence. Two local
probes check that the synthetic Trakt activity stays the same. A missing
observation keeps the local suggestion. A changed answer hides the label.

A completed movie can show a later rewatch without restoring its retired
pause. The label neither seeks nor changes the journal. S04 and S07 stay
at 60% pending Kodi rendering and return checks. The mean remains 63.14%
with 152–268 hours left. This optional display adds no dependency to the
saved widget milestone or the 35–62 hour critical path.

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

### Subtitle controls on a saved recording

The [saved movie rehearsal](../tests/test_widget_tagged_restart.py)
resumes, selects one embedded track, pauses, hides subtitles, cancels
a local search and shows subtitles again. It resumes playback and
returns to the saved row once. A stale tag cannot operate a replay.
P04 stays at 55% until device checks verify rendering, synchronization
and callback attribution. The recording fixture measures requests only.

### Saved Video alternatives

[Movies and episodes](../tests/test_widget_discovery.py) can now show
fabricated alternatives in a combined menu. Search defaults off. The
fixture requires review, configuration and explicit enablement. Only
confirmed absence triggers automatic search. A timeout leaves the
decision to the viewer. External choices are display-only. They cannot
issue a provider ticket or start a recording. Scoped and Next menus
stay personal.

Run `python3 -m tools.discovery_performance` for seven samples per case.
These virtual reader times exclude host work and 30 seconds of
simulated deliberation.

| Combined menu | First picker | Total reader time | Searches |
|---|---:|---:|---|
| Personal matches | 100 ms | 100 ms | None |
| Confirmed absence | 800 ms | 800 ms | One automatic |
| Cloud timeout without a match | 510 ms | 510 ms | None |
| 60 personal choices then manual request | 100 ms | 800 ms | One manual |
| Timeout then manual request | 510 ms | 1,210 ms | One manual |

In the last case, the first selectable result arrives at 1,210 ms.
P01 remains at 60% pending device timing and provider review.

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

### Rechecking a long series

The [saved Next journey](../tests/test_widget_tagged_next.py) retains
validated row fields from the first reconciliation. A replacement field
forces full validation. Each new series read still gets its own projection
and independent native reconciliation. The long cases keep three reads,
three native checks and two recordings.

| 5,000 episodes against `cace726` | Revision probes | Full widget checks | Median host CPU | Peak traced MB |
|---|---:|---:|---:|---:|
| New series wrapper per read with optional IDs | 17 | 12 → 3 | 228.88 → 144.14 ms | 3.46 → 3.93 |
| Same wrapper without optional IDs | 15 | 11 → 3 | 179.41 → 137.36 ms | 3.46 → 3.93 |

For each run use a fresh TaggedNextWidgetTests with the long series
fixture or the original two episodes (23.55 → 22.39 ms). For the reused
wrapper add only the 4,998 season-three rows. Run finish and garbage
collection before timing offer and choose together. Alternate old and
new order in CPython 3.12.14 for 32 samples per version using process
CPU time. Trace peak allocations separately. P06 stays at 60% pending
TV measurements, especially the extra 0.46 MB at peak.

### Next from a saved episode

[Saved Video](../tools/widget_local_review.py) now offers a known
successor after the tagged episode ends with verified completion.
The viewer must confirm Next, then choose a fresh authorized local file.
The second recording has its own tag and return route. Neither the first
file nor the old callback establishes the new episode's identity.

The [two-season rehearsal](../tests/test_tagged_series_journey.py)
uses the read-only library with synthetic responses. The successful
path reopens the full series three times. Each pass takes six simulated
GETs for account settings, the season index, both seasons, watched
progress and pauses. Those 18 reads exclude opening the two saved rows.
A truncated season blocks the offer. A history correction during the
picker prevents dispatch, even after approval.

[Dispatch checks](../tests/test_widget_tagged_next.py) retain a withdrawn
grant even when a later view check restores the same value. The startup
deadline includes saved-view and journal checks. A timeout there keeps
the second file out of the recorder.

P06 stays at 60%. The independent episode relationship, callback tag
and series freshness are fixture inputs. Kodi focus and end-to-end
latency remain unmeasured. Hours and dependencies are unchanged.

### Resume a rewatch after completion

Both saved Video recorders can compare a confirmed completion with
a newer verified Trakt pause for the same recording. Older progress
stays suppressed. A tie or missing Trakt time requires a choice.
The completion itself has no offset and remains hidden from Home.

The [tagged movie](../tests/test_widget_tagged_retirement.py) retires
75 seconds, offers a newer 40-second rewind once and verifies landing
with a separate timer sample. Six private reads and six synthetic
activity probes cover the choice and landing without a service call.
Manual subtitles remain selectable. Only a later measured stop saves
55 seconds. The [episode](../tests/test_widget_retirement.py) reopens
at 12 seconds. P05 still needs device and reporting evidence.

### Retire a completed pause

The [saved Video reviewer](../tools/widget_local_review.py) can now
retire a matching local pause after verified completion. In the
[offline rehearsal](../tests/test_widget_tagged_retirement.py), starting
over and observing 840 seconds of a 900-second movie allows a simulated
watched response to retire the earlier 75-second pause. These numbers
describe a fixture. Seeking to 840 seconds or resuming over an unobserved
prefix cannot supply the missing evidence.

A newer rewind survives the older report. A lost response leaves a
pending marker across restart. A confirmed response followed by a failed
local save leaves the pause intact without sending the report again.
At this stage P05 and T06 stood at 60% and 50%. Real callback attribution,
reporting consent and recovery checks still govern the critical path.

### Restart a tagged Video recording

The [restart rehearsal](../tests/test_widget_tagged_restart.py) stops a
900-second movie at 75 seconds. A fresh recorder offers that local pause
for the same account, file, edition and duration. Confirmation alone
does not count as a seek. One independent position and duration reading
must verify the landing. The viewer selects the second of two matching
subtitle tracks, stops at 120 seconds and returns to the moved movie.
No feed reads occur between opening the fresh row and requesting return.

Both recorder paths use the same private checkpoint. A stop saved at
200 seconds by the earlier recorder reopens on the tagged path. A later
rewind to 160 seconds survives a delayed save from the old recorder.
A new episode ID at the same coordinates cannot inherit the old pause.

P04 stays at 55% and P05 at 60%. This covers local restart with
fabricated data. Picture, audio, actual seek behavior and callback
attribution still require Kodi. The critical path and 152–268 hours stand.

### Refresh after a tagged stop

The [saved Video coordinator](../tools/widget_local.py) ties an explicit
local choice to one recording and its originating row. A queued stop
keeps the return pending. Once delivered, the matching tag permits one
fresh lookup. The viewer can return to a moved title without landing on
a neighbour when the title disappears.

The [Continue rehearsal](../tests/test_continue_tagged.py) reopens a
temporary profile with one paused episode and one movie. Discovery,
AV start and sampling add zero feed reads. A reorder costs six simulated
reads on return, including a single pause snapshot. A disconnect before
return costs zero. The rows remain nonplayable.

B04 stays at 70% and P03 at 60%. The recorder supplies its own tag.
Kodi still needs reliable callback attribution and actual focus checks,
so the 62.89% estimate, hours and dependencies stand.

### Time to first sample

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

### Next from a personal source

The [personal source menu](../tests/test_source_next.py) carries a tagged
episode through completion review to an explicit Next offer. Confirming
the episode leaves the recorder idle until the viewer selects a fresh,
authorized local file. A file offered for the prior episode cannot serve
as the next one, even if the viewer never selected it.

P06 remains at 60%. Callback attribution, live series freshness and focus
after cancellation still need device evidence. The 41-item estimate stays
at 62.89% and the reporting path remains 27–47 hours.

### Refresh a saved Home layout

S05 moves from 40% to 50%. The [saved editor](skin-plan.md#reopen-a-saved-home)
can now refresh the catalogue and remove withdrawn pins across restart
without committing pending edits. This brings the optional skin from 42%
to 43% and the 41-item mean from 62.86% to **62.89%**. B10 counts once.
Live visibility changes, permission responses and storage on device remain
unverified. The 3–6 hours for S05 and the critical path are unchanged.

### Personal menu to local recording

The [offline source menu](../tests/test_source_adapter.py) now carries
a viewer's explicit local choice into the tagged recording adapter.
One episode rehearsal selects a track, records measured progress and
finds the original Continue row after reordering. A local-only movie
choice checks a resume landing without reading supplied or Cloud sources.

For the synthetic menu, pass `local_fixture` with the recorder, file and
timer readers. Keep the tag from dispatch. Use `local_adapter` for
callbacks, samples, manual controls and return. Bind a single completion
reviewer before reporting. The existing `local_player` path stays separate.
This change does not activate a Video route or establish that Kodi can
identify the source of a real callback. P01 and P03 remain at 60%,
the upper end of the offline range.

### Saved links across midnight

[Calendar and Continue recovery](progress-workloads.md#recover-across-midnight)
made zero requests during two blocked opens and refreshed both folders
after the wait. B04, B11 and T07 keep their estimates. Device timing,
entitlements and calendar coverage remain open.

### From a recording to Next

P05 moves from 55% to 60%. The [recording journey](../tests/test_native_adapter_evidence.py)
now carries the same viewing evidence from AV start through a verified
landing, pauses and a tagged end. A confirmed synthetic completion can
offer the next episode. A jump over the opening earns no credit for it.
Use one adapter per synthetic profile. Pass `adapter.evidence` as
`played_through` to the same completion reviewer at start and end.
The caller must still keep generation, reporter ownership and correction
checks current through submission and Next. The recording fixture must
identify each callback independently and flag every manual seek.

The 41-item mean moves from **62.74% to 62.86%**, still 63% rounded.
The remaining 4–8 hours for P05 cover device checks, reporter isolation
and correction handling. The account and history dependencies, separate
write approval and critical path remain unchanged.

### Tagged resume and return

The [offline recording adapter](../tests/test_native_adapter_resume.py)
can offer a newer rewind, check the next independent timer pair and
return to the saved movie after stop. Use one adapter per synthetic account. Keep
the preceding tag for a local stop. After AV start, pass the new tag to
`resume` with the fixture start time and fresh activity reader. Confirm
the choice explicitly. Use that tag for one `observe_landing` check.
A mismatch spends the check. A terminal callback, changed profile or
withdrawn row blocks confirmation. Return requires a delivered stop and
a fresh view. The rehearsal issues no seek.
Device landing and reporter verification remain open.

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

### Next on a long show

P06 stays at 60%. A synthetic 5,000-episode Next offer took **49.7 ms**
on this host, down from **60.3 ms** at `ffe2e0c` (about 18% less time).
These are medians of 16 alternating batches per version with three offers
per batch. Use the [long-show fixture](../tests/test_widget_next.py) with
4,998 watched episodes before the completed episode and its proposed
successor. Time `WidgetNextTests.offer` with approval and no correction.
Exclude fixture setup. The regression case instead corrects the first
episode during approval and checks that the second read vetoes Next.

The adapter copies only required fields and present optional evidence.
It builds the completed identity only for matching coordinates. Both
full reads remain. TV latency, rendering and playback remain unmeasured,
so hours and dependencies hold.

### Returning to a saved movie

The [recording adapter](../tests/test_native_adapter_return.py) now uses
one dispatch tag for manual subtitle search and return to a reordered
Video row. Cancelling preserves the position. A delivered stop permits
one lookup, and an older play of the same movie cannot spend it.

In the [packaged Video rehearsal](../tests/test_video_reopen.py), a
refused refresh leaves the saved folder unavailable after cooldown.
Explicit login with a second account cannot reopen the original links.
Returning to the first account restores all 237 rows in order without
another list choice. Both accounts use the same numeric list ID.

P03 stays at the offline ceiling of 60%. P04 stays at 55% until picture,
sound and subtitle timing can be checked. T01 and T03 stay at 80% pending
device confirmation. The estimate remains 62.62% with unchanged paths.

### Saved folders in the optional skin

S04 moves from 45% to 55% after connecting the saved Video reader to
[Home pins](skin-plan.md#open-a-saved-video-folder) offline. B10 rises
from 41% to 42%. The project mean moves from 62.59% to **62.62%**.
Kodi integration and device checks still determine the remaining hours.

### Offline dispatch and picker timing

P03 moves from 55% to 60% because [one recording adapter](../tests/test_native_adapter.py)
now connects dispatch, callback delivery and timer sampling across same-file
replay. That raises the mean from 62.47% to **62.59%**. The remaining
hours and critical paths stand. Real Kodi still needs an independent way
to identify the emitting attempt before playback can proceed.

P01 stays at 60%. The [Video benchmark](../tools/discovery_performance.py)
runs seven samples per case with 20 grants per matching group. A local
match arrives at 4 ms in both menus. The local picker waits 4 ms and the
combined picker waits 100 ms, or 510 ms with a cloud timeout. These are
simulated reader waits. Add the reported median host overhead for modeled
time to picker entry. Device rendering and user choice remain unmeasured.

### Five-hour sprint through #317

[Baseline and changes](progress-workloads.md#five-hour-sprint-through-317)
trace the increase from 60.98% to 62.47% before the redesign.

### Returning to a saved Video list

[Saved movie and episode measurements](progress-workloads.md#returning-to-a-saved-video-list)
cover 10,000 movies and 5,000 aired episodes. Device timing remains open.
