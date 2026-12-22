# Complete project backlog

## Readiness after PR #83

**Next milestone — one saved Trakt row returns after a full Kodi restart.**
The owner selected and saved a real list and browsed more than 100 movies in
Development Video. The remaining question is whether the installed skin
restores the row and its focus with the same account. Keep the working login,
selections and Arctic Zephyr Reloaded 3.0.3 layout.

| Milestone | Evidence so far | What would close the next check |
|---|---|---|
| One list on TV | Owner confirmed list selection, saving and browsing. The separate Development program passed its own account lifecycle. | A saved row loads in Development Video after restart without setup. Record focus, Back and both load times. |
| Shared titles and search | Merged catalogue features and [offline workloads](catalogue-workloads.md) cover overlap, paging and filtering. | Compare two known lists, open a containing list and return from details without losing position. |
| Watch progress | Read-only movie and episode views have [synthetic workload coverage](progress-workloads.md). | With permission, compare one movie and one show with known progress. Distinguish unavailable history from an empty result. |
| Preview distribution | Publication verified 202 public files for 0.17.32. Synthetic private storage passed on TV in 0.17.4 after earlier failures. | Verify repository installation, update origin and saved demo URLs in a separate profile. Observe automatic update separately. |
| Sources and playback | Fabricated sessions, dispatch and player events run offline. Live playback stays disabled. | Choose a supported, authorized source path and one owner for resume and watch history before live testing. |

### Next checks in order

1. Follow the [short TV check](testing-on-tv.md) on Kodi 21.2. Open one tile,
   go Back, quit Kodi fully and time the row on restart and immediate reopen.
   If it disappears or asks for setup, stop before reconnecting. Keep only
   build identifiers, fixed result categories, focus behavior and timings.
