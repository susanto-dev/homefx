# HomeFX progress and dependencies

30 December 2026 · [Evidence through #315](https://github.com/susanto-dev/homefx/pull/315) · [Backlog and acceptance criteria](backlog.md#how-to-read-the-backlog)

**61% estimated engineering progress across 41 items.** The next device
milestone is one saved Arctic row that survives restart. Native playback
starts with one authorized local movie and one aired episode. Neither
milestone needs the optional HomeFX skin or a provider account.

| Area | Items | Mean progress | Remaining engineer-hours |
|---|---:|---:|---:|
| [Browsing and personal library](#browsing-and-personal-library) | 11 | 67% | 60–106 including skin |
| [Trakt and account data](#trakt-and-account-data) | 8 | 63% | 25–43 |
| [Real-Debrid](#real-debrid) | 6 | 46% | 22–37 |
| [Sources and playback](#sources-and-playback) | 6 | 44% | 26–46 |
| [Distribution, quality and governance](#distribution-quality-and-governance) | 10 | 72% | 21–40 |
| [Optional skin](#optional-skin) | 9 under B10 | 40% | 34–61 |
| **All work counting B10 once** | **41** | **61%** | **154–272** |

Allow **120–211 hours** outside the skin and **34–61 hours** for the
skin. Together that is roughly **19–34 eight-hour days** for one engineer.
This includes conditional experiments and one pass of recurring safeguards.
It excludes waiting for approvals, services, hardware or legal review,
future maintenance and major rework. No release date follows from these figures.

### Returning to a saved Video list

B02 and Q04 still need on-device timing. In ten alternating offline runs
against `d9b0196`, median [focus lookup](../tests/test_list_origin.py) on
10,000 fabricated items fell from 101.6 to 47.3 ms. Peak traced allocations
fell from 2,932,074 to 2,095,494 bytes. The 20-item page took 0.071 ms
versus 0.115 ms. These measurements cover local identity checks after a
refresh, excluding network and rendering.

On 5,000 synthetic aired, unwatched episodes, median [episode focus
lookup](../tests/test_episode_origin.py) fell from 32.2 to 25.6 ms over ten
alternating runs against `33ebf51`. Peak traced allocations fell from
905,048 to 463,168 bytes. Both owner checks still run and every row
must remain eligible for the filter.

## How to read the estimates

- Each percentage estimates progress toward the named acceptance checks.
  Use 0 for untouched work, 10–30 for investigation or disconnected scaffolding,
  35–60 for partial or offline behavior, 65–85 for integrated paths with gaps
  and 90–95 for repeatable checks awaiting final confirmation. Reserve 100 for
  accepted scope. These are planning judgments, independent of test pass rates.
- Average the percentages within each area and round once. B10 uses the mean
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
| Arctic row and timing | Q01 → R02 → R01 → B01 → T01 → T03 → B02 → T07 → Q04 | 19–32 |
| Local movie and episode | Q01 → R02 → R01 → B01 → P03 → P04 | 16–28 |
| Conditional provider trial | Q01 → R02 → R01 → B01 → P03 → P04 → D06 | 21–37 |
| Reporting through Next | Q01 → R02 → R01 → B01 → T01 → T02 → T06 → B06 → P05 → P06 | 28–49 |
| Conditional public access review | Q01 → R02 → R01 → B01 → T01 → T03 → B02 → T07 → Q04 → T08 | 22–38 |
| Full scope including skin | Q01 → R02 → R01 → B01 → T01 → T02 → T06 → B06 → P05 → P06 → S07 → S09 | 36–64 |

**Full-scope constraint.** The account and history branch reaches P05 later
than the local player branch in this model. S07 then waits for P06 and the
provider branch for full coverage. S09 also needs working Kodi windows,
device evidence, rights and rollback. If access remains private or provider
approval is deferred, report those paths as held. The current Arctic path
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

The section links below lead to the detailed tests, prior results and
acceptance criteria. [#301](https://github.com/susanto-dev/homefx/pull/301)
covers stale media progress, [#302](https://github.com/susanto-dev/homefx/pull/302)
covers search cancellation and [#303](https://github.com/susanto-dev/homefx/pull/303)
covers uncertain list changes. [#304](https://github.com/susanto-dev/homefx/pull/304)
checks history records and Home subtitle identity. [#307](https://github.com/susanto-dev/homefx/pull/307)
reduces search allocations. [#308](https://github.com/susanto-dev/homefx/pull/308)
and [#309](https://github.com/susanto-dev/homefx/pull/309) protect recording identity,
resume, Next and personal discovery.
[Pages](https://github.com/susanto-dev/homefx/actions/runs/52657649988)
verified 466 files. There were 112 of 128 retained package slots in use.
The [security run](https://github.com/susanto-dev/homefx/actions/runs/52657650066)
covered 32 tooling dependencies. Private alerts were inaccessible.

On each scope change, update the dated evidence, stage, effort and edges
together. Recalculate the means, both hour totals and longest chains after
checking for missing IDs and cycles. Retain the original IDs and record
owner choices in [decisions](decisions.md).

## Browsing and personal library

[Detailed evidence and acceptance criteria](backlog.md#browsing-and-personal-library)

| Item | Progress | Hours | After | Feeds | Evidence | Remaining check |
|---|---:|---:|---|---|---|---|
| B01 Installation | 85% | 2–3 | R01 | T01, P03, R03 | **Built** · Kodi 21 manifests and separate ZIPs | Install Preview from repository 0.2.0 on a clean profile. Check Development stays separate. |
| B02 Widgets and folders | 80% | 2–4 | T03 | B07, B09, T07, Q04 | **Trial** · Saved list and 100+ movies exercised | Reopen one Arctic row after restart. Verify finder focus, folder handoff and overlapping lists. |
| B03 Shows and episodes | 75% | 3–5 | T05 | B04 | **Built** · Season browsing and cross-season filters | Compare counts, unknown progress and refresh against a known series. |
| B04 Continue Watching | 70% | 3–5 | B03, T04 | P06 | **Built** · Combined movie and episode rows | Verify partial progress, order and season focus separately from Next. |
| B05 Save and remove | 50% | 4–7 | T06 | — | **Offline** · Demo saves and pending list readback | Verify owner, membership and removal consent. Recover a lost reply without replay. |
| B06 Viewing corrections | 50% | 4–7 | T06 | P05 | **Offline** · Saved-row and reporter checks through v2 recovery | Undo one viewing by ID. Prove earlier plays survive and damaged records block reads. |
| B07 Title search | 75% | 2–4 | B02 | B08 | **Built** · Local matching and paging | Cancel keyboard and picker. Restore result focus and check folder actions. |
| B08 Similar movies | 70% | 2–3 | B07 | — | **Built** · Related movie lookup | Check relevance, entitlement and Back on TV. |
| B09 Dates and sorting | 75% | 2–3 | B02 | — | **Built** · UTC filters for missing and upcoming dates | Check inclusive day 30 and missing dates. Keep regional rules open. |
| B10 Home layout | 40% | 34–61 subtotal | S09 | — | **Offline** · Arctic remains primary. Optional four-tab prototype | Use B02 for the current widget path. See S01–S09 for the separate skin rollout. |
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
| T06 Account changes | 45% | 6–10 | T02, T04 | B05, B06 | **Offline** · Single-item requests and restart journals | Review isolated write adapter and obtain consent. Verify uncertain responses by readback before manual retry. |
| T07 Cache and limits | 65% | 4–6 | B02 | Q04 | **Built** · Five-list workload and timing probes | Measure cold and warm reads, memory and rate-limit recovery on hardware. |
| T08 Wider access | 20% | 3–6 | G02, Q04, T02 | — | **Hold** · Private Development access only | Document privacy and terms, obtain production approval and separate owner release decision. |

## Real-Debrid

[Detailed evidence and acceptance criteria](backlog.md#real-debrid)

| Item | Progress | Hours | After | Feeds | Evidence | Remaining check |
|---|---:|---:|---|---|---|---|
| D01 Provider authorization | 45% | 3–5 | D04 | D02, D05 | **Offline** · Grant polling and refresh fixtures | Confirm registration and test denial, pending and expiry after approval. |
| D02 Account and links | 45% | 3–5 | D01 | D05 | **Offline** · Synthetic download and resolution checks | Confirm entitlement and exact authorized link separately from title identity. |
| D03 Private storage | 55% | 3–5 | — | D05 | **Offline** · Process recovery and durable claims | Check Android permissions, crash recovery and account isolation. |
| D04 Provider transport | 55% | 3–5 | — | D01, D05 | **Offline** · Local bounded TLS and form tests | Validate fixed hosts, DNS, redirects and cancellation on device. |
| D05 Session coordination | 50% | 5–8 | D01, D02, D03, D04 | D06 | **Offline** · Session replacement and recovery tests | Verify atomic account binding and reconfirm changed accounts. Block replay on uncertainty. |
| D06 Provider trial | 25% | 5–9 | D05, P04 | S07 | **Hold** · Disconnected account dialogs | Check quotas and revocation. Seek session approval, then separate approval for one authorized handoff. |

## Sources and playback

[Detailed evidence and acceptance criteria](backlog.md#sources-and-playback)

| Item | Progress | Hours | After | Feeds | Evidence | Remaining check |
|---|---:|---:|---|---|---|---|
| P01 Personal sources | 55% | 4–7 | — | P03 | **Offline** · Timed search after confirmed absence or explicit request | Verify authorized local input and measured waits. Errors block automatic search. External sources remain gated. |
| P02 Umbrella option | 15% | 3–6 | G02, P03 | — | **Hold** · Route and licence inspection | Only if adopted, verify provenance and a supported movie, episode and cancel path. |
| P03 Native callbacks | 50% | 6–10 | P01, B01 | P02, P04 | **Offline** · Tagged stop survives a stale Cloud reader | Review the Kodi adapter. Verify exact file, cancellation, unrelated callbacks and return focus. |
| P04 Local playback | 50% | 5–9 | P03 | D06, P05 | **Offline** · Dispatch-bound tracks, resume, stop and Next | Verify movie and episode picture, audio, subtitle timing, errors and Back. Check S23 airplane mode. |
| P05 Resume and reporting | 45% | 5–9 | P04, B06 | P06 | **Offline** · Session ownership and progress comparisons | Verify one reporter, conflict choice and completion semantics after corrections. Require separate write consent. |
| P06 Next episode | 50% | 3–5 | P05, B04 | S07 | **Offline** · Aired successor and reporter checks through selection | Check verified completion, seek-only stop, cancellation and failure before Next. |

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
| S01 Four-tab layout | 60% | 3–5 | — | S04 | **Offline** · Static 1080p XML and focus tests | Verify Kodi rendering, safe areas, remote navigation and Back. |
| S02 Playlist catalogue | 55% | 3–5 | — | S03, S04, S05 | **Offline** · Synthetic visibility and preview cases | Verify Trakt IDs, permissions, pagination and limits. |
| S03 Row controls | 70% | 2–4 | S02 | S04 | **Offline** · Pin, reorder, hide, restore and restart | Check persistence and isolation on actual device storage. |
| S04 Video adapter | 45% | 4–7 | S01, S02, S03 | S05, S06, S07, S08 | **Offline** · Focus and row identity adapter | Connect Kodi folders. Exercise loading, denial and revocation. |
| S05 Discovery and refresh | 40% | 3–6 | S02, S04 | S09 | **Offline** · Creator, visibility and lost search alias checks | Verify public URLs, private refresh and revoked access with consent. |
| S06 Performance and artwork | 30% | 4–7 | S04 | S09 | **Offline** · One header scan per stable window and [shared-title preview measurements](skin-plan.md#preview-a-title-shared-by-many-lists) | Measure hardware latency, requests and memory. Verify asset rights before replacing placeholders. |
| S07 Details and return | 60% | 4–7 | S04, P06, D06 | S09 | **Offline** · Recorder and terminal checks plus [episode revalidation](skin-plan.md#record-a-local-choice) at dispatch | Verify episode choice and focus after playback batches 2–6. Skip provider work for local-only rehearsal. |
| S08 Kodi integration | 0% | 7–12 | S04 | S09 | **Pending** · No installable skin manifest | Supply licensed fonts, windows, settings, accessibility, packaging and a safe switch back. |
| S09 Skin acceptance | 0% | 4–8 | S05, S06, S07, S08, G02, R03, Q04 | B10 | **Pending** · Device and release review outstanding | Verify privacy, disconnect, mixed lists, rollback, rights and capacity before distribution. |
