# Architecture

One source repository, with separate add-on directories as components are needed.
plugin.video.homefx 0.17.2 supplies the synthetic preview. repository.homefx 0.2.0
provides the experimental repository-first installation contract. The 0.9 publication and hosted-byte verification passed. Each later release must
pass its own publication checks; TV installation/update behavior remains a separate
acceptance gate. A separate skin component is deferred
until a demonstrated limitation requires one.

The preview boundary is: Kodi adapter → pure route/catalogue logic → invented data.
Demo selected lists, saved movie IDs and watched overrides live in the add-on
profile as demo.json. The saved collection starts empty and accepts future movies.
Atomic replacement avoids partial writes. Local mutations use a separate SQLite
lock to serialize field-scoped changes against the latest JSON state. Browsing remains
read-only and does not open that lock database. No background service or credential
store is introduced; see [storage boundaries](storage-boundaries.md).

Later boundaries must remain explicit: Trakt supplies metadata/lists/watch state;
a playback adapter locates an authorized source and resolves media; Kodi plays it.
Real-Debrid is not a complete playable-title catalogue. An air/release date is not
proof of source availability. One component must own resume/scrobbling per playback.

Stable plugin routes allow skin widgets and folder browsing to use the same data.
Routes: list (id=weekend/discover/series/saved), show (id=s1), continue, next, upcoming.
The show filter defaults to all; filter=aired_unwatched excludes watched, future and
unknown air dates while preserving episode order. Existing widget URLs remain valid.
Root selection controls which demo list folders are shown; existing skin widgets
are configured separately and are not automatically removed when a list is deselected.
Changing route names later requires considering existing saved widget paths.

Widget header clickability and context-menu behavior are skin/device-dependent.
Folder access through the HomeFX root is the baseline fallback. Development Video
uses its own Trakt connection and saved list selection. The title-discovery
candidate adds read-only context actions in a saved list. Public Preview retains
synthetic routes. See [title discovery](title-discovery.md).

## Trakt foundations

The auth/token/client/view modules separate device login, profile credentials, API
requests and metadata/watch joins. The transport module supplies fixed-host HTTPS
callbacks; Session coordinates login/refresh/account changes and Library combines
read operations with a bounded invocation-memory cache. Public Preview's
`default.py` keeps its saved widget routes synthetic and its setup route displays
guidance. Development Video uses a separate add-on profile and its own account
setup. See [Development account setup](account-setup.md).

Transport binds OAuth to auth.trakt.tv and read-only data calls to api.trakt.tv,
uses the standard certificate/hostname-verifying TLS context, refuses redirects
and proxies, and bounds connected I/O and JSON parsing. Cancellation is checked at
I/O boundaries. OS DNS resolution is not interruptible by Python's socket timeout;
there is no claim of an absolute DNS-inclusive deadline. Target TLS/runtime behavior
still requires device tests. No network test uses a real account.

Session checks token expiry before reads, permits one durable refresh claimant and
never automatically repeats a failed data request. Conditional generation updates
prevent stale login or 401 responses from overwriting a replacement account. Library
checks the account generation and data revision before returning cache hits and
validates the whole metadata/progress join. On a miss, it checks both before
sending a request so an account switch during lookup cannot send an old list
reference under the new account. The Trakt session uses the prepared generation
for settings and cache misses without refreshing it. It checks generation and
revision around each page. If the grant now needs refresh, reopen the view
to prepare credentials again. The session's final generation and revision
check also protects cache insertion. For older positional read adapters, Library
performs that check itself. Both paths recheck after copying the payload.
A change during insertion clears the in-memory cache and selection and rejects
the read without retrying. These checks require no additional Trakt requests.
Without a preference store, refresh conservatively resets invocation selection.
With an injected preference store, a new generation re-verifies user.ids.uuid and
restores only that account's saved list IDs. Durable live widget wiring remains future
work; private selection records are never embedded into public plugin URLs.
Cache TTL is 30 seconds by default, bounded to 32 entries/1 MiB serialized data,
with copy isolation. A failed, invalid or regressing cache clock clears the
entries and stops the read. A fresh read can rebuild them with a working clock.
There is no private persistent metadata cache or background
observer. External account changes invalidate data when the next read observes them;
Library.disconnect clears its cache before clearing local credential state.
Cache keys also include an opaque library-instance identity, so shared cache injection
cannot mix accounts whose independent profile generation counters happen to match.

## Explicit action contracts

