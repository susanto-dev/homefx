# HomeFX progress and dependencies

1 January 2027 · [Backlog](backlog.md#how-to-read-the-backlog)

**63.79% estimated engineering progress across 41 items.**
Verify a saved widget after device restart. Test an authorized local movie and
an aired episode. These checks need no skin or provider account.

| Area | Items | Mean progress | Remaining engineer-hours |
|---|---:|---:|---:|
| [Browsing and personal library](#browsing-and-personal-library) | 11 | 71% | 61–115 including skin |
| [Trakt and account data](#trakt-and-account-data) | 8 | 65% | 25–43 |
| [Real-Debrid](#real-debrid) | 6 | 47% | 22–37 |
| [Sources and playback](#sources-and-playback) | 6 | 54% | 25–42 |
| [Distribution, quality and governance](#distribution-quality-and-governance) | 10 | 72% | 21–40 |
| [Optional skin](#optional-skin) | 9 under B10 | 56% | 36–71 |
| **All work counting B10 once** | **41** | **64%** | **154–277** |

Allow **118–206 hours** outside the skin and **36–71 hours** for the
skin. That is **20–35 eight-hour days** for one engineer.
Includes conditional work and one safeguard pass. Excludes external waits,
maintenance and major rework.

[Critical path](#critical-path) · [Owner decisions](#execution-waves-and-owner-decisions) · [Skin details](#optional-skin) · [Sprint evidence](#sprint-evidence)

## How to read the estimates

- Use 0 for untouched work, 10–30 for investigation or scaffolding,
  35–60 for partial or offline work, 65–85 for integration with gaps,
  90–95 for pending confirmation and 100 for acceptance.
- Round each area mean once. B10 counts once at the unrounded S01–S09 mean.
  Sum skin hours in place of B10. The high end includes a correction and retest.
- **Offline** means simulated behavior. **Built** means implementation or
  automation exists. **Trial** means some device evidence exists for the stated
  scope. **Hold** needs a decision or outside evidence. **Pending** has no
  accepted implementation. Every row has remaining work.
- **After** lists direct predecessors and **Feeds** direct successors.
  A dash means none. Fixtures can run in parallel. Live work needs approval.

## Critical path

[Display estimates](progress-workloads.md#estimate-the-first-home-window-in-display), [saved progress costs](progress-workloads.md#recheck-saved-progress-on-home-and-search), [return recovery](progress-workloads.md#explain-a-failed-video-return) and [paused polls](progress-workloads.md#pause-during-a-subtitle-dialog) have offline evidence. Device and restart work still determine the estimates.

[Remote recovery](remote-recovery.md) saves two replies in Display and Video.
Add each endpoint to its longest incoming path separately for low and high estimates.
Elapsed hours assume independent capacity and immediate approvals, excluding waits.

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

**Search to playback.** B07 feeds S04. S04, P06 and conditional D06
join at S07. S08 runs alongside S07. Both precede S09. Milestones
overlap. T04 ties T02 into T06.

[Result redraws](catalogue-workloads.md#redraw-the-current-result) and
[cut confirmation](playback-events.md#confirm-a-different-cut) keep the
same device gates. Recalculation holds at 63.79% and 34–62 hours.

[Search return](progress-workloads.md#return-from-explicit-trakt-search),
[saved resume](progress-workloads.md#resume-from-a-saved-result) and
[delayed pause delivery](progress-workloads.md#wait-for-a-captured-pause)
reduce offline work or restore continuity. The same device, account
and release checks remain on the critical path.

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

[Display](remote-recovery.md#edit-the-visible-pins) saved nine replies.
[Next](remote-recovery.md#wait-for-duration-at-startup) survived two early polls.

[Earlier validation](progress-workloads.md#validation-through-the-first-roadmap-review)
and [sprint evidence](#sprint-evidence) cover prior runs.
[Pages for #395](https://github.com/susanto-dev/homefx/actions/runs/53116835294)
matched 466 files (63,407,656 bytes). Graph #396 matched 37/37
pins plus another filelock version. Dependabot alerts returned HTTP 403.

Date evidence. Update stages, effort and dependencies together.
Check cycles. Recalculate totals, means and critical paths.
Keep IDs and record [owner decisions](decisions.md).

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
| B10 Home layout | 56% | 36–71 subtotal | S09 | — | **Offline** · Existing Kodi widgets first. Optional original four-tab prototype | Use B02 for the current widget path. See S01–S09 for the separate skin rollout. |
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
| P01 Personal sources | 60% | 4–7 | — | P03 | **Offline** · [Back before disclosure](remote-journeys.md#cancel-before-sharing-a-movie-title) | Time authorized local input. Errors block automatic search. External sources remain gated. |
| P02 Umbrella option | 15% | 3–6 | G02, P03 | — | **Hold** · Route and licence inspection | Only if adopted, verify provenance and a supported movie, episode and cancel path. |
| P03 Native callbacks | 65% | 6–9 | P01, B01 | P02, P04 | **Offline** · [Tagged manual seeks](#seek-and-restart-evidence) and timer reads through replay | Review the Kodi adapter. Verify exact file, cancellation, unrelated callbacks and return focus. |
| P04 Local playback | 55% | 5–9 | P03 | D06, P05 | **Offline** · [Track ownership](subtitle-feasibility.md#bind-the-track-menu), seek and stop | Verify movie and episode picture, audio, subtitle timing, errors and Back. Check S23 airplane mode. |
| P05 Resume and reporting | 70% | 4–7 | P04, B06 | P06 | **Offline** · [Confirmed completion across tabs](#completion-from-search-to-home) and independent timer evidence | Verify one reporter, conflict choice and completion semantics after corrections. Require separate write consent. |
| P06 Next episode | 60% | 3–4 | P05, B04 | S07 | **Offline** · [Named Next](remote-journeys.md#confirm-a-named-successor), [compact local choice](remote-journeys.md#correct-the-next-episode-file) and dispatch checks | Check verified completion, seek-only stop, cancellation and failure before Next. |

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
| S01 Four-tab layout | 70% | 5–10 | — | S04 | **Offline** · Static 1080p XML and [remote model](skin-plan.md#move-between-four-tabs) | Test Kodi rendering, safe areas, navigation and Back. |
| S02 Playlist catalogue | 55% | 3–5 | — | S03, S04, S05 | **Offline** · Synthetic visibility and preview cases | Verify Trakt IDs, permissions, pagination and limits. |
| S03 Row controls | 80% | 2–4 | S02 | S04 | **Offline** · [Filter visible pins](skin-plan.md#limit-home-and-search-work), [edits and return](remote-journeys.md#correct-home-settings) and restart | Verify persistence and isolation on device. |
| S04 Video adapter | 80% | 3–7 | B07, S01, S02, S03 | S05, S06, S07, S08 | **Offline** · [Remote folder return](skin-plan.md#open-one-distant-home-row) and [saved stop and restart](skin-plan.md#save-a-measured-stop) | Verify loading, denial, revocation and Back on Kodi. |
| S05 Discovery and refresh | 55% | 3–6 | S02, S04 | S09 | **Offline** · Saved refresh prunes withdrawals independently of pending edits | Test public URLs, private refresh and revocation with consent. |
| S06 Performance and artwork | 75% | 6–11 | S04 | S09 | **Offline** · [Focused swatches](skin-plan.md#keep-artwork-inside-the-focused-row) and [shared-title preview measurements](skin-plan.md#preview-a-title-shared-by-many-lists) | Measure device latency, requests and memory. Check rights before use. |
| S07 Details and return | 85% | 3–8 | S04, P06, D06 | S09 | **Offline** · [Rich details and page return](skin-plan.md#reach-a-distant-result), confirmed Next and [scoped source choice](skin-plan.md#limit-home-and-search-work) | Test episode choice and focus after batches 2–6. Local checks skip providers. |
| S08 Kodi integration | 0% | 7–12 | S04 | S09 | **Pending** · No installable skin manifest | Supply licensed fonts, windows, settings, accessibility, packaging and a safe switch back. |
| S09 Skin acceptance | 0% | 4–8 | S05, S06, S07, S08, G02, R03, Q04 | B10 | **Pending** · Device and release review outstanding | Verify privacy, disconnect, mixed lists, rollback, rights and capacity before distribution. |

## Sprint evidence

[Next](remote-journeys.md#correct-next) saved 12 scans.

[Page 500](remote-journeys.md#choose-an-episode-on-page-500) saved 21 scans.
[Find](remote-recovery.md#skip-unmatched-titles) saved 24 swatch reads.
[Find](remote-journeys.md#keep-find-across-the-filter-bar) saved eight checks.

[Home return](remote-journeys.md#return-from-home-filters) saved 16 checks.

[Retry](remote-journeys.md#retry-from-a-distant-search-result) saved two scans.

[Find](remote-journeys.md#resume-find-after-search-trakt) avoided retyping
and [saved 40 reads](remote-journeys.md#follow-adjacent-find-results).
[Pin review](remote-journeys.md#remove-a-page-of-pins) saved nine replies.

[Short final groups](remote-journeys.md#correct-a-short-group) halved title checks.

[Episode recovery](remote-journeys.md#recover-an-episode-choice) kept Find
after Stop.

[Return](remote-journeys.md#revisit-a-matching-list) saved 12 replies.

[Apply](remote-journeys.md#correct-home-settings) saved two replies.

[Paired edits](remote-journeys.md#type-between-screen-updates) cut
scans from seven to two.

[Search pins](remote-journeys.md#retain-a-saved-choice) survive redraws.

[Holding Right](remote-journeys.md#stop-at-the-last-home-card) saved
30 previews. Search Next built one panel.

[Up from filters](remote-journeys.md#leave-search-with-up) reaches Search
in one press. Scrubbing interrupts the old position.

[Settings and typing](remote-journeys.md#correct-a-search-with-many-pins)
format 10 of 100 labels and save four scans per correction. Video
retains one extra reference per episode.

[Home, Search and Video](remote-journeys.md#keep-the-selected-title)
used one scan for ten switches, 20% less peak memory on a dense Jump
and 50 fewer identity builds on return.

[Seek recovery](remote-journeys.md#resume-after-a-manual-seek) rejects
stale pauses and Resume after timer failure. Four-row details needed
two previews instead of eight. Verify timing and position on Kodi.

[Video](remote-journeys.md#check-one-home-title) cut reads from 120 to 30.
[Home](progress-workloads.md#refresh-and-open-home) saved 1,323 labels.
[Large lists](remote-journeys.md#revisit-large-lists) saved six scans.
[Trakt lookup](remote-journeys.md#measure-one-search-lookup) kept 14 checks and saved five builds.

- [Video source correction](remote-journeys.md#correct-a-saved-video-source-choice)
  halved group reads. [Track correction](subtitle-feasibility.md#correct-a-subtitle-range)
  saved one reply and two reads.
- [Embedded tracks](subtitle-feasibility.md#narrow-the-embedded-track-menu)
  halved replies in Video and the native adapter. Filtering in place saved two reads.
- [Poster movement](remote-journeys.md#move-focus-across-posters) took
  10 reads instead of 30. Holding Left at the edge saved 50. [Episode menus](remote-journeys.md#check-a-name-before-choosing-an-episode)
  show optional names. [Resume](remote-journeys.md#return-from-a-named-episode)
  kept focus after a track change.
- [Find Next](remote-journeys.md#advance-without-retyping) and
  [Previous](remote-journeys.md#return-to-the-previous-match) reuse one query.
- [Display](remote-journeys.md#limit-home-and-correct-a-source-range)
  kept 12 pins in three replies. [31 screens](remote-journeys.md#review-100-pins) used one summary. A range correction saved three reads.
- [Exact episode entry](remote-journeys.md#choose-a-known-episode-number)
  reached S50E24 in two reads. [Indexed Find](remote-journeys.md#find-across-an-indexed-series) filtered 5,000 episodes once. [Search resume](remote-journeys.md#resume-from-the-open-search-preview)
  used three list reads through landing.
- [Media switching](remote-journeys.md#keep-a-title-when-switching-media)
  kept movie 999 in one action with no repeat Trakt request.
- [Find](remote-journeys.md#find-in-the-active-section) reached page 100 in
  one Home read. [Hints](remote-journeys.md#show-useful-directions) cover
  all 17 focus positions.

- [Filter performance](remote-journeys.md#switch-filters-on-large-results)
  cut order reads from seven to one on 10,000 titles.
- [My List](remote-journeys.md#change-media-inside-my-list) changes filters
  without scanning headers. [Long seasons](remote-journeys.md#choose-from-a-long-season)
  skip a recheck. [Saved Video](remote-journeys.md#find-a-title-in-a-saved-video-season)
  found episode 500 in one confirmation. [Broad matches](remote-journeys.md#find-across-a-long-saved-season) cut matching calls from 2,500 to 500.
- [Early choice](remote-journeys.md#choose-a-saved-source-early) needed
  only the local reader. [Finish checking](progress-workloads.md#finish-the-remaining-personal-checks)
  retained the result. [Next](remote-journeys.md#preserve-next-during-a-subtitle-change)
  survived subtitle changes during a verified pause. Device checks still
  need callback identity, episode freshness and focus.

- [Large Search jumps](remote-journeys.md#reuse-the-result-order-after-a-large-jump)
  cut three scans to one at a cost of about 79 KB between Jump and Find.
- [Correct a range](remote-journeys.md#correct-a-range-without-reopening-search)
  reached page 500 with four replies instead of six.
- [Open-list progress](remote-journeys.md#check-progress-in-the-open-list)
  saved one membership scan. [Saved folders](remote-journeys.md#visit-a-saved-video-folder-from-search)
  retained Find on Back. [Episode 500](remote-journeys.md#choose-an-aired-episode-by-number)
  survived a cache clear.

### Move through long lists and seasons

In an open Movies preview of [2,000 alternating entries](../tests/test_skin_preview_repeat.py),
Find keeps the first and latest match positions for the current query.
Across 11 fresh synthetic runs on Python 3.12, median time for 1,001
Find actions including wrap fell from 97.55 to 7.58 ms. Title reads
including formatting fell from 502,500 to 2,000. Repeating a distant
match 101 times took 0.73 ms versus 13.27 ms. The first distant lookup
alone rose from 0.323 to 0.383 ms with the same 1,020 title reads.

Choosing [episodes 1, 201 and 500](../tests/test_widget_season_selection_cost.py)
in an open season rechecked uniqueness for three selected rows instead
of 1,500 rows. Full ordering and eligibility checks still surround
selection. Median process CPU for three choices over seven paired trials
fell from 176.94 to 138.34 ms. A separate traced pass peaked at 7,891
versus 46,536 bytes. These local measurements exclude Kodi rendering.

### Find a saved list for a shared title

When a Search result belongs to more than ten visible saved pins,
[filter by list name or creator](../tests/test_skin_saved_pin_filter.py)
before choosing a pin. Even one match requires an explicit choice.
Finding the last of 100 mixed lists took one membership scan and one
Video list read. The original card regained focus on Back. With 75
series-only pins, only 25 lists needed membership checks for a movie.
Cancelling after narrowing by creator made no Video request.

For a list known by name but last in the ordering, checking groups
sequentially took 20 replies and ten scans. Filtering and selecting
took two replies and one scan. Across 21 synthetic trials after two
warmups, median chooser CPU time fell from 18.08 to 2.05 ms, excluding
typing and Video reads. A viewer who already knew the position needed
two replies either way.

### Recover a failed season read

A [failed season lookup](../tests/test_widget_season_recovery.py)
on the returned movie page gives one explanation tied to that return.
A transport failure preserved movie focus. Reopening the season
explicitly took three reads and no further page fetch. A rate limit
did not prompt an account check or retry. During refresh, local account
state distinguished waiting from reconnecting or reopening the view.

### Exchange two Home rows

In Settings, select a pin, go to the other row and choose Swap.
Review both labels and their new positions before Apply. Save remains
separate. In the [100-pin rehearsal](../tests/test_skin_order_swap.py),
exchanging the ends of a 99-row visible selection took five dialog
replies instead of seven. With five rows visible, the exchange took
four replies. Both versions read two sets of headers and no title
previews. After reopening, hidden pins and all intervening rows
retained their slots. Counts exclude movement within a prompt.

### Open a season after a saved movie

The [page two rehearsal](../tests/test_widget_returned_show.py) took
four fixture reads to restore the movie with its 75-second stop.
Opening a season of the adjacent show with the same numeric ID took
three more. Selecting episode three, choosing a source and resuming
at its own 143-second stop added no reads. After a stop and cache
clear, seven reads followed the episode from slot one to three while
the parent retained the movie in slot two. The viewer chooses both
the season and an aired episode.

### Pause a saved title for subtitles

A [manual subtitle dialog](../tests/test_skin_completion_subtitles.py)
on a Home movie or Search episode lasted 60 seconds. Three idle polls
read neither timer. After 7,000 measured seconds of play over 7,060
elapsed seconds the rehearsal retired the saved stop and restored the
original card once. Counting paused time or reversing the poll order
left completion unverified.

### My List artwork and saved page return

S06 moves from 70% to 75% because [My List](progress-workloads.md#decorate-a-my-list-preview)
now respects the same focused artwork budget as Home and Search.
The skin mean moves from 55% to 55.56%. Counting the skin once in
41 items moves the project from 63.78% to 63.79%. Switching titles
on a [restored page](progress-workloads.md#change-titles-on-the-restored-page)
still needs a device check. The 34–62 hour path and effort ranges hold.

S01 moves from 65% to 70% for the Settings layout and
[one title command](progress-workloads.md#choose-a-title-across-tabs)
on all three browsing tabs. Skin rises from 54.44% to 55%, the overall
estimate from 63.77% to 63.78%. Device input and rendering remain open.
Hours and dependencies hold.

- [Home](progress-workloads.md#read-settings-and-choose-a-home-title)
  uses 15 profile checks instead of 47 for title 20.
  [Display](progress-workloads.md#review-rows-and-artwork-together) supports [direct pages](progress-workloads.md#jump-within-display) and
  combines rows and [artwork limits](progress-workloads.md#choose-how-much-artwork-to-load).
- [Saved folders](progress-workloads.md#switch-titles-after-a-saved-stop)
  and [page return](progress-workloads.md#reuse-a-restored-video-page)
  avoid a second library read. [Episode return](progress-workloads.md#keep-the-selected-episode-filter)
  retains the filter.
- [Saved Next](progress-workloads.md#reuse-an-episode-index-for-saved-next)
  keeps seven freshness reads. [Personal choices](progress-workloads.md#choose-available-personal-sources)
  can open after one local read. [Compact episodes](progress-workloads.md#choose-from-a-long-show) cap prompts at ten rows.
- [Ordering](progress-workloads.md#reorder-visible-home-rows) preserves hidden slots.
  [Typing](progress-workloads.md#narrow-a-local-title-search), [Search](progress-workloads.md#browse-a-local-query),
  [paging](progress-workloads.md#page-through-a-mixed-list) and
  [movie details](progress-workloads.md#return-to-a-saved-movie-detail)
  reduce scans. [Subtitle ranges](progress-workloads.md#choose-a-native-subtitle-range)
  add two reads.

### Review staged rows and return to one title

[S03 and S06](progress-workloads.md#review-just-the-rows-on-home) each
gain five points for integrated sparse selection through restart and
featured strips across Home, Search and list previews. Skin moves from
480 to 490 points across nine items, or 54.44%. Counting it once moves
the overall estimate from 63.74% to 63.77%. [Continue and native timing](progress-workloads.md#return-to-one-continue-detail)
reduce the work on return and reject interrupted observations. They do
not settle Kodi attribution. Device gates, dependencies and hours hold.

### Local browsing and recording measurements

| Rehearsal | Result |
|---|---|
| [Posters](progress-workloads.md#share-the-focused-poster) | Reuse the focused swatch or omit artwork. |
| [Visible titles](progress-workloads.md#choose-a-visible-title-without-typing) | Two replies reach the last title without typing. |
| [Rewatch](progress-workloads.md#restart-a-recording-from-zero) | Restart from zero after a saved landing. |
| [100 pins](progress-workloads.md#open-one-row-among-100-pins) | Two header reads for one row. |
| [Find and retry](progress-workloads.md#open-a-match-and-retry-one-reader) | Retry one reader and return to the list. |
| [Successor](progress-workloads.md#complete-the-chosen-successor) | Separate second completion and third offer. Home keeps the episode label. |
| [Search](progress-workloads.md#return-from-local-title-details) | Three fewer scans. Page 500 median below 0.12 ms in two host runs. |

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

### Earlier skin and Search estimates

The [first redesign update](validation-history.md#first-redesign-update)
put the skin at 45.56%. The [remote navigation history](validation-history.md#four-tab-remote-navigation)
tracks the move to four tabs and the [artwork rehearsal](validation-history.md#focused-artwork-rehearsal)
records the cost of drawing only the focused row. See the
[original Search flow](validation-history.md#unified-search-and-video-details)
for the scope change and earlier hour estimates.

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