2. After that row works, add a second row. Compare **Shared** with **Only in
   one list**. Try [local filters and containing lists](selected-catalogue.md)
   on a verified build containing those features. For slow loads the optional
   [catalogue timer](catalogue-workloads.md#optional-timing-check-on-the-tv)
   measures a separately confirmed list read. Time skin rendering separately.
3. Check progress only if the account holder chooses to read history. Start
   with one [movie filter](combined-movies.md) and one [show tile](show-dashboard.md).
   History writes, public Trakt access and player integration each require a
   separate decision. [TMDB artwork](tmdb-artwork.md) remains deferred.

### Build and publication evidence

[Merged through #83](https://github.com/susanto-dev/homefx/pull/83) at
`6008df3` with synthetic Preview 0.17.32 and repository 0.2.0. [Publication](https://github.com/susanto-dev/homefx/actions/runs/51111911974)
verified 202 public files (20,171,387 bytes). Validation, CodeQL, security
and configuration checks also passed. The #81 deployment was superseded
and the #82 Pages run was cancelled.

[Development Video](development-video.md) uses a separate profile, manual ZIP
updates and read-only Trakt browsing. Its displayed version stays at 0.1.0.
Match the complete filename and SHA-256 before testing a newer build. The
diagnostic program has a third profile. Its login and restart results apply
only to that program.

[PR #80 publication](https://github.com/susanto-dev/homefx/actions/runs/51101399060)
verified 198 public files for 0.17.31. Earlier verified checkpoints include
[#71](https://github.com/susanto-dev/homefx/actions/runs/50964634442)
with 190 public files for 0.17.29 and
[#74](https://github.com/susanto-dev/homefx/actions/runs/51079266185)
at `88b75a5` with 194 files for 0.17.30.
The [release record](releases.md) retains the earlier 0.17.24 verifier failure
and subsequent scoped checks. See also [tooling maintenance](security.md#december-2026-tooling-maintenance).

**Release capacity.** The 0.17.32 inventory uses 46 of
[56 package records](release-preparation.md#package-limit-and-rollback).
At 0.17.30 it used 44. Changing both add-ons takes two records. The
[full rehearsal](release-preparation.md#rehearse-a-full-preview-offline) on
the 0.17.30 baseline left seven tar members free. Repeat it when site layout
changes and check the actual proposal before release.

## How to read the backlog

The five tables below track **41 distinct items**. Browsing has 11, Trakt 8,
Real-Debrid 6, sources and playback 6, and distribution, quality and governance
10 (3, 4 and 3 respectively). Each row gives the next evidence or decision.
These are unequal scopes, including ongoing safeguards. Counting merged changes
would overstate product completion.

Implemented means code exists. Published means release bytes are hosted.
TV results apply only to the reported journey. Mocked or inactive integrations
cannot be used in Kodi. Public Preview remains synthetic. Development Video
supports read-only Trakt journeys. Public live access, remote writes, direct
TMDB, sources and playback remain separate decisions.

## Recent Development Video changes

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
| B02 | List widgets and folder browsing | Real selection, save and 100+ movies passed. [Catalogue](selected-catalogue.md) adds Shared, Only in one list and containing lists | Verify one skin row after restart. Then check overlap and full-list return paths with two rows |
| B03 | Shows, seasons and episodes | Development Video offers seasons, cross-season filters and a [show dashboard](show-dashboard.md) | Compare live counts, unknown states and next episode. Check season navigation and refresh |
| B04 | Continue, unfinished and next aired | [Combined movies](combined-movies.md), [selected episodes](selected-series.md), per-show and account-wide feeds use read-only progress | Verify ordering and partial progress separately from Next. Playback resume remains deferred |
| B05 | Save movies and browse upcoming titles | Preview saves demo movies locally. Development date views read existing lists. Trakt list adds have offline tests only | Check upcoming titles on saved lists. Decide owned-list consent and how to reconcile uncertain saves |
| B06 | Manual mark watched | Local demo overrides work. Remote history addition is inactive | Decide how to correct a play and distinguish marking unwatched from deleting history |
| B07 | Title search | [Local matching](selected-catalogue.md) filters loaded titles. [Typed Trakt search](title-search.md) sends the query to Trakt | Check both keyboards, cancellation, result focus and paging. Verify folder actions recheck references and end local search |
| B08 | Similar movies | [Related movie lookup](title-discovery.md) shipped in 0.17.19. Results are metadata only | Check relevance, entitlement and return navigation on TV |
| B09 | Release dates and sorting | UTC movie releases and show premieres drive Released, Upcoming, Next 30 days and Date unknown | Check missing dates and the inclusive 30-day boundary. Decide regional release rules separately from source availability |
| B10 | Skin and home layout | Existing skin retained. [Row setup](widgets.md) targets Arctic Zephyr Reloaded 3.0.3 | Check chooser labels, focus and clickable headings. Use a separate list shortcut if needed |
| B11 | Upcoming personal episode calendar | Development Video has a [personal calendar](calendar-widget.md) since 0.17.18 | Check entitlement and coverage. A selected-show intersection cannot establish a complete schedule |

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
| T01 | Device login, refresh, protected token store, HTTPS/session guards | Program authorization, rotation and restart passed on TV. Development identity and redirect confirmed | Verify Video persistence without a new login. Live denial, expiry and interrupted refresh remain unverified |
| T02 | Account connect/cancel/switch/disconnect UI | Program cancellation and disconnect passed. Development Video has independent account controls | Check Video switching and revocation separately under consent. Preserve the working account for widget checks |
| T03 | Personal/liked lists and saved account-bound selections | Owner saved a real list. [Fresh-process tests](testing-on-tv.md#what-the-offline-restart-tests-cover) reject stale links after account replacement | Check saved selection and row restoration in the actual skin |
| T04 | Movie watched and paused reads | Single-list and combined filters require complete snapshots | Check entitlement and filter accuracy. Distinguish a failed read from an unwatched title |
| T05 | Read-only Trakt views | Development Video offers per-show, combined and account-wide feeds | Check calendar coverage and watched progress independently of successful list browsing |
| T06 | Live history/list actions | Single-item list and history requests tested offline. No live action UI | Require explicit consent and outcome checks. Reconcile a lost response before any manual retry |
| T07 | Persistent metadata cache, shared rate limiting and performance | Invocation cache, shared request limits and [optional timing](catalogue-workloads.md#optional-timing-check-on-the-tv) available. Persistent Trakt metadata caching deferred | Compare first and repeat catalogue reads with one-row and two-row display times before choosing cache policy |
| T08 | Wider public Trakt application access | Development access for the owner and invited users only | Review Production registration, approval and current terms before widening access |

## Real-Debrid

[PR #79](https://github.com/susanto-dev/homefx/pull/79) joined the fabricated
provider and playback tests. At `842a65d` a switch before resolution could
send the link under the replacement account. #80 binds resolution to the
confirmed credential generation. All six items below remain offline.


| ID | Item | Status | Remaining work / acceptance |
|---|---|---|---|
| D01 | Open-source device authorization and refresh contracts | Fabricated grant, polling and refresh tested | Register the application and verify pending and denial responses before live use. Keep user credentials private |
| D02 | Account/download/link-resolution contracts | Account and link contracts tested with fabricated responses | Confirm entitlement and support for an explicitly authorized link. Downloads do not establish title identity |
| D03 | Separate private credential store and durable refresh claims | Temporary SQLite tests cover profile reopen, refresh claims and stale account rejection | Verify Android permissions, storage recovery and account isolation |
| D04 | Fixed-host bounded HTTPS/form transport | Injected responses cover forms, interrupted requests and truncated replies | Verify TLS, DNS, redirects and cancellation on a device |
| D05 | Session/login/refresh/read/resolve coordination | Inactive resolution requires the confirmed account generation. [Session tests](../tests/test_playback_journey.py) cover cancellation and disconnect | Check account binding through dispatch. Reconfirm after account change |
| D06 | Real account UI and activation | Account flow and dialog adapter remain disconnected from live menus | Complete D01–D05 first. Resolve quota coordination, disconnect and service revocation |

## Sources and playback

| ID | Item | Status | Remaining work / acceptance |
|---|---|---|---|
| P01 | Authorized source input/discovery | Source decision open. No automatic metadata-to-link matching | Choose an authorized supplied link or a reviewed provider. Confirm rights and title identity |
| P02 | Umbrella handoff experiment | [Pinned route and licence inspection](umbrella-feasibility.md) complete. No adapter enabled | Verify installed provenance and supported interface before any handoff. Test a movie, episode and cancellation |
| P03 | Native playback coordination | [Inactive coordinator](playback-plan.md) tests one dispatch and lost acknowledgement with a recording callback | Review the Kodi adapter and bind dispatch to account and cancellation state |
| P04 | Playback, subtitles, seek/resume, cancellation/errors | [Simulated AV events](playback-events.md) cover start, samples, pause, resume and end | Verify actual picture and sound, subtitles, seek, stop, errors and return navigation with authorized media |
| P05 | Resume and Trakt scrobbling ownership | No live resume or scrobble owner selected | Choose exactly one owner. Test start, pause, stop, completion and manual correction before writes |
| P06 | Next aired episode / offer next aired unwatched | Preview offers a demo choice. Development Next rows show metadata | Verify sequencing only after real playback ends, including cancellation and watched reconciliation |

## Distribution, quality and governance

[PR #76](https://github.com/susanto-dev/homefx/pull/76) added the rehearsal,
[#78](https://github.com/susanto-dev/homefx/pull/78) expanded the count limit
and [#81](https://github.com/susanto-dev/homefx/pull/81) added the offline
upgrade audit. Older tooling rejects inventories after record 48.


| ID | Item | Status | Remaining work / acceptance |
|---|---|---|---|
| R01 | Reproducible manual ZIP and public Pages preview | Pages builds Preview and separate checksum-named Development downloads | Match the verified filename to the installed build before recording TV evidence |
| R02 | Index, packages and checksums | [Capacity checks](release-preparation.md) cover 56 packages and the full configured preview | Recheck count, byte and artifact limits for each proposal. Preserve all published package paths and hashes |
| R03 | Hosting, upgrades and rollback | [Upgrade audit](release-preparation.md#audit-an-upgrade-or-rollback-path-offline) reviews manifests and widget declarations across retained versions | Keep compatible rollback tooling. Test Preview origin, automatic updates and saved URLs on a disposable TV profile |
| Q01 | Python 3.11/3.12, manifests and packaging | Automated checks include [catalogue](catalogue-workloads.md) and [progress](progress-workloads.md) workloads, real package fixtures and restart tests | Keep both Python suites and repeatability checks. Measure device latency separately |
| Q02 | Weekly security/dependency/Action update checks and SHA pins | [Security scans](security.md) and dependency inventory checks run with pinned Actions | Triage advisories and scanner failures. Review changes manually |
| Q03 | Full Kodi add-on checker, pinned linter, package hash lock | Ruff, dependency hash locks and manifest checks in place. Full official checker pending | Review secure offline inputs and repository schema compatibility before claiming a full checker pass |
| Q04 | Device readiness and private reporting | 0.17.4 storage, program lifecycle and real Video list browsing passed within their separate scopes | Collect only sanitized widget results using the [TV checklist](testing-on-tv.md) |
| G01 | Original-code licence | MIT notice retained for original code | Owner to confirm final licence preference |
| G02 | Third-party source/assets and service compliance | [Tool provenance](tooling-licenses.md) documented. TMDB and third-party playback integration deferred | Review source and asset licences, service terms and attribution before reuse or activation |
| G03 | Public repository neutrality and secret hygiene | Public evidence excludes credentials and private watch data | Keep logs, screenshots, tokens and profiles out of issues, source and artifacts. Report fixed outcomes only |

## Historical milestone records

The following entries preserve the evidence, plans and open questions at each
milestone. References to current or next work below apply to that milestone.
Use the tables above for present status.

## Completed: Python target and installation guide

Python 3.11 is the source/runtime target following the official Kodi 21.2 Android
build; CI also checks 3.12. Retained archives keep their historical syntax contract.
The Python-target change did not change runtime files or package bytes.

PR #27 merged as `d3d8658b3e1869de9bad62eb18d4c18ce47636d5` and adds the
[installation guide](install.md), linked from the README and Pages landing page.
The [post-merge publication workflow](https://github.com/susanto-dev/homefx/actions/runs/43404543315)
passed, including deployed-byte verification. A separate hosted check matched all
44 public files; see [publication evidence](releases.md#verified-installation-guide-publication-after-pr-27).
Video 0.17.2, repository 0.2.0 and
retained archives are unchanged. Security and the Development configuration
preflight also passed. The guide explicitly marks installation and skin steps as
unverified on TV; publication does not establish device acceptance.

## Historical milestone: configuration preflight and local-edit repair

PR #24 merged as `32afae7023430492c3b787ca7acae420d4fc2e40`; its validation,
security, CodeQL, publication and Development configuration preflight passed.
At that checkpoint, hosted video 0.17.1 root/indexed ZIPs matched the inventory.
The subsequent 0.17.2 release contains the concurrent demo-state lost-update
correction described above. Public configuration syntax acceptance does not prove
registered identity, actual login/refresh or device readiness.

## Published diagnostic checkpoint: 0.17.3

The TV reports HomeFX 0.17.2, repository 0.2.0, Kodi 21.2 and Python 3.11.7.
Private file permissions failed, SQLite commit/rollback did not run, temporary
cleanup passed and the overall result did not pass. Only version fields were
visible in the supplied readiness result, so SQLite/TLS capability evidence is
still missing. The precise storage failure cause remains unknown.

Version 0.17.3 added scrollable diagnostics and a fixed **Failure stage** label.
Its subsequent TV storage report identified **directory permissions**, with SQLite
not run and cleanup passed. The underlying filesystem cause remains unknown;
see the published 0.17.4 checkpoint below. No path, token or private account data is required.

## Next checkpoint: one real list in Development Video

Real list selection and browsing more than 100 movies passed. Use the
[widget checklist](widget-mvp.md) with the existing login and selections.
The [offline widget benchmark](widget-mvp.md#offline-widget-workload) measures
synthetic requests separately from device acceptance.
Keep the existing functionality and skin. Prioritize selected-list widgets, distinct
progress/next/upcoming views, remote navigation and repository-first installation.
Do not add options or integrations for feature parity, or claim a smaller scope
improves performance without measurements. No additional demo feature is needed
before the [bounded TV checklist](testing-on-tv.md).

| Priority | Backlog scope | Current status / next acceptance |
|---|---|---|
| 1 | B02–B03, T01–T03, T05 | Open a saved list in Development Video and check title and season navigation on the existing account |
| 2 | B02, B10, T03, T07 | Assign one skin row separately; verify focus/Back/return position and selection persistence after restart; measure cold/warm and then multiple-row loading |
| 3 | R02–R03 | Verify repository-first installation and update behavior for public Preview; the experimental video candidate remains deliberate ZIP installation |
| 4 | B04, B11, T04–T05 | Check the published Continue Watching, Next aired and Upcoming rows separately for live content, refresh and navigation |
| Ongoing | Q01–Q02, R01–R03, G02–G03 | Preserve tests, security/manual triage, independent review, privacy and immutable publication |
| Later | Q03, T07 | Official checker secure/offline input; persistent cache only after device measurements justify it |
| Deferred | T06, D01–D06, P01–P06 | Remote writes, Real-Debrid, sources/playback and scrobbling require separate decisions and gates |

Device and registration gates cannot be satisfied by cloud tests. Protected main
remains maintainer-merged after independent review and successful checks.

## External inputs and decisions

The next useful device evidence is the deliberately enabled video-profile list
journey and widget/navigation using the published, verified Development candidate. Completed
Development lifecycle checks need not be repeated. Registered Development values are
owner-confirmed; no app values need to be posted. Real lists/views,
movie release region/type, first playback path, source-provider choice, scrobbling
ownership, final original-code licence and TV acceptance of repository updates/rollback remain open.
Remaining account-lifecycle and read-only device evidence still block public live activation. Playback, movie-region and licence decisions do not require another demo-feature batch; completed independent work does not satisfy the activation gates. Never send secrets,
account exports, watch history or a full Kodi backup.

NBA, a separate Android app and an always-on server are outside scope. A new skin is
a conditional future option, not a required component. See [playback plan](playback-plan.md),
[account gates](account-setup.md), [handoff evidence](umbrella-feasibility.md),
[metadata contracts](metadata-contract.md) and [TV checklist](testing-on-tv.md).

## Published 0.17.4: directory setup and update recovery

The owner reported 0.17.3 stopping at **directory permissions**, SQLite **not run**,
cleanup **passed**, overall **not passed**. The complete storage report is now
visible. The underlying filesystem cause is not established. Version 0.17.4
explicitly sets and strictly verifies permissions on only the probe's fresh
synthetic directory, matching private-store setup, and adds a fixed initial
`Directory check` result. It does not activate accounts or weaken permissions.

The hosted 0.17.3/repository 0.2.0 index and SHA-256/package paths were verified.
No repository format defect was found. Kodi refresh timing, update settings and
manual ZIP origin are separate from publication: use the documented repository
refresh/version-selection steps. Auto-update on the TV remains unverified.
The owner subsequently reported all 0.17.4 synthetic storage checks passed, including
cleanup, with failure stage none. This does not establish live account acceptance. No source-provider, playback, scrobbling or custom-skin expansion is included.

## Published: isolated Development device-test artifact

The owner confirmed the registered Development ID and redirect match GitHub variables.
A separate **HomeFX Development Test** program add-on is prepared for explicit
storage, local status, device authorization, one refresh rotation and disconnect
checks. Its main-only Pages build lists a content-addressed test ZIP in the existing
HomeFX File manager source. The redundant manual artifact workflow is now removed. It does
not add a Kodi repository index entry or activate
HomeFX Preview. See the [bounded test instructions](development-device-test.md).

The test uses its own profile, scoped by public app identity. Tokens never enter CI,
artifacts, logs or public reports. No list/account API reads, remote history/list
writes, playback, Real-Debrid or scrobbling are enabled. A reviewed implementation
and fabricated tests are not real login, TLS, refresh or TV evidence. After those
results, plan the smallest real read-only list/widget integration; do not add more
demo-only features to substitute for that acceptance.

## Verified delivery: install the Development test from HomeFX

PR #32 merged and its post-merge validation/publication passed. The hosted test ZIP
and checksum were verified. The owner installed it directly from **Install from zip
file → HomeFX**, then passed its own permissions, directory, SQLite and cleanup
checks. Local status disconnected was the expected pre-login result. Connecting
failed before any code appeared; the remaining account tests were not run.

## Published 0.17.5: activation-address compatibility and safe diagnostics

The current Trakt documentation names `https://auth.trakt.tv/activate`, which the
earlier parser/dialog rejected. A fabricated response reproduces that bug. The
repair accepts that exact address and the legacy exact address, without broader
URL trust. This fixes a reproduced compatibility bug. The later TV result is a 403 request
rejection before activation-address validation.
The separate test now reports fixed Last stage, Category and Response status on failure;
no response body, code, token or exception text is exposed.

PR #33 merged and post-merge validation, security and publication passed for video
0.17.5. Repository 0.2.0 and all 18 prior archive records/bytes were preserved. The script keeps harness
version 0.1.0 with a new checksum filename. Reinstall it directly from the HomeFX
source after verification; it is not automatically updated. The first bounded retry
is code display followed by cancellation before authorization, or fixed failure
categories if it still fails. No live list, playback or provider scope is added.

## Published 0.17.6: required Trakt request headers (historical repair)

Before the header repair, the Development attempt reported device response validation, request status
rejected, response 403. No code appeared, and the owner stopped. The local limiter
only generates 429, so this rejection came from the HTTP response path; successful
authorization was unverified at that checkpoint.

Current Trakt documentation requires headers missing from earlier OAuth requests.
The candidate adds the request's own public client ID as API key, API version 2 and
an identifying HomeFX user agent; existing API helpers gain the same user agent.
No secret, foreign identity, endpoint change, retry or TLS relaxation is introduced.
The confirmed contract mismatch is not yet a proven diagnosis of the TV's 403.

The release preserved all 19 prior records/archives, including 0.17.5, and kept
repository 0.2.0 unchanged. Its original retry checklist is superseded by the
post-login checks below. No list/playback scope was added.

## Current checkpoint: Development authorization and refresh passed

This records the completed program-test checkpoint. The current product acceptance
is the Development Video list/widget journey described below.

PR #34 merged as `e860684c06551de7fd203096f9e4f0816fe0a531`. Validation,
Security, configuration preflight and Pages publication/deployed-byte checks passed.
Video 0.17.6 and repository 0.2.0 are published; all 19 preceding archive records
were preserved. The owner supplied successful authorization and refresh-rotation
reports from the separately installed program add-on; the refresh made no list/history request.

| Next bounded item | Status | Evidence still needed |
|---|---|---|
| Development login and one refresh | Passed on target TV | Broader failure paths remain separate |
| Restart persistence | Passed on TV after full restart | Local status reported credentials stored |
| Local disconnect and code-dialog cancellation | Passed on TV | Disconnect and post-cancel status disconnected; cancellation reported cancelled |
| Offline failure and recovery | Passed on TV | Kodi remained responsive during request; error dismissed with Back; network restoration allowed code issuance; elapsed time unmeasured |
| Denial/expiry and interrupted-refresh recovery | Automated failure evidence; not live-tested | See testing.md; no destructive real-token test requested |
| Read-only connection/list/widget in the video add-on | Development candidate published; public Preview inactive | Own-profile login/storage, one list and restart acceptance |
| Live performance and skin navigation | Not measured | Cold/warm, multiple rows, focus/Back/return position |

The program is a temporary authentication test, not the intended product interface.
Do not migrate its tokens into the video profile or add more demo features to avoid
these acceptance steps. Follow the [post-login checklist](development-device-test.md#after-successful-authorization-and-refresh).
Writes, playback, Real-Debrid and scrobbling remain outside this milestone.

## Completed in PR #36: joined video entry

The authentication implementation is already shared: the Development ZIP bundles
modules from the video add-on source. The missing adapter joins those modules with
list selection and widget rendering for a future gated Kodi entry point. This batch
adds that adapter and process-interruption recovery regressions with synthetic tokens.
It does not activate the public preview, import program credentials, add a provider,
or change stable demo/widget routes. No repeated successful owner test is required.

Published video 0.17.7 kept repository 0.2.0 unchanged and preserved all 20 prior
archive records. The following candidate resolves Development configuration delivery
with a distinct video ID and immutable checksum-named download; it does not replace
a published package. Existing variables supply only public Development configuration.
A general public connection must not presume Production approval from owner tests.

## Published candidate: one real list in Development Video

The dispatcher and synthetic abrupt-process recovery regression from PR #36 are
complete, merged and independently reviewed. They are reused without duplication.
The published 0.17.8 release adds a distinct, deliberately installed Development video ID,
shared public-configuration validation, candidate-specific widget links and checked
content-addressed delivery on the existing source. The program is not a dependency;
the candidate has a fresh own-profile login. Public Preview and Production stay inactive.

| Item | State |
|---|---|
| Development auth/refresh/restart/disconnect/cancel/offline responsiveness | Owner-confirmed; do not repeat |
| Shared dispatcher and synthetic process interruption | Complete in PR #36 |
| Development video configuration and package delivery | Published and byte-verified after PR #37; ready for deliberate TV installation |
| One real personal/liked list, seasons, saved selection after restart | Selection/save and 100+ movie list opening owner-confirmed; season browsing and restart acceptance pending |
| Existing-skin row, focus/Back, cold/warm and multiple-row loading | Pending actual-device measurements |
| Public/Production connection, writes, playback, Real-Debrid, scrobbling | Inactive; outside milestone |

The [short candidate checklist](development-video.md) needs only deliberate install,
new profile storage check, fresh owner login and private selection of one list. No
keys, secrets, list names, raw logs or profile files should be supplied in chat.

## Publication diagnostics follow-up

The first PR #37 post-deploy byte check failed with a generic request error. Fresh
root-package checks and a verification-only rerun against the original uploaded
artifact passed; no build or deployment was repeated. The initial file/status/cause
was not recorded, so it is not labelled a proven cache, propagation or service bug.

The follow-up adds a verified public relative filename and fixed request category /
bounded HTTP status to failures, plus the filename for byte mismatches. Bodies,
headers, redirects and raw exception text remain private. There are no added retries,
sleeps, relaxed checks or changed add-on archives. No additional feature code is
needed before the existing candidate's first real-list/widget TV test.

## Development delivery cleanup

The separate manual Actions artifact workflow and its transfer instructions are
removed; the normal Pages source supplies both experimental ZIPs. Validation,
Security (including weekly dependency/Action discovery), configuration preflight
and Pages publishing remain required. No release archive or package changes.

Program add-on retirement is deferred until the Development Video real-list/widget
journey is accepted on TV and its own-profile disconnect/recovery is covered. Keep
its completed device evidence, current download, shared implementation and local
disconnect access. No credentials are migrated or deleted by this cleanup. The next
owner action remains the [video checklist](development-video.md#smallest-tv-checklist).

## Current batch and next implementation boundary

PR #39 removed the redundant manual Development artifact workflow. Required
Validation, Security, configuration preflight and Pages publishing remain. The
program add-on and shared builder are retained until the video candidate has device
acceptance and sufficient own-profile disconnect/recovery coverage.

No additional feature code is required before the
[existing six-step video test](development-video.md#smallest-tv-checklist). A concrete
failure from that journey takes priority over broader integrations. If it passes,
the next bounded implementation is one agreed read-only progress row, preceded by
measurement of real widget loading. No completed program test must be repeated just
because this backlog was reconciled. No account details or private lists are needed
in a report; fixed outcomes, navigation observations and timings are sufficient.

## Change-aware CI batch

Implementation selects documentation link/render checks for allowlisted Markdown-only
changes while retaining stable required checks. Code, workflow, dependency and release
changes run full validation; scheduled/manual security scans remain full. Pages uses
the last successful publication as its test-selection baseline and always retains
archive/artifact/deployment verification. See [policy and limits](development.md#change-aware-checks).
No add-on or activation change and no new TV test are required for this batch.

## Source clarity and HomeFX icon candidate

The owner successfully selected/saved a real Development list and opened over 100
movies. Do not relabel this as widget, season, restart or performance acceptance.
The next source layout lists repository + Development Video only; advanced/ holds
manual Preview/program diagnostics. Existing release archives and root aliases are
preserved byte-for-byte, not deleted to shorten the picker.

Original house/TV artwork prepares video 0.17.9; repository 0.2.0 stays unchanged.
The icon is a 512×512 opaque RGB PNG with no third-party logo or new paid asset.
Normal post-merge publication and TV icon/folder navigation remain to be verified.
List loading/pagination is unchanged; measure first/warm loads before tuning it.

## Verified PR #42 and next metadata batch

PR #42 merged as `22b5f8ae87fcdab6bf1c6cdcc85d1e368b58495b`.
Validation, Security, configuration preflight and publication passed, including
[deployed-byte verification](https://github.com/susanto-dev/homefx/actions/runs/43552506209).
Fresh HTTP checks confirmed source/advanced folder access, indexed video 0.17.9 /
repository 0.2.0, and both current root ZIPs matching retained archive bytes.
The source layout and icon remain unverified on TV.

The next candidate adds existing Trakt synopsis/community-rating fields to selected
movie/show list cards and movie details, with no extra requests. Public Preview
remains synthetic; Development Video receives the behavior through its normal
content-addressed package. Artwork-provider registration/terms and Real-Debrid
activation remain separate gates; see [metadata provider decisions](metadata-contract.md#next-metadata-provider-decision).
No new login or repeat of completed lifecycle checks is required solely for this
metadata update. Saved-list restart/widget acceptance and timings remain pending.

## TMDB artwork preparation

The owner selected TMDB and requested bounded caching, but has not registered the
application or accepted its terms. The next candidate supplies an inactive fixed-host
client and private artwork-path cache, with seven-day freshness, one-day negative
cache, thirty-day hard expiry, 1,000-row / 1 MiB database bounds, request coordination
and fabricated workload measurements. Optional TMDB IDs are retained from selected
list metadata; there is no title guessing or additional list request.

See [implementation and remaining gates](tmdb-artwork.md). No current Kodi route
opens this cache or calls TMDB, and no remote image is displayed. Owner registration,
private credential delivery, required attribution, image/texture retention and
cancellable first-load UI remain the next bounded activation work. No further
provider-only infrastructure should be added as a substitute for those decisions.
Current saved-list/widget acceptance remains useful; no completed auth test must
be repeated for this inactive cache batch.

## Current direction: Trakt movie progress, no TMDB wait

The owner deferred TMDB/provider selection and requested the next workable item.
Retain Trakt synopsis/ratings, original placeholder artwork and the current skin.
The inactive TMDB foundation is preserved but no longer blocks other progress.
Real-Debrid still requires its registered device-flow and authorized source-input
checks. No demonstrated skin limitation justifies starting a new skin now.

The [movie-progress candidate](movie-progress.md) adds all/progress, unwatched,
released-unwatched, unfinished-released and upcoming movie views within each saved
list. These reuse existing complete history/paused joins and account-bound refs.
They are not the global Continue Watching feed, next episodes or a personal calendar.
Existing mixed-list/series widgets are unchanged. No playback, remote write or
provider activation is included. Next owner acceptance is one movie view and one
skin row using the existing Development account, not another login/storage test.

## Native Kodi identity candidate

The owner identified installed TMDb Helper 5.4.16. Its official archive was inspected
read-only; no source/assets or credentials were reused. The next candidate exposes
Trakt/TMDB IDs and parent-show identity using Kodi's standard metadata tags. It
adds no HomeFX network requests and does not enable the Helper service or replace
whole-row artwork. See [evidence and acceptance](kodi-metadata.md). Current Trakt
views remain usable, direct TMDB integration deferred, and Real-Debrid/skin work
subject to their existing gates. Helper/skin behavior and performance need TV evidence.

## Selected-show cross-season unwatched candidate

The Development context menu now offers aired, known-unwatched episodes across one
selected show's regular seasons. It reuses the bounded complete series join, keeps
unfinished-first/newest-air-date ordering and retains account/selection guards.
See [scope, request costs and TV acceptance](show-unwatched.md). This advances B03;
it does not complete global Continue Watching, narrative Next aired, playback or
skin-widget acceptance. No new account setup is required. Large-show load times
and the new context-menu path remain unverified on TV.

## Development package cleanup

Remove Preview-only catalogue/state/routes modules from Development ZIPs, retaining
their source, public Preview behavior, synthetic tests and published archives.
Both packages receive isolated complete-runtime import checks. This avoids shipping
unused demo behavior without deleting shared inactive integrations or retiring the
program test add-on before its existing gates. No runtime feature, public package
version, credential or skin change. TV speed benefits are not claimed.

## Current MVP batch: widget picker, local build information and skin guide

This batch joins three implementation tracks into one candidate and one reviewed
release. It keeps the current Python add-on and installed skin; it does not create
a skin or activate public service access.

| Work item | Current status | Evidence still needed |
|---|---|---|
| B02/T03: real personal/liked list selection and folder browsing | Published; owner-reported saved selection and 100+ movie browsing passed | Saved video selection after full restart and actual skin row |
| B02/B10: unified skin-selectable widget folders | Published in 0.17.15 with static menu and selected-list/show choices | Choose terminal folder with Use as widget on TV |
| B03: seasons and all-regular-season aired unwatched | Published; now reachable through published picker without context menus | Correct live statuses, Back and return position |
| T04: selected-list movie progress views | Published; picker reuses stable routes | Actual watched/paused endpoint and filtering on TV |
| Q04: Development build/device information | Published local-only source version/fingerprint and Kodi/skin report | Installed display; no storage/auth test implied |
| B10/Q04: exact-skin setup guide | Source-verified 3.0.3 navigation; published guide | Actual remote labels, focus, heading behavior |
| T07: cold/warm and multiple-row performance | Request limits and invocation cache implemented | TV timings; no speed or cross-row cache claim |
| R01–R03: installation/update | Public Preview repository and experimental Development ZIP paths published | Development remains deliberate ZIP update; not repository auto-update |
| T08: general public live access | Inactive, external approval/configuration gate | Owner/service requirements; do not infer from Development tests |
| B04/B11: episode progress | Per-show Continue Watching / narrative Next aired / Upcoming candidate; global feeds and personal calendar inactive | Per-show TV acceptance; separate global-feed integration |
| B05–B08/T06: remote list/history writes, live search/related UI | Demo/local or inactive contracts | Separate consent, service and UI gates |
| D01–D06/P01–P06: Real-Debrid, sources, playback and scrobbling | Inactive; no playable source catalogue assumed | Registration, authorized source decision, single-owner playback/device checks |
| Artwork | Trakt text/ratings and local placeholders; native Kodi IDs published | Skin/Helper behavior on TV; direct TMDB deferred |

The detailed tables above remain the complete backlog. No completed account test
must be repeated solely for this batch. Start with one selected list and one skin
row using the [MVP acceptance guide](widget-mvp.md), then measure a second row.
A successful synthetic test or source inspection is not a TV pass.

## Test maintenance batch

PR #49 merged as `1ddc26eb15c4ca0e08a94e401c748f17c1049fa4`; post-merge
Validation and publication passed. The publication verifier compared all 133 hosted
files with its uploaded artifact. Preview 0.17.15 and repository 0.2.0 are published;
this does not establish the outstanding widget TV checks above.

Published PR #50 separates shared widget stand-ins from test case modules,
removes redundant per-test verifier package builds using isolated copies, and supports
multiple focused discovery patterns without duplicate execution. Existing regression
cases remain; no obsolete boundary coverage was identified for deletion. Full-suite
and independent review gates remain required. No runtime, archive or version change
is needed; existing installations require no update solely for this cleanup.

## Selected-show progress batch and completion milestones

The [selected-show progress candidate](show-progress.md) adds three distinct terminal
widget folders to the existing show picker. It uses complete bounded series reads,
regular seasons only, and existing account/selection guards. No new endpoint, remote
write, provider, persistent cache or player activation is introduced. The older
all-episodes and aired-unwatched routes remain unchanged.

| Milestone | Status | Completion evidence / remaining work |
|---|---|---|
| Read-only Development library | Real list selection/save and browsing passed; season/progress implementation published or candidate | Season/progress correctness, selected video list after restart |
| Existing-skin widget MVP | Picker and guide published; three per-show progress folders candidate | One real row, remote focus/Back, restart, cold/warm and multiple-row times on TV |
| Usable personal playback add-on | Not complete; provider/player contracts inactive | Choose and verify authorized source path, provider login, real playback, subtitles, seek/resume, next episode and scrobbling ownership |
| Public live release | Not complete; public Preview still synthetic | Service/public registration gates, repository delivery of live build, tested updates and release acceptance |

There is no meaningful percentage complete: synthetic contracts are not device
acceptance or playable source integration. Finish the read-only widget milestone
before claiming the personal playback milestone. Related/search and remote watched
correction remain separate backlog items; artwork provider selection is deferred.
Current authentication evidence is retained and does not need repeating solely for
this batch. No replacement skin is planned.

## Account-wide Continue Watching candidate

[Account-wide Continue Watching](continue-widget.md) adds a single mixed movie/episode
widget independent of saved lists. Its source chooser reads account identity only;
opening the terminal feed explicitly uses the existing bounded paused/detail/watched
join. Known watched entries are excluded, unknown episode watched status is preserved,
and incomplete or failed reads never become an empty successful feed. Details
revalidate current membership. Opaque references use the existing private key and
clear epoch, with no schema migration or saved history.

| Work item | Status | Remaining acceptance |
|---|---|---|
| Account-wide Continue Watching | Published in 0.17.17 | Real mixed-feed correctness, details/Back, restart and load times |
| Per-show Continue / Next / Upcoming | Published in 0.17.16 | Existing TV checklist, no repeat login |
| Global Next aired / personal calendar | Inactive | Separate bounded integration; calendar is not a complete selected-list schedule |
| Playback and public live release | Inactive | Source/provider decisions, device playback/state checks and public service gates |

This advances the read-only widget milestone. It does not complete a playable video
add-on. No new provider registration, credentials, remote writes or skin change is
needed for the candidate. Current account tests remain valid.

## Personal Upcoming calendar candidate

The [personal calendar widget](calendar-widget.md) provides a distinct account-wide
Upcoming row for seven UTC calendar dates starting today. It includes only entries
strictly after now, using the existing complete bounded calendar response. It is
not a selected-list schedule, a watched snapshot or a playable-source catalogue.
Current feed membership is rechecked for details; account/epoch/revision guards and
separate feed-reference domains remain in place. Continue Watching references and
existing selected-list routes are unchanged.

| Work item | Status | Remaining acceptance |
|---|---|---|
| Personal Upcoming calendar | Published in 0.17.18; source contract rechecked | Live entitlement/data, dates, details/Back, skin row and timing |
| Account-wide Continue Watching | Published in 0.17.17 | Mixed-feed correctness and TV behavior |
| Combined Next aired | Added later for selected lists in 0.17.20 | See [selected-list coverage](selected-next-widget.md) |
| Playback / remote writes / public live release | Inactive | Existing source, service, consent and device gates |

The source picker does not fetch calendar entries. The terminal view performs one
calendar read plus account/refresh work when needed, with no list or history reads.
No persistent cache or speed benefit is claimed. No completed login/storage test
needs repeating solely for this candidate.

## Selected-title discovery candidate

PR #53 merged as `51bafd8b2a9608e73c5d181ca9c1f165edca35e3`. Its Validation,
Security, configuration and publication checks passed. On 2026-11-30, fresh HTTPS
reads confirmed video 0.17.18 / repository 0.2.0 in the hosted index, and both current
indexed ZIPs matched the retained archive bytes. This is publication evidence, not
TV acceptance of the calendar or other new widgets.

[Selected-title discovery](title-discovery.md) connects existing bounded Trakt
search and related-movie contracts to Development Video. Long-press a movie/show
in a selected list for title search; movies also offer related movies. Results keep
service relevance order and open metadata details. Account, selection and current
result membership are revalidated; title queries are neither stored nor placed in
Kodi links. Public Preview remains synthetic.

| Work item | Status | Remaining acceptance |
|---|---|---|
| B07 selected-title search | Candidate implemented for movies/shows | Real results, remote context menu, details/Back and timing |
| B08 related movies | Candidate implemented, default ranking | Service entitlement/results and TV navigation |
| Keyboard search | Published in the Development Video ZIP alongside Preview 0.17.24 | See [typed search checks](title-search.md#smallest-tv-check) |
| Selected-list and progress widgets | Published; real list browsing previously passed | Skin row, restart selections, cold/warm and multiple-row measurements |
| Personal calendar | Published in 0.17.18 | Live scope/entitlement, dates and TV behavior |
| Combined Next aired | Added later for selected lists in 0.17.20 | See [selected-list coverage](selected-next-widget.md) |
| Playback, Real-Debrid, writes and public live release | Inactive | Existing source, service, consent and device gates |

No repeat login/storage checks are required solely for this candidate. Keep the
existing account and selections when updating Development Video. No playback,
new artwork source, skin, persistent query cache or remote write is introduced.

## Combined selected-list Next aired candidate

[Next aired across selected lists](selected-next-widget.md) completes the three
separate read-only row choices: Continue Watching, Next aired and Upcoming. It
returns at most one earliest narrative, known aired/unwatched regular episode per
unique show in the current saved lists. Across shows, unfinished entries come
first, then newest air date. It is not every show in Trakt or an automatic player.

| Work item | Status | Remaining acceptance |
|---|---|---|
| Combined selected-list Next aired | Published in 0.17.20 with complete bounded joins | Real selected-show results, widget assignment, Back/restart and cold/warm timing |
| Account-wide Continue Watching | Published in 0.17.17 | Mixed-feed and skin acceptance |
| Personal Upcoming calendar | Published in 0.17.18 | Live scope/entitlement and skin acceptance; not an arbitrary-list schedule |
| Selected-title search / related movies | Published in 0.17.19 | Live results and context-menu navigation |
| Saved-list browsing | Real selection/save and 100+ movies reported working | Video-selection restart and existing-skin row evidence |
| Persistent metadata/history cache | Deferred pending measurements | Correct freshness/privacy policy informed by a demonstrated bottleneck |
| Playback, Real-Debrid, writes and public live release | Inactive | Existing source, service, consent and device gates |

The combined view limits work to 5 selected lists, 10 unique shows, 50 total regular
seasons and 5,000 total episodes. Exceeding a bound fails the whole view and points
to existing per-show folders; it does not silently select a subset. No persistent
history cache, background fetch, new endpoint or completed-test repetition is added.
Existing authentication evidence remains valid. Use the current login and selections.

## Paged title-browsing candidate

[Paged browsing](paged-browsing.md) adds a separate root folder for selected lists
with 20 supported titles per page. Movie-progress context actions retain their
filter, and new search/related actions open paged discovery results. Existing
unpaged widget and detail routes remain valid; no skin settings are edited.

| Work item | Status | Remaining acceptance |
|---|---|---|
| Selected-list folder pagination | Published in 0.17.21 | Real large-list first/last/previous/next pages and Back focus |
| Filtered movie and discovery pagination | Published in 0.17.21 | Filter/order continuity, current detail links and changed-result handling |
| Existing skin widgets | Routes preserved | Existing row behavior, restart and cold/warm/multiple-row timings |
| Persistent data cache / network pagination changes | Deferred | Measured bottleneck, freshness/privacy and completeness design |
| Playback / Real-Debrid / remote writes / public live release | Inactive | Existing source, service, consent and device gates |

Each display page follows a complete bounded read before slicing. This reduces
rendered title count, not necessarily requests, memory use or loading time. Fresh
opens can reread metadata/history; provider edits may change positions. A lost page
fails explicitly, and incomplete network results never become an empty or partial
successful page. There is no stored snapshot or query history. Use existing login
and selections for the small TV check; no repeated account test is required.

## Discovery-result season browsing candidate

[Discovery season browsing](discovery-series.md) connects a show found through
selected-title search to its regular seasons and episode metadata. The discovered
show need not be saved in a selected list. Its identity and current discovery
membership remain distinct from the original search source. Ordinary result clicks
still open metadata; the explicit season context action reads own-account history.

| Work item | Status | Remaining acceptance |
|---|---|---|
| Discovery show to seasons / episodes / details | Candidate implemented | Correct discovered-show identity, watched indicators, filter and Back/focus on TV |
| Detail-route startup failure and cancellation | Candidate repair covers all old/new detail routes | Actual-device behavior; synthetic failure/cancellation tests are not TV evidence |
| Selected-list, progress and discovery rows | Published | Existing skin-row, restart and performance acceptance |
| Playback starting path | Decision pending | Choose tested external handoff or native provider plus authorized source input |
| Real-Debrid, writes, scrobbling and public live release | Inactive | Existing registration, service, source, consent and device gates |

This uses existing read-only endpoints and account storage, with no persistent data
cache, credential transfer or playback. Season enumeration retains the existing
50-regular-season/5,000-episode bounds; a season read checks current membership and
metadata before reading progress. Existing selected-show and widget routes remain.
Completed login/storage checks need not be repeated solely for this update.

## Episode-feed season browsing candidate

[Feed season browsing](feed-series.md) connects episode tiles in Continue Watching,
Next aired and the personal Upcoming calendar to their show's regular seasons and
episode details. Existing primary clicks remain metadata-only. Continue Watching
movies have no season action; calendar source tiles retain unknown watched status.
The explicit season action reads history without changing the source feed's meaning.

| Work item | Status | Remaining acceptance |
|---|---|---|
| Episode feed to seasons / episodes / details | Candidate implemented | Correct source-show identity, watched/progress fields, filter and Back/focus on TV |
| Current source-feed validation | Candidate implemented | Changed pause, Next candidate or calendar membership can invalidate old nested links |
| Existing widget routes and account profile | Preserved | Skin context-menu access, restart and first/repeat loading measurements |
| Playback, Real-Debrid, writes, scrobbling and public live release | Inactive | Existing product, source, service, consent and device gates |

This reuses existing endpoints, private account storage and bounded series joins.
No persistent cache, background fetch, credential transfer or new provider is added.
Completed account/storage checks remain valid; the next TV check concerns browsing
and responsiveness, not another login test.

## Explicit title search in Development Video alongside Preview 0.17.24

[Movie/show search dialogs](title-search.md) allow typed title lookup without a
saved-list source. The explicit Development actions reuse the existing literal
search API and account checks. Results stay in memory for one interaction, with
20 titles per chooser page and basic metadata details. No query is placed in a
plugin URL or persisted as search history.

| Work item | Status | Remaining acceptance |
|---|---|---|
| Typed movie/show search and paged result chooser | Published in Development Video | Keyboard, live relevance/media kind, cancellation and Back/focus on TV |
| Search privacy and account guard | Candidate implemented | Synthetic checks are not service or device privacy evidence |
| Existing directory discovery, seasons and widgets | Preserved | These remain separate from the dialog-only search |
| Playback, Real-Debrid, writes and public live release | Inactive | Existing source, service, consent and device gates |

Blank/cancelled input does not construct the account runtime. Valid search completes
the existing bounded response before displaying results; a 20-title chooser page
is not a claim of reduced network work. No new provider, cache or saved-search
storage is added. Completed login/storage checks need not be repeated for this
candidate. Live search and remote navigation remain unverified.