`trakt_actions` prepares validated single-item requests for mark-watched history and
movie additions to an owned list. Session accepts an optional mutation callback;
without one it reports writes disabled before authentication/network work. The
transport exposes a separate strict POST boundary; existing read callbacks remain
GET-only. Result classification checks the response body, not just its HTTP status.
Uncertain results are not replayed or used to change local watched status.

`Session.mutate` requires the keyword `expected_generation` from the view the
user confirmed. Keep the action in the originating session and profile, since
different profiles can have identical generation numbers. Prepare credentials
through a read before showing the action. Capture the generation, load and
check the target, and retain that generation through confirmation and dispatch.
The write path checks it again before the callback and never refreshes tokens.
If credentials need refresh or the account changes before dispatch, discard
the confirmation, refresh through reads as needed, reload the target and ask
again. A change after dispatch leaves the outcome uncertain.

Session data revisions invalidate invocation caches after attempted writes, including
lost responses. This is not cross-device synchronization; other invocations still
observe bounded cache staleness. Compound reads check revision and credential generation
so they cannot combine snapshots across an intervening action or account switch.
Reads through the same session are refused while a mutation callback is pending;
completion invalidates again even if the callback raises. Preference snapshots
carry a persistent epoch used for conditional saves; disconnect invalidates credentials
first and advances the epoch while clearing choices, rejecting delayed saves.

## Readiness and future account UI

The readiness route is handled before profile/state loading. A bounded report of
local interpreter/standard-library and installed add-on capability is shown only on
request. Arbitrary strings, paths and exceptions are not echoed into the report.
No network probe, file export, account-store creation or playback handoff is performed.

`account_flow` sits above Session behind injected UI/wait/cancellation callbacks.
It coordinates a future device-code screen and explicit local disconnect; it is not
imported or enabled by the Kodi connection menu. The flow confirms account replacement,
respects poll timing/expiry, checks cancellation and always closes progress UI. Its
bounded waiting is not proof of actual Kodi responsiveness or live authorization.

## Browsing and read-view boundaries

The synthetic catalogue supports filtered list endpoints, season summaries and saved
upcoming movies. The Widget sources directory links to content endpoints without
putting configuration controls inside them. Filters live in bounded plugin URLs;
existing demo preferences need no schema migration.

Inactive Library movie/continue views preserve `watched=None` when the available
Trakt data does not establish watched status. Library movie views now require a
complete authenticated watched snapshot before assigning watched/unwatched status;
failed or truncated snapshots fail rather than becoming an empty history. Paused entries without sufficient date
metadata are excluded, so continue results may be incomplete. Joined reads retain
account-generation and mutation-revision checks; these methods do not enable login.

## Inactive Real-Debrid and playback contracts (0.7)

Provider authentication, REST contracts and playback coordination are separate modules.
They accept injected callbacks and construct no network transport, credential store or
Kodi player. The public adapter imports none of them; Playback setup is information
only and runs before profile access. See [playback plan](playback-plan.md) for activation.

Playback identity uses explicit Trakt IDs: a movie trakt_id, or show_trakt_id plus
season/episode. A supplied source URL is separate and must not be inferred from those
IDs. One in-memory attempt resolves once and dispatches at most once; callback acceptance
is not actual audiovisual start. Cross-invocation coordination and atomic account checks
at player dispatch remain responsibilities of a future live adapter.

## Provider account coordination (0.8)

A separate private Real-Debrid store, fixed-host transport and session coordinator
complete the inactive provider stack. Construction/import boundaries remain explicit:
the Kodi preview never constructs these objects or touches their account databases.
The store keeps user-bound credentials and tokens outside Trakt records; refresh
claims remove reusable material from active rows before the exchange and reject stale
completion. Interrupted claims require login again. This is conservative recovery,
not a claim that the provider requires single-use refresh semantics.

The session uses local generation checks for playback guards. Those checks do not
perform refresh/network operations. Real dispatch still needs an atomic player-side
account/cancellation check and cross-invocation ownership. The new transport contacts
only the API host, never a resolved media URL; actual media networking remains separate.

## Experimental distribution and metadata (0.9)

The site build includes the repository bootstrap ZIP, current index and package
hashes, plus reviewed retained release artifacts. Generation, independent verification
and immutable release-history checks are distinct boundaries. Publishing the Pages
artifact does not activate service accounts or prove Kodi installation. See
[release instructions](releases.md) for endpoint, retention and rollback checks.

