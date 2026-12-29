# Real-Debrid and playback

Real-Debrid is part of HomeFX's plan. The preview retains inactive provider storage/transport/session foundations and a
setup information screen; it does not sign in, resolve a real source or start Kodi's
player. Existing widgets and the installed skin remain the browsing surface.

For each batch, preserve Kodi directory routes across skins and use the
[Android-first verification plan](development.md#platform-verification). Test
return focus from an existing Arctic widget and from the add-on directory
independently. Keep the custom skin optional.

## Responsibilities and first live path

| Component | Responsibility | Current evidence |
|---|---|---|
| Trakt | Title identities, personal lists and watch state | Development Video selected-list reads passed on TV; public Preview remains synthetic |
| Source input/provider | Locate a specific source the user is authorized to access | [CocoScrapers 1.0.45 deferred](source-feasibility.md). Start with explicitly selected local media |
| Real-Debrid | Account authorization and resolution of supplied supported links | Original injected contracts tested with fabricated responses |
| Playback coordinator | Keep metadata separate from source, check cancellation/account state and call a player adapter once | Inactive mocked contract |
| Kodi player | Actual audiovisual playback, subtitles and seek/resume | Device validation pending |
| Umbrella adapter option | Optional alternate handoff outside the native path | Pinned source routes/licence inspected; no supported external contract or device pass |

A title ID, air date, paused record or list entry is not evidence of a playable
source. An account download list is not a title catalogue. Do not match a filename
to a title and silently assume identity. Do not silently fall back between providers.

## Implementation batches

The [HomeFX Skin batches](skin-plan.md#parallel-batches) run alongside these
seven batches. S07 uses the same recording player and explicit selection
rules. Changing tabs or focusing a card must never start source discovery.

The [native playback decision](decisions.md#2026-12-25--native-homefx-playback)
sets the direction. These batches group [existing backlog items](backlog.md#sources-and-playback).
The source and subtitle reviews are complete. Continue the offline player
and account work in parallel. Keep discovery and live playback disabled.
The first device milestone is one controlled, authorized local movie and
one aired episode through Kodi. It needs no provider account or external add-on.

| Batch | Work and dependencies | Evidence needed to finish |
|---|---|---|
| 1. Source feasibility · P01, G02 | [Defer CocoScrapers 1.0.45](source-feasibility.md). Continue batch 2 independently. | Reconsider only with verified provenance, licence and terms, an authorized source filter, exact identity and cancellation support. |
| 2. Native Kodi playback · P03, P04 | [Local rehearsal](#offline-local-playback) exercises a recording player with synthetic fixtures. | Review a gated Kodi adapter, confirm the selected file, correlate actual AV start and stop, test cancellation and restore widget focus. |
| 3. Real-Debrid sessions · D01–D06 | Reuse the private store, transport and refresh logic. Check registration, quotas and recovery before any approved device trial. | Verify denial, expiry, restart, disconnect and account replacement. An uncertain resolution must never trigger an automatic retry. |
| 4. Source selection · P01, P03 | The [local picker](#offline-local-playback) and [direct link rehearsal](#offline-evidence-for-the-direct-path) check separate source and title choices. Live Real-Debrid links require batch 3. | Check the exact movie or show and episode, reject ambiguous IDs, handle no results and cancellation, and keep links and credentials out of logs and saved routes. |
| 5. Subtitles · P04 | [Offline manual controls](subtitle-feasibility.md#offline-manual-controls) rehearse track selection and viewer-requested search. Leave credentials in OpenSubtitles.com’s add-on. | Check track identity, visibility, language, delay, cancellation and return focus on TV. Verify privacy before trying search on a provider link. |
| 6. Resume and next episode · P05, P06, T06 | [Offline offers](#resume-and-next-episode-offers) rehearse one resume decision and one explicit next choice. HomeFX owns reporting (R1), follows verified Trakt completion (R8B) and suggests the latest verified position (R9C). | One resume prompt, no duplicate history, no next offer on cancellation and only an aired next episode after confirmed completion. Remote writes require a separate decision. |
| 7. TV acceptance · P04–P06, Q04 | After 2–6, exercise the selected path on Kodi 21.2 with the existing skin. Record skipped integrations separately. | Verify picture, audio, subtitles, seek, stop, errors, restart and return focus for a movie and episode. Recheck saved browsing rows with playback disabled. |

An [optional Umbrella trial](umbrella-feasibility.md#4-bounded-tv-experiment)
can proceed separately. It requires a supported handoff and correlated events
before integration. Never retry an uncertain dispatch through another player.

### Follow-up batches

Apply [R1 through R7](decisions.md#2026-12-29--owner-rulings-r1-through-r7)
and [R8B and R9C](decisions.md#2026-12-29--r8b-and-r9c) to the seven batches above. Rehearse with fixtures and a recording player
first. The following work can proceed independently where indicated.

| Work | Dependencies | Acceptance evidence |
|---|---|---|
| R5 picker and search timing · P01, P03 | Extend batch 4 offline alongside batch 3. External integration depends on batch 1. | Exercise the scenarios below. Measure time to first selectable source separately from full search and count external requests. |
| R4 provider handoff · D01–D06, P03 | Batch 3, then 4, then 2 and 5 on the provider path. Local playback stays independent. | Prove connect, refresh, restart, disconnect and entitlement handling before one authorized resolution. Stop on uncertain response. Verify cancellation, subtitles, resume and return in batch 7. |
| R1 and R3 history · B06, T06, P05 | Extend batch 6 after correlated callbacks in batch 2. | Ignore unrelated playback and duplicate callbacks. Rehearse two plays of one title, remove one by ID and retain watched status. Block changes if another reporter could duplicate them. |
| R8B completion · B04, B06, P05, P06, T06 | Extend batches 2 and 6 with verified session observations and synthetic Trakt replies. | Test below, at and above the documented boundary once verified. Reject seek-only, failed, cancelled or ambiguous outcomes. Preserve corrections and re-read watched state before a Next offer. |
| R9C resume · B04, T04, P05 | Compare local and Trakt activity after account and media checks in batch 6. Recheck on TV in batch 7. | Test newer local and remote positions, deliberate rewind, agreement, unavailable Trakt, newer completion and account replacement. Ask on conflicting clocks or editions. Start over and Cancel must leave remote progress unchanged. |
| R2 list actions · B05, T06 | Independent of playback. Share recovery checks with R3. | Test Watchlist and owned list adds and removals, reject followed lists, cancel confirmation, switch accounts and lose a response. Keep ambiguous outcomes pending until readback. |
| R6 access · T08, G02 | After private TV and account recovery checks. | Document production approval, privacy, terms, installation and upgrade evidence before proposing public access. |
| R7 rights and release identity · G01, G02, R02 | Start the review independently. Hold relicensing until it passes. | Record the review below. Separately test official origin, signed manifest verification, altered packages and rollback. |

### Interrupted account actions

The [reporting rehearsal](../tests/test_reporting_restart.py) reserves a
private marker before passing an observation to the recorder. A lost
acknowledgement blocks further delivery on reopening. Keep a single
reporter per playback session. The marker cannot reconstruct watched
state or reconcile an uncertain outcome by itself.

[List recovery](../tests/test_list_restart.py) distinguishes a movie
from a show with the same numeric ID. Older pending records identify
movies only. Read back membership in the exact Watchlist or owned list
before a separate manual retry. After approval, check membership and
ownership again, including on a direct retry after restart. If the original
action took effect during the prompt, stop and keep the pending record
until explicit readback. These checks use fabricated data only.

The [completion restart rehearsal](../tests/test_completion_restart.py)
places the marker around the simulated Trakt stop response. Capturing
a local sample alone cannot clear uncertainty. Only a confirmed pause
or scrobble for the unchanged account and viewing can clear the marker.
Recheck recovery before offering Next and again through source selection.

In the same private profile, reporting and manual history changes
share a lock when reserving an action. A pending correction blocks a
completion report and Next until the correction is reconciled. A lost
report acknowledgement blocks manual changes even after restarting.
Damaged records require review. Neither path resets the other.

### Completion and resume evidence

At the same synthetic 80% stop, [completion review](../tools/completion_review.py)
treats a simulated scrobble as watched, a pause as resumable and an unknown
reply as pending. [Viewing evidence](../tools/viewing_evidence.py) tracks uninterrupted
normal-speed coverage from zero. A pause and resume before the first timer
reading earn no credit and still require a measured zero. Invalid timing
samples are rejected before checking the recorder file. A tagged seek leaves a gap and pauses
earn no time. This conservative rehearsal cannot credit a previous
session or establish actual playback speed on Kodi. Keep unverified
stops out of history until device evidence is available.

When an edition or duration differs, the [offline review](../tests/test_resume_prompt.py)
offers no default. It shows whether each edition matches, the durations
and verified activity times without exposing edition names. An offset
requires explicit confirmation and must fit both timelines. Never scale
it to the length of another cut. A verified newer completion excludes
the older pause. Start over and Cancel remain available even if no offset
fits. Missing evidence of the stopped edition blocks that comparison.

[Resume choice](../tools/resume_choice.py) compares verified observations
without changing either source. The rehearsal requires matching edition and
duration for a direct suggestion. The [one-shot prompt](../tools/resume_prompt.py)
rechecks the account, file and title and reads fresh activity before
returning an offset. It never calls seek. On TV, verify that a deliberate rewind wins when
newer, that ambiguous positions show no default, and that Cancel leaves
both records intact.

The [local source menu](../tests/test_source_resume_local.py) binds
resume to the original callback handle after AV start. Use a separate
coordinator per profile and a recorder that reports the active file.
An intervening dispatch on another route breaks local continuity.
The rehearsal returns a decision without seeking or changing history.

The [resume handoff](../tools/resume_handoff.py) compares an accepted
choice with the very next recorded sample and a fresh view of the account
and edition. Resuming partway through cannot earn credit for the skipped
interval. Starting over requires a measured zero.

The [completion and Next rehearsal](../tools/completion_next.py) requires
a newly confirmed simulated scrobble on a tagged episode end. A fresh
series read must agree. Recheck sole reporting and manual corrections
through the separate source choice. A pending outcome never opens Next.

### Recovery during confirmation

A dialog may invoke a second recorder on its own thread. Refuse a nested
request for the same private journal before it tries to acquire the SQLite
lock held by its caller. Keep the original reservation through the dialog.
Other profiles and distinct journal files still acquire their own locks.
Other threads and processes still use SQLite arbitration. The [list checks](../tests/test_list_restart.py)
count lock attempts and verify that a pending action remains available for
readback after the original recorder exits.

Create an empty private `.initialized` file once under the SQLite lock.
Keep it so a delayed first caller cannot recreate a missing journal after
an uncertain action. Existing journals retain their locks. Loss of the
entire profile remains outside this check.

[History corrections](../tests/test_history_restart.py) need exclusive
reporting through readback. If another reporter becomes active, preserve
the checkpoint. After restart check which plays remain before clearing it.

[Provider readiness](../tests/test_direct_restart.py) checks the local
resolution journal after the account read and again after consent. Another
request can lose its acknowledgement without changing the grant. Suppress
the prompt or discard its answer, then leave the original outcome unresolved.
Never replay the request to find out whether it worked.

### Offline selection checks

[Timed discovery](../tests/test_source_discovery.py) rechecks the requested
title after the account probe and before invoking each reader, including
a manual search. A skipped search contributes no external call.

[Embedded subtitle selection](../tests/test_native_tracks.py) checks
that the recorder still exposes the same setter. Dynamic descriptors such
as properties cannot establish stable ownership and are rejected before
selection. A replacement before
dispatch cancels the choice. A replacement during dispatch leaves its
outcome uncertain. An unchanged proxy or identical language list cannot
prove track identity. Verify the visible track on the device.

[Next approval](../tests/test_completion_next.py) checks reporting
ownership and pending corrections after the second series read and before
opening the source picker. Rejecting an outdated offer consumes it without
another series read. The final dispatch check still applies.

### Provider handoff rehearsals

Keep one coordinator per profile. [Source selection](../tests/test_source_handoff.py)
checks the original movie or episode during the picker, account read,
confirmation and dispatch. A host ticket also checks the configured cloud
profile even if the next profile has the same generation number. A change
during resolution consumes the ticket without calling the recorder or
trying another source.

The [timed discovery menu](../tools/source_discovery.py) forwards cloud
confirmation and skips all readers while a cloud recording is active.
The [source menu](../tools/source_handoff.py) accepts an optional
[cloud recorder](../tools/cloud_handoff.py) for an existing fabricated
download. A supplied cloud reference takes the same route as a cloud row.
Pin each simulated GET to the same grant without refreshing it. Compare
complete download snapshots around explicit
title and rights confirmation. A new profile must supply a fresh owner
token even if the generation number repeats. No resolution request, new
download or fallback is needed for this playable fixture.

For supported host links the [restart wrapper](../tools/direct_restart.py)
records a pending marker before the simulated resolution request. Use one
private directory for each provider store. An interrupted request can leave
a marker even before dispatch. Release the journal lock before the provider
call so a [competing picker](../tests/test_direct_overlap.py) can see the
pending marker while a reply is outstanding. A view check can process
another selection. Check the journal again after that guard before
allowing the next simulated Cloud read. Require the same attempt
identifier to clear it after a definitive response. Earlier pending records
without an identifier still block submission. Block further submissions after reopening
until the outcome can be established. Neither a new login nor a download
listing proves the result. There is no automatic reset. A lost player
acknowledgement after a known resolution is a separate uncertainty.

### Measuring discovery waits

The [grant checks](../tests/test_source_grants.py) exercise 50 polls of
three groups of 20 sources. The grant tracker classifies each group once
and compares exact fixture strings on later polls. It still checks order,
title, generation and authorization for every row. A changed observation
invalidates the menu even if a subsequent read would restore it.

Each poll validates the original title once. For each source it compares
a fresh identity snapshot with the detached title, including exact key
and value types. Changing even the last unselected row invalidates the
menu. In a local comparison with `3e50fe0`, CPU time per poll fell from
161 to 66 microseconds for movies and 168 to 72 for episodes. These
are medians of seven runs of 500 polls using Python `process_time`,
with 20 local files, 20 supplied host links and 20 Cloud references.
This excludes network, rendering and device latency.

In a local timing sample, a full poll fell from about 302 to 156 microseconds
(median of five runs of 500 calls to `SourceGrants.current` with 20 local
movie files, 20 supplied host links and 20 Cloud references). This measures
only the offline guard. Use the operation count for regression checks and
measure device latency separately.

Run `python3 tools/benchmark_personal_sources.py` with the build
dependencies available. The fixture adds reader durations only, excluding
time spent in the picker. It counts calls to the external reader, not
HTTP requests. These are simulated costs, not TV latency.

| Fixture | First personal match | First selectable choice | Total reader time | External calls |
|---|---:|---:|---:|---|
| Local only | 4 ms | 4 ms | 4 ms | 0 |
| Supplied link only | 6 ms | 6 ms | 6 ms | 0 |
| Cloud only | 90 ms | 90 ms | 90 ms | 0 |
| Full menu, then request alternatives | 4 ms | 100 ms | 800 ms | 1 manual |
| Confirmed absence with external results | None | 800 ms | 800 ms | 1 automatic |
| Cloud timeout, no alternative requested | None | None | 510 ms | 0 |

An explicit source scope reads only that group. An empty or unknown
result never broadens that request. The full menu waits for the other personal readers even when local
media matches early. On TV, measure that delay separately from provider
resolution and playback startup.

### Source selection scenarios

1. Show local media, Enter a link and RD Cloud in Source Selection. Let the
   viewer choose without waiting for an external search. A matching personal
   result or explicit choice must produce zero automatic external requests.
2. Only when every applicable personal check confirms no suitable match may
   an enabled, configured provider search automatically. On timeout, failed
   login or uncertain title identity, explain the problem and preserve the
   manual **Search external sources** action. With discovery disabled, send
   no external requests. Keep CocoScrapers deferred.
3. Verify title, episode, account and authorization for the chosen result.
   A supplied link can refer to an existing cloud item. Its origin alone
   does not decide resolution. A local file or already playable authorized
   URL goes straight to Kodi. For a supported host link or cloud item that
   needs a playable URL, obtain it through RD, then hand it to Kodi once.
   Never silently switch sources, create a cloud download or retain a link.
   Stop on cancellation or uncertain handoff.

### Licence compatibility review

**Pending. MIT remains in force.** Record the exact revision, component,
version, provenance, applicable terms, required notices, evidence, reviewer
and disposition for each check before proposing a licence change.

- Verify copyright and contributor rights for every file to be relicensed.
  Preserve historical MIT packages and notices.
- Compare all direct and transitive Python locks with shipped ZIP contents,
  bundled code, assets and artwork. Separate tooling from redistributed
  dependencies. Check source availability and attribution obligations.
- Check applicable regulations, Kodi distribution requirements, Trakt and
  Real-Debrid terms, and any other integrated service or library conditions.
- Review GPLv3 section 7 compatibility of origin notices, fork identification
  and name/logo policy. Document official repository and add-on IDs, signing
  and verification instructions and an impersonation reporting channel.

Resolve or exclude incompatible material and repeat affected checks. Unknown
rights or unresolved obligations block the change. Obtain qualified advice
where needed. Only after documented clearance may a separate PR update
LICENSE, manifests, notices and packaging for future releases together.

## Verified service contract and open questions

The [official API documentation](https://api.real-debrid.com/) describes a distinct
open-source device flow: obtain a code with `new_credentials=yes`, poll for user-bound
client credentials, then exchange for tokens. Refresh uses the device grant with the
refresh token as `code`. These runtime secrets are private account material, never
shared application secrets bundled in the add-on. Registration is still required.

The documentation does not identify the precise not-yet-authorized credentials-poll
response. The prototype fails closed unless tests inject an explicit pending-response
classifier. A real registration/device experiment must establish that behavior before
supplying any production classifier. The authorization module itself stores nothing. The separate 0.8 provider store is
exercised only by tests; the current Kodi adapter does not create it.

The API documents a 250-request/minute ceiling and 429 responses. The inactive
provider assembly shares a rolling request budget and 429 cooldowns across
invocations in one local profile. Other profiles and devices have separate
budgets. The transport enforces TLS, a fixed API host, byte/time limits, form
encoding, cancellation checks and redacted failures. Device verification is pending;
OS DNS resolution is outside Python socket deadlines.
Mutating resolution requests are not automatically retried after uncertain outcomes.

## Security, terms and costs

Follow the [service terms](https://real-debrid.com/terms): use only authorized content,
keep the account and generated links private, and respect service limits. No live
account tests run in cloud CI or this development environment. Tests fabricate data.

Some operations require Premium. An existing subscription is a service cost, separate
from HomeFX's source licence; no subscription, Remote Traffic or paid option is bought
or enabled here. Verify current pricing in the service's own account/checkout UI before
purchase. No third-party source/assets, new dependency or licence fee was added.

The 0.8 store keeps user-bound client secrets and access/refresh tokens in a separate
protected provider directory when explicitly constructed. Validate its permissions
and recovery on the TV before activation. Do not mix them into Trakt records, Kodi settings,
plugin URLs, logs, source control or backups shared for support. Resolved URLs may
contain bearer-like secrets; keep them in memory and redact representations/errors.
URL syntax checks do not establish DNS safety, redirect policy, content identity or
permission. Network and player adapters must enforce the remaining boundaries.

## Activation sequence and acceptance

For provider-backed playback, apply these checks in addition to the controlled
local playback trial.

1. Review registrations and public client IDs. Never send a client secret or token in
   chat or a PR. Verify device polling, expiry, denial and refresh using the TV.
2. Validate the implemented provider-specific storage, transport and session stack on
   the TV. Automated tests cover interrupted responses, disconnect/account replacement
   and competing refresh attempts; they do not prove Android behavior.
3. Start with an explicitly supplied authorized host link. Confirm title identity
   and source rights before resolution. Keep discovery conditional on batch 1.
4. Wire one Kodi player adapter behind an explicit live-mode gate. A callback accepting
   a URL is not evidence that media played. Verify actual audiovisual start, cancellation,
   failure, subtitles, resume and seek on Android/Google TV.
5. Verify HomeFX is the sole resume and Trakt reporter for its sessions. Test start,
   pause, stop, completion, manual watched correction and the next aired episode policy.
   Existing next-episode preview remains synthetic and does not auto-start media.
6. Enable only the verified route. Live account support, real source availability and
   repository update hosting are separate from publishing a manual synthetic ZIP.

Kodi distinguishes a playback request from available audiovisual playback; see its
[official player callback documentation](https://xbmc.github.io/docs.kodi.tv/master/kodi-dev-kit/group__python___player_c_b.html).
That reference is current development documentation, not a device test of Kodi 21.2.


The inactive [playback event observer](playback-events.md) distinguishes a dispatched
request from AV start, pause/resume and terminal callbacks. It supplies observations
only. R1 assigns reporting to HomeFX for its verified sessions. Before live
reporting, verify the current Trakt completion boundary and test the
resume choices under [R8B and R9C](decisions.md#2026-12-29--r8b-and-r9c). An ended event alone cannot confirm a history update.

The [offline attempt](../tests/test_playback.py) checks cancellation before and
after reading account generation and time. Cancellation during these checks
blocks the next resolver or recording player call. After the recorder accepts
the request, cancellation during the final checks leaves the start uncertain.
The attempt never retries. The [event observer](../tests/test_playback_events.py)
also checks for cancellation during these reads before accepting a callback or
returning a snapshot, clearing any previously sampled progress on cancellation.

The explicit [service assembly](service-runtime.md) and
[account interaction](provider-account-flow.md) now compose the Real-Debrid foundation
with shared local request limits and injected dialogs. They do not enable the Kodi
account menu, establish entitlement or select a playback/source strategy.

## Next bounded Real-Debrid milestone

The owner has requested revisiting native Real-Debrid integration. Reuse the existing
provider auth/storage/session/transport stack; do not add another permanent program
add-on or copy Trakt credentials. First validate the current registered open-source
client/device-flow contract, especially pending responses, and prepare an explicitly
gated Development Video account test (connect, refresh, restart, disconnect). No
live route is enabled by the metadata-display batch.

Owner input before activation: confirm an application identity registered for this
use and permission for a bounded device login test. Before Real-Debrid resolution,
choose a supplied authorized supported host link or a separately reviewed source
provider. A title ID/list entry is not sufficient source input. No real credentials
or links should be sent to chat or CI. Existing Premium costs are separate; no
purchase or paid feature is enabled. The official API endpoint returned HTTP 403
from the development environment during the latest documentation recheck, so its
current behavior was not reconfirmed and earlier contract evidence is not a live
service pass.

## Offline account recovery checks

Run `python3 tools/run_tests.py --pattern test_debrid_readiness.py` with the
[development dependencies](development.md). The tests reopen temporary stores
through the inactive provider assembly. Device prompts, grants, account reads
and two pages of downloads use simulated controls and in-memory HTTP responses.
No provider account or network access is required.

| Boundary | Result checked offline |
|---|---|
| Decline replacement or disconnect | The original grant stays in place without a new request. |
| Accept replacement, then cancel during token exchange | The old grant is already removed. The late grant is discarded. |
| Another login completes during disconnect confirmation | The stale confirmation cannot disconnect the new account. Resolution under the original generation opens no connection. |
| Download count changes on page two | The read fails. A separate complete read can return all 101 entries. |
| Local budget blocks refresh | The original grant survives and the old generation is invalidated. A later explicit account read can refresh once. |
| Token endpoint returns 429 or an incomplete response | The exchange was attempted. The next invocation requires authorization and never replays that refresh. |
| Process exits after sending a refresh | Other invocations see the pending claim until it expires. Recovery requires a new login. |

Only the local transport can mark a token request as blocked before opening a
connection. The session releases the refresh claim through the existing storage
transaction using the original credentials, tokens and expiry. That transaction
checks ownership, generation and deadline. A replacement, disconnect or expired
claim prevents restoration. A consumed claim cannot be reused. No timer or retry
is scheduled. The next explicit read still checks the shared request budget.

The [session tests](../tests/test_debrid_session.py) check that local status
still belongs to the same ready grant after reading the clock. Starting a
refresh can invalidate the status even before the generation changes.
Cancelling a replacement during the check leaves the original account
disconnected and suppresses the stale replacement prompt.

The tests also simulate another login winning the store lock during 401
cleanup. The replacement stays signed in. A stale read reports a session
change and a submitted resolution reports an uncertain outcome. Neither
request is retried.

The tests leave the device registration, pending-response classification,
provider entitlement and Android storage checks above open.

## Offline local playback

Run `python3 tools/run_tests.py --pattern 'test_native*.py'` for all local
playback scenarios. Start with the
[movie and episode scenarios](../tests/test_native_playback.py). The
[rehearsal](../tools/native_playback.py) pairs a confirmed identity with a
synthetic filename under `/homefx-rehearsal/`. The recorder never opens a
file. A cancelled, expired or mismatched selection consumes the attempt.
Cancellation during the final account check blocks the recorder call.
If cancellation arrives during the check after that call, the outcome
is uncertain and the recorder never retries.
Even if AV start arrives before the player call loses its acknowledgement,
a second dispatch is blocked.

The [selection and callback tests](../tests/test_native_journey.py) exercise
a picker that exposes numbered format labels and requires an explicit choice.
The harness supplies authorization and identity for synthetic candidates.
These fields cannot prove real source rights. A second session replacing
the account during selection blocks the new dispatch and clears the prior
attempt’s progress on its next event. The temporary account tests this guard
without making a provider account a prerequisite for local playback.

An optional `playing_file` check simulates Kodi’s `getPlayingFile()` with
a recording player. When enabled, AV start, samples, pause, resume and end
require an exact match with the chosen synthetic file. The
[control checks](../tests/test_native_file_controls.py) also verify the
file before opening subtitle search and after track or resume prompts.
A mismatch or failed check blocks further controls, bookmarks and next
offers for that attempt, even if the original path returns. Only a tagged
stop or error can then release the recorder. Matching paths cannot prove
callback identity or distinguish two plays of the same file.

The [callback bridge](../tools/native_callbacks.py) receives an attempt ID,
account generation and sequence. A late movie end cannot finish a new
episode. The [viewer controls](../tools/native_controls.py) stay bound to
the selection that opened them. In the [manual subtitle journey](../tests/test_native_journey.py),
the simulated dialog pauses a movie and resumes at the same position on
cancellation. The viewer then selects a local track without restarting
playback. An account switch during an episode's track choice prevents the
setter call. No Kodi dialog, service call or download runs in these tests.

The [recording session](../tools/native_session.py) assigns a fresh attempt
ID for each choice. The recorder binds an event to its originating selection
and assigns its sequence when captured, before delivery. Each local
selection or direct observer accepts [one capture handle](../tools/native_capture.py).
A second handle could restart the sequence and make a valid stop look
stale. Retiring an unused handle after a rejection also prevents rebinding. The
[same-file replay tests](../tests/test_native_session_journey.py) exercise
an AV start inside a player call that loses its acknowledgement. A tagged
stop allows another explicit choice of the same movie. A delayed end still
belongs to the first attempt. Only an accepted stop, end or error releases
an issued attempt. Losing ownership before a stop arrives suppresses the
bookmark and blocks another dispatch. This coordination covers one
in-memory session with a recorder that knows which call emitted the event.

Capturing a tagged stop, end or error immediately blocks local subtitle
controls, local resume and [direct track choices](../tests/test_direct_pending_tracks.py).
A pending event can cancel a choice in the picker. If the setter has
already run, the outcome is uncertain. Capture alone never changes the
observed playback state or frees the recorder. Delivery still follows
the original sequence rules, even if the event arrives late.

[Kodi 21.2 player callbacks](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/xbmc/interfaces/legacy/Player.h)
for AV start, pause, resume, end, stop and error carry no attempt IDs.
A real adapter still needs evidence that each callback belongs to its
selection. Never assign an ambiguous callback to the latest selection.
TV focus, subtitle behavior and playback remain unverified.

### Return to a selected list

The [saved movie rehearsal](../tests/test_native_widget_return.py) pairs the
trusted Development Video list reference with its matching unfiltered result.
The same recording session handles a full widget or one directory page.
The movie requires a separate authorized fixture and an explicit source
choice. A show cannot supply an episode implicitly.

After a correlated terminal event, supply a fresh result from the same
route. The session suggests a title index once. It checks the original
and refreshed profile guards and matches the opaque title reference and
movie identity after a reorder. A missing movie, different page or loss
of access leaves focus unset. The harness never fetches another page to
find a match. As with Continue, these checks cannot lock both stores.

Run `python3 -m tools.benchmark_widget_startup` to compare opening and
reopening the same saved list through two synthetic Video routes. Each
invocation uses a fresh runtime. The full widget submits 101 titles and
the first browse page submits 20 plus a continuation. Both read five
simulated GETs including two item pages for complete validation. Timing
ends at directory completion. A separate pass traces incremental Python
allocations. Neither pass measures profile setup, process startup,
network latency or rendering on the Android TV.

### Return to a selected episode

The [episode rehearsal](../tests/test_native_episode_return.py) uses the
same recorder after an explicit episode choice. Pair the trusted list
and show references, season and filter with their own guarded result.
After a correlated stop, match the show, season, episode number and
Trakt episode ID in a fresh result from that route. An unfinished title
can change position as progress changes. A completed title that leaves
Aired unwatched has no return target. Never switch to All or focus a
neighbour automatically. This does not write history or move Kodi focus.

Run `python3 -m tools.benchmark_episode_startup` for a separate measurement
of two simulated seasons with 24 episodes each. The saved show and season
links reopen with updated watch history. Each season index uses ten GETs
and each episode directory uses eight, including five membership and two
history checks per directory. After a synthetic disconnect both links
must yield no rows and no requests. Measure incremental Python allocation
peaks separately from timing. Exclude parent widget setup, process startup,
real network and TV rendering from these figures.

### Personal sources from a saved Video row

The [offline Video adapter](../tools/widget_source.py) accepts an explicit
movie or episode from the two routes above without a skin dependency.
A directory open never triggers discovery. A separate request can limit
the search to one personal group or combine Local, Supplied and Cloud.
The [fixture tests](../tests/test_widget_discovery.py) inject waits of
3, 7 and 90 ns. A supplied-only menu waits 7 ns and the combined menu
waits 100 ns before selection. These are synthetic costs, excluding
viewer deliberation and any actual TV or service latency.

A stop or error captured during the last access check vetoes the
recording even before event delivery. Local, supplied, Cloud and host
fixtures share the same [capture guard](../tools/native_capture.py).
Only the in-memory append runs under the capture lock. A lost start
acknowledgment never authorizes replay or a second resolution. Real Kodi
callback attribution still requires separate device evidence.

An authorized local fixture or directly playable fabricated link can
reach the recorder. An [existing Cloud download](#existing-cloud-download-from-video)
requires a separate confirmation. Failed reads stay unknown. Host and
cloud choices cannot fall through to another source. The reader, picker and recorder
boundaries check the saved selection and mutable grants. The harness
must use pure synchronous owner and cancellation probes. Preserve the
callback handle from dispatch and supply fresh rows after terminal
delivery. A new choice supersedes an unclaimed return.

### Existing Cloud download from Video

Select an existing fabricated download from Cloud or supply its explicit
reference. Both routes use the [same rehearsal](../tests/test_widget_cloud.py).
The fixture must bind the original Video selection, a private resolution
journal and a recording player. A pending resolution blocks access. A local
selection needs no provider read.

Check the synthetic account and the complete downloads listing. Ask the
viewer to confirm the title and their right to use that specific item.
Keep filenames and URLs out of the prompt. Check permission through the
second traversal and require the same download before recording. Release
the return target only after delivery of the matching terminal callback.

This path only exercises an already playable fixture. It cannot create
a download, resolve a host link, refresh credentials or try another source.
Before a device trial, verify the provider session and playback callback
identity separately.

### Supplied host link from Video

For a supported synthetic host link, selecting the row starts a
[read-only account check](../tools/direct_restart.py). Even if the grant
enters its refresh window during the check, the saved picker cannot
renew it. Confirm authorization, title and host support. Keep the opaque
ticket with the original selection. Confirmation alone does not resolve
the link.

A separate explicit action spends that ticket once. Recheck the saved
view, account, provider owner and source grant through simulated resolution
and dispatch. The recorder retains only title metadata. Use the original
callback handle to return after termination. A new menu supersedes the
previous ticket.

The [restart checks](../tests/test_widget_host_restart.py) interrupt the
fabricated response. The private journal keeps the outcome uncertain
across a restart. Never repeat the submission or fall back to a different
source. The fixture uses memory-only HTTP and cannot establish device
playback or real service readiness.

### Local Video controls after AV start

The [resume rehearsal](../tools/widget_resume.py) uses the saved movie
or selected episode and the original local callback handle. The trusted
fixture supplies the same synthetic account and generation as the guarded
view. Recheck the exact title, file, edition and observation time. Local
progress requires a measured stop on the preceding recording. The prompt
only records a decision. A separate position sample is required to
verify the landing.

[Manual subtitles](../tools/widget_subtitles.py) use synthetic embedded
streams. The recorder retains the chosen index only after checking the
original view, stream order and file again. Search opens a separate
zero-argument fixture dialog only on request. A captured stop vetoes
controls before delivery. For both local and provider recordings, serialize
the final index append with callback capture. If a terminal callback wins
after the last view check, leave the selection empty. Never retry a choice
when the outcome is uncertain. Keep view checks outside the capture lock.
The dialogs share a reservation with the source
menu and return lookup. Starting a manual subtitle interaction closes
the startup resume window. These controls cannot seek, call a subtitle
service or activate Kodi playback.

### Reopen a local recording after restart

In a disposable synthetic profile, [save](../tools/local_restart.py) one
partial sample from a tagged local stop before returning focus. A newer
stop can replace it. Store only account namespace, generation, target
digest, timestamp, position, duration and checksum. The checksum detects
accidental damage but cannot authenticate a file.

[After restart](../tests/test_widget_local_restart.py), reselect the
authorized local fixture. Only the first local attempt may consult the
checkpoint. Match profile, generation, title, episode ID if applicable,
file, edition and duration. Suppress stale prompts on a new stop, account
or file change, even offline. Never mix in a prior in-memory position
or take positions from the media reader.

For [R9C](../tests/test_widget_restart_comparison.py), an optional local
probe supplies verified synthetic Trakt activity for this profile and
title without service calls. Omit it offline. Explicit absence allows a
local offer. Reject malformed or changing evidence. Use the latest verified
activity, including rewinds and completions. Ask if clocks conflict.
Recheck available evidence before display, after the prompt and at the
independent landing sample. A position never authorizes access or a seek.
Verify restart, storage isolation and landing separately on device.

When reporting the terminal event in the rehearsal, pass the same private
checkpoint to [WidgetCompletion](../tools/widget_completion.py) with the
verified edition and UTC activity time. Only a newer confirmed watched
result can retire a matching pause. Keep the completion time without an
offset so a late save cannot restore an older position. A percentage,
end callback, uncertain response or different edition cannot clear it.
Check `local_retired` separately before trusting the next reopen. False
means retirement was unconfirmed, including when storage failed. Do not
retry the report. The Next choice is independent of this local result.

### Manual tracks on supplied media and Cloud

After AV start, a directly playable supplied fixture or an existing Cloud
download can offer embedded tracks through the same picker. Only the
original recorder can accept the index. Recheck the saved selection,
file, session and rights across the dialog. A changed stream list or
captured terminal event cancels selection. Cloud checks use local state
without repeating provider reads. Subtitle search stays local. A host
resolution ticket alone has no playing file and cannot offer tracks.

[Provider scenarios](../tests/test_widget_provider_tracks.py) exercise
these boundaries with fabricated streams and a recording player.

### Resume on supplied media and Cloud

After a tagged AV start, [Video resume](../tools/widget_resume.py) can
offer a verified synthetic Trakt position on the original supplied media
or Cloud recording. The same opaque file key can occur on both routes.
Require the route, account, generation, title and file to match before
showing a position. Never transfer a local bookmark to either route.
A host ticket alone cannot supply playback evidence.

Recheck the saved row, owner and file through the prompt and again for
the next independent position sample. A stop or change of rights vetoes
the decision. [Resume scenarios](../tests/test_widget_provider_resume.py)
use a recording player. No seek, provider lookup or progress write follows
from accepting the suggestion.

### Account actions from saved Video rows

A [saved selection](../tools/widget_target.py) shares the source recorder's
dialog lock. Use its original synthetic account and generation. Recheck
the saved view before and after each interaction. If access changes,
reopen the selection. A display name or saved URL grants no edit rights.

- [List changes](../tools/widget_lists.py) accept a movie or whole show
  selected from a full or paged directory. Choose Watchlist or a separately verified owned
  list. Check membership again after confirmation. An episode cannot stand
  in for its show. A show cannot start a recording or change history.
- [Viewing corrections](../tools/widget_history.py) accept a movie or a
  specific episode. Check exclusive reporting before showing a viewing
  and again before recording the decision. Removing one viewing can leave
  the title watched.

Use the same private restart journals as the Home rehearsal. Check the
checksum on new pending list records before reading membership. If a
field changes accidentally, preserve the damaged record and block both
readback and retry. Older v1 and v2 records lack this check. A checksum
cannot authenticate a journal supplied by someone else.

After an uncertain result, check the exact selection by readback only. A retry
requires separate consent and fresh evidence. For a viewing removal,
reconstruct the original set of plays, confirm the exact viewing and
read the set again after the dialog. A changed set blocks resubmission.
Never retry a lost Mark watched response because a second mark could add
another viewing. These synthetic dialogs make no Trakt calls and add no
skin requirement to Video.

### Completion from a saved Video row

Use one [reviewer](../tools/widget_completion.py) and callback handle
for AV start and the terminal event. Review both before returning focus.
Require independent played time and unchanged history. After the final
view check, a newer callback blocks submission. Release a reservation
only when the recorder provably received nothing or confirmed the result.
A simulated pause preserves resume eligibility. A lost reply with a
[private checkpoint](../tests/test_widget_reporting_restart.py) blocks
another submission even after restarting the recorder. Bind the checkpoint
to the same synthetic account and generation. No real history is written.

Only a confirmed synthetic scrobble on a tagged episode end can lead to
a [Next prompt](../tools/widget_next.py). Supply a known successor and
complete series evidence. A filtered widget can omit watched episodes.
Check both Trakt episode IDs, watched state and air dates again after
acceptance. If that read invalidates the series revision used for the
prompt, keep the confirmed completion and withdraw Next. Matching episode
IDs in the replacement snapshot cannot restore the approval. Approval
alone never opens the source menu.

For a [separate local choice](../tests/test_widget_next_choice.py), select
the exact successor from the same saved list, show and filter. A season
change is allowed. Spend the approval once, even on Back. Check the
original profile and history before offering authorized local fixtures.
Read the full series again after a valid choice. A different episode ID,
new watched state or lost access stops the handoff. Only a fresh recording
can receive the successor's callbacks. A veto inside the recorder returns
`start_uncertain` and blocks replay even if the fixture recorded nothing.
No autoplay or external fallback.

### Return to Continue

The [offline return journey](../tests/test_native_return_journey.py) starts
with a read-only Continue row and a separate authorized fixture. Shutdown
or an account switch during the initial view check prevents the source
picker from opening. After an explicit choice, the recorder checks the
view twice during setup and verifies the startup deadline after each
pass. A revoked view, expired deadline or lost account blocks dispatch.

After a tagged stop, the harness supplies fresh Continue rows. The session
can suggest the original item's new index if a more recent pause moved it.
A missing episode or the same movie in another profile yields no target.
The [return checks](../tests/test_native_return.py) revalidate both views,
account ownership and row order without extra feed requests. Clearing
widget preferences during the first ownership check cancels the return
even if the rows look unchanged. Account state and widget preferences
live in separate stores, so a concurrent change during or after the
last check can still invalidate the position.

Widget rows remain nonplayable. Actual focus restoration in the installed
Kodi skin still needs a TV check.

### Resume and next episode offers

The [offline position sampler](../tools/native_sampling.py) keeps the
original callback handle and requires the selected-file check. It reads
`getTime()` and `getTotalTime()` on the recorder while playing or paused.
A notification captured between reads invalidates the pair. Sampling
also waits for the latest captured sequence to be accepted. A rejected
or lost event can therefore block sampling until a later accepted event
on the same attempt. A duration
of zero or `None` clears the previous duration and prevents a resume offer.
Separate reads cannot detect a silent change and return to the same path.
The harness chooses when to sample. No timer or Kodi player is installed.

The [offline journey](../tests/test_native_journey.py) samples an episode at
30 of 120 seconds, receives a tagged stop and explicitly selects the same
fixture again. The [resume transfer](../tools/native_resume.py) reads the
stopped selection's last partial sample with a known duration. While
checking the stopped selection, the recorder blocks nested prompts on
the new selection so an older position cannot take over. Transfer requires
distinct attempt IDs and a matching title, file and account generation.
Keep both selections in the same profile. Generation numbers alone cannot
identify a profile.

After the second AV start, a delayed sample tagged with the first attempt
cannot change the offer. For the current attempt, capturing a valid
sample, pause or resume notification closes the resume window before
delivery. A manual subtitle action also closes it. Each transfer allows
one offer. After approval the recorder checks the destination before
and after rechecking the stopped bookmark. A [detected file switch](../tests/test_native_file_controls.py)
blocks the seek. If both checks pass, the recorder requests a seek to
30 seconds. A reading taken
during the seek could still describe the old position. The recorder drops
it even if delivery occurs after the seek returns or raises an error. Only
a fresh sample after the call can supply the next bookmark. Stop and error
notifications still apply during the seek. This in-session transfer stores no bookmark on disk.
This rehearsal exercises neither a real Kodi seek nor TV playback.

The [replay journey](../tests/test_native_replay_journey.py) selects the
same episode a third time. Session controls only accept the immediately
preceding dispatch in that session. The harness must keep that selection
alive. Cancelling a picker before dispatch leaves the prior stop eligible,
but even a dispatch with uncertain acknowledgement supersedes it.
Stopping after the seek without another sample cannot bring back the
original 30-second offer. A fresh sample at 65 seconds followed by a stop
allows a new offer at 65 seconds.

The selection requires an end event before offering the next episode
and [separate evidence](../tools/native_next.py) that the current episode is
complete and its successor is aired and unwatched. The pair must identify
regular episodes in forward order within the same show and account
generation. Neither elapsed percentage nor consecutive numbering proves
that relationship. The harness supplies the known successor and keeps
the series reader in the same account and profile as the recording.

The [series check](../tools/native_series.py) compares the pair with a
complete, unfiltered series view. The finished episode must be aired and
marked watched. The successor must match the dashboard’s first aired
unwatched regular episode in story order. Unknown watched state or an
unknown air date anywhere in the view blocks the offer.
The recorder pins both episode Trakt IDs on the first read. If either
season and episode number maps to a different ID on a later read, the
recorder cancels the offer.

The [offline journey](../tests/test_native_series_journey.py) opens a fresh
`Library` before prompting, after approval and after a valid source choice.
Each view of the one-season fixture takes four simulated GETs for seasons,
episodes, watched progress and pauses. That totals 12 reads on success,
eight if completion changes during confirmation and four if completion
is missing initially. The third read follows recorder setup, so a successor
watched during the picker or setup cancels dispatch without a fourth
read. The recorder rechecks the startup deadline and account ownership
after that read. These counts describe fabricated responses only.
Larger shows and pagination can cost more. Live freshness, latency
and changes after the final read still need evaluation.

The same recording session handles resume, subtitle controls and the
[next episode offer](../tools/native_followup.py). It rechecks the pair
after the viewer accepts and again after a valid source choice. Accepting
alone never starts playback. Even a single authorized fixture requires
a new choice. An intervening ordinary selection discards the pending
offer, even if the viewer backs out of that picker.

The harness must map fixtures to the correct episode within one profile.
The session assigns the successor a fresh attempt ID and waits for its
tagged AV start. A delayed end from the previous episode cannot finish
the new one. Replacing the account during source selection blocks dispatch.

Replacing the account during either prompt discards the answer. The
journey uses a second temporary credential store handle to exercise this
race without service requests. Before live use, verify callback identity,
exclude duplicate reporters and test reconciliation of completed plays
with Trakt. Remote writes remain disabled.

## Offline evidence for the direct path

Run `python tools/run_tests.py --pattern 'test_direct_*.py'` for the explicit
link rehearsal. The tools accept a fabricated link on `host.example` and
bind it to one movie or episode and the current account generation. The
caller must separately confirm the title match, permission to use the source
and host support. These are simulated answers. They establish neither rights
nor real provider support.

The [account preparation journeys](../tests/test_direct_readiness_journey.py)
check the account before presenting the source decision. A successful read
allows confirmation only if the same generation remains ready. It cannot
establish entitlement to the link. Before refreshing an expired grant,
the recorder rechecks the local account generation and refresh state.
The session checks that generation again before reading the account or
claiming a refresh. The [readiness tests](../tests/test_direct_readiness.py)
switch accounts after the last local check. The recorder waits for another
explicit request before reading the new account. A refresh also changes
the generation and requires a fresh check. Replacing the account during
confirmation discards the answer.

A simulated account GET that returns 429 with a 120-second wait
still blocks a reopened session at 119 seconds. A separate request at 120
seconds can reach the account again. A local cooldown before refresh keeps
the grant. A 429 or truncated response after the refresh POST consumes it.
The first check reports that login is required once the local store confirms
that state for the same generation. No timer, retry or automatic playback
follows a check. Only an explicit play request can submit the chosen link.

The journey tests replace the account before resolution. Supplying either the
old or the new generation with an old selection sends no request. A fresh
confirmation sends only the chosen link under the new account. Only a
synthetic result on `cdn.example` can reach the recording player. A truncated
reply consumes the selection even if the caller reopens the session.

The [two-profile journey](../tests/test_direct_profile_journey.py) gives two
different accounts the same generation number. A prepared choice belongs
to the exact recording session that confirmed it. Submitting it to another
idle recorder spends the choice before either account can resolve the link.
The second profile must prepare and confirm its own source. Recreating a
recorder also requires a fresh confirmation, even within the same profile.

This check protects one prepared object in memory. Python copy and pickle
operations cannot duplicate the approval. Concurrent submissions of the
same choice can resolve and dispatch at most once. Manually constructed
standalone fixtures remain unbound to a recorder. Never pass them between
profiles. A separate process can still construct a new selection. No picker
or player route ships with this rehearsal.

The [direct recording session](../tools/direct_session.py) reserves its
recorder before asking the simulated provider to resolve a link. In the
[provider journeys](../tests/test_direct_journey.py), AV starts before the
recorder loses its acknowledgement. Another confirmed link sends no POST
until a tagged stop and a separate explicit submission. Both links resolve
to the same synthetic media URL. A delayed end from the first attempt
cannot finish the second. Replacing the account inside dispatch clears
observed progress but cannot establish that playback stopped. The
reservation covers one in-memory session. Cancellation during the final
clock check before resolution spends the choice without submitting a link.
Cancellation during the final account check after resolution suppresses
the player call without repeating the request. Only the harness knows which
attempt produced each callback.

The [standalone recorder](../tools/direct_playback.py) and recording session
check the 60-second attempt budget before dispatch. The session also checks
the 30-second AV startup window from observer creation. If either deadline
has elapsed at the check, the recorder skips the player call without retrying
resolution. These checks cannot interrupt a running callback.

The [recorder recovery checks](../tests/test_direct_session.py) distinguish
an accepted stop, end or error from a queued callback. Once accepted, that
event frees the recorder for a new explicit choice even if the account
changes and the old progress is cleared. An event delivered too late to be
accepted cannot free it. An explicit recorder rejection also releases the
reservation after cancellation if no notification was captured. The
rejected choice remains spent and its callback handle closes.

The [offline recovery checks](../tests/test_direct_recovery.py) distinguish
two cases where an acknowledgement can be lost. With `play_with_recovery`,
a truncated resolution response returns `RESOLVE_FAILED` and `uncertain`.
The provider may have processed the request, but the recorder received no
media. A lost player acknowledgement returns `START_UNCERTAIN` and no
provider reason. The recorder stays reserved until a tagged terminal event.
Neither outcome triggers a retry.

Only resolution failures include a fixed reason. Other reasons distinguish
throttling, denied access, reauthorization, a required refresh and an account
change. Unknown failures return `failed` without exception text or links.
These labels describe a single simulated submission. They neither reconcile
provider history nor establish whether a real request was charged.

After AV start, the viewer can manually choose a simulated embedded track
on the same recording. The [subtitle checks](subtitle-feasibility.md#offline-manual-controls)
cover cancellation, private labels and account replacement. External search
on provider links remains deferred pending a separate privacy check.

Run `python tools/run_tests.py --pattern test_playback_journey.py` in the
[development environment](development.md). The tests use the inactive
`build_debrid` assembly, isolated SQLite stores and HTTP responses from memory
sockets. A fabricated episode and an explicitly supplied synthetic link are
separate inputs. The player is a recording callback. Tests supply observer
events directly. No Kodi adapter or service connection is involved.

| Boundary | Evidence in the journey tests | Before first live playback |
|---|---|---|
| Device grant and session (D01, D03, D05) | Poll, reopen the profile, refresh on an account read and reject the previous attempt | Verify registration, pending and denial responses, Android storage and recovery |
| Resolution (D02, D04, D05) | Check the exact link form and refreshed bearer. Cancel before or during a POST, truncate or reject the reply and disconnect in flight | Confirm source rights, provider support, entitlement, TLS, redirects and account binding |
| Dispatch (P03) | Deliver one resolved URL with explicit identity and resume seconds. Exercise rejection and lost acknowledgement without repeating the attempt | Bind dispatch atomically to the active account and cancellation state |
| [AV observations](playback-events.md) (P04) | Inject AV start, duplicate start, samples, pause, resume, end and account loss | Verify actual Kodi correlation, picture and sound, failure, seek, stop, subtitles and return navigation |

Cancellation probes must return a boolean. A missing or malformed result or
a clock reading earlier than the previous reading blocks the next step with
`STATE_UNAVAILABLE`. If the player has already accepted dispatch, either fault
instead yields `START_UNCERTAIN`. Neither result permits replay of the attempt.
The journey tests verify that an unknown cancellation state prevents a provider
request and that losing the state during dispatch invalidates observed progress.

**Account boundary at revision `842a65d`.** A separate synthetic check replaced
the account after the attempt's first generation check and before resolution.
At that revision the resolver could send the link using the replacement
account. A later check blocked player dispatch, too late to protect the source.
The inactive session now requires the generation confirmed for the attempt.
Refresh before capturing it and reconfirm after an account change. The offline
checks exercise stale resolution without sending a POST.

The first Real-Debrid device exercise should stop at account lifecycle checks. Only after
source selection and the account and transport gates pass should one explicitly
authorized link reach a reviewed player adapter. Establish AV start and
termination on TV before considering resume persistence or history writes.

## Phone airplane mode check

Reuse the controlled local milestone under P01, P03–P06. This is a future
Galaxy S23 acceptance check after approval of the local Kodi adapter and
device trial. It does not authorize a download implementation.

1. Use an explicitly authorized local fixture. Enable airplane mode,
   confirm Wi-Fi and other connectivity are off, then fully restart Kodi.
2. Open the item through Video without sign-in, online metadata or provider
   discovery. Confirm picture, sound and correct file identity. Missing or
   incomplete copies must never appear ready or trigger external fallback.
3. Stop at a measured position, restart Kodi offline and select the same
   item. Verify the local resume offer and actual position after acceptance.
   Check Start over and Cancel. Keep another profile isolated. No remote write.

Only after this evidence, assess permitted sources, storage limits, progress,
interruption, cancellation, expiry and reconciliation. Remove only the managed
copy and verify the original survives. Keep R1, R4–R6, R8B and R9C in force.
Provider downloads, remote Trakt writes, DRM and expiry handling each require
separate clearance. Never bypass account, IP, copyright or provider restrictions.