The 0.9 release added Trakt title-search and related-movie methods to the
authenticated, allowlisted read transport. The Development Video discovery
candidate reuses those methods and their account/revision guards. See the
[metadata contract](metadata-contract.md) for input and pagination limits.

Optional cross-invocation request limits use private SQLite reservations and shared
429 cooldowns. Both inactive transports accept this guard before network I/O; no
Kodi route constructs it. Limits coordinate one local profile, not multiple devices. Persistent
metadata-cache retention/invalidation remains undecided. TV measurements must inform
performance decisions instead of assuming cloud timings reflect the target device.

The [Umbrella investigation](umbrella-feasibility.md) identifies source-observed
candidate routes and GPLv3 evidence without importing implementation or assets.
No playback adapter or installed-version compatibility claim follows from that
inspection. Resume, next-episode behavior and scrobbling still need explicit ownership.

## Complete-series reads and event observations (0.10)

The inactive library enumerates bounded season metadata before joining progress and
pauses under one account/revision guard. It rejects known count mismatch rather than
returning a successful partial series. See [series contracts](series-contract.md) for
limits, unknown-state handling, ordering, specials and continuation candidates.

The separate [playback observer](playback-events.md) records correlated events in
memory. It requires AV start before accepting progress and makes no completion,
scrobbling or auto-next decision. Neither it nor the Trakt series library is wired
into live Kodi playback/accounts. The actual preview adds only safe setup guidance
and repository-version diagnostics to help the device acceptance process.


## Resume metadata and personal calendars (0.11)

Continue-watching enrichment is an explicit bounded join, separate from the existing
conservative pause-only view. Details provide release metadata; watched snapshots
override stale pauses. Neither dates nor progress supply playable sources. Account
generation and mutation revision must remain stable across the compound read.

The personal upcoming calendar is a separate metadata view. Its optional show filter
is an intersection with the provider's personal-calendar coverage, not a complete
schedule for every selected list. It never infers watched status or enables playback.
No persistent metadata cache or background polling is introduced.


Detailed contracts: [resume enrichment](continue-contract.md),
[personal calendars](calendar-contract.md), and [release proposals](release-preparation.md).


## Explicit account assemblies and UI adapters (0.12)

An optional factory layer joins existing private stores, shared request limits, fixed
HTTPS transports and provider sessions. Trakt additionally receives its account-bound
list preferences and library; mutation transport remains unconfigured. Construction
may create private local databases but performs no provider request. No Kodi route
constructs these assemblies.

The account interaction controller handles both providers' known error types. The
injected dialog adapter supplies confirmation, device-code display and bounded waits
without importing Kodi or reading profiles. A future entry-point integration must
supply real Kodi objects only after the existing activation gates. Cancellation and
local credential deletion do not imply service-side revocation.

## Read-only list interaction (0.15)

The inactive [list interaction](trakt-list-journey.md) consumes the existing Library
for mixed movie/show metadata, local selection and season/episode reads. Selection
confirmation pins the account and atomically compares prior ordered choices;
result delivery checks the captured account even after UI callbacks. It supplies
explicit empty/error/cancellation states without enabling a public live route.
Existing synthetic widget URLs remain stable. The next preparation is described
in [account-bound routing](widget-routing.md); public activation remains gated.

## Account-bound directory preparation (0.16)

An inactive route namespace and injected renderer consume guarded Library reads.
Private preference schema 3 supplies a persistent profile key for opaque list/item
references; current verified account and fresh selection checks remain mandatory.
Routes survive restart without using positional slots or exposing account/list names.
The public adapter still imports none of this stack. Strict read-only dispatch,
metadata dialogs and disabled private disk caching are tested with fabricated data;
actual Kodi directory retention and skin behavior remain device gates.

## Development title discovery candidate

Selected-list title context actions resolve the opaque parent list and source
title against current account and selection state. Search derives its literal
query and kind from the verified source. Related movies use the source movie ID
and Trakt's default ranking. Both directory reads preserve service order and
validate the complete bounded response. Basic title results carry unknown watch
and release status and open metadata details for both movies and shows.

Result links bind the current account and clear epoch, parent list, source title,
mode and result identity using the existing private profile key. Detail reads
verify current source and result membership before rendering. The links carry
opaque locators and a fixed mode, and the cache remains invocation-memory only.
Discovery lives in the selected-list context menu. Widget setup remains a separate
skin workflow, and ordinary saved-list show rows open seasons. The candidate uses
the existing read-only provider endpoints. Public Preview remains synthetic. See
the [scope, loading costs and TV check](title-discovery.md).
