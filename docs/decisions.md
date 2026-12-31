# Decisions

## 2026-11-12 — Mocked foundation

Approved scope: a Kodi video add-on preview, project guidance, local checks and ZIP
packaging. Retain the existing skin. No account connection, server, native Android
app, publishing, or repository settings changes. All titles/art are invented.

Requested behavior: multiple Trakt list widgets, episode browsing with watched and
air-date information, unfinished items first, manual watched correction, movie
release dates including upcoming movies, title search and related movies.

Provisional preview choices, not final product rulings:
- Widgets: unfinished first (most recently watched), released unwatched newest first,
  upcoming soonest first, watched last. Episodes inside a show remain narrative order.
- Continue watching and next episodes are separate routes. Upcoming means the next
  seven days, excluding today; date-only mock data uses the device's current date.
- Next-episode preview offers replay / next aired unwatched / stop when applicable.
- Related movies retain fictional relevance order. Provider integration is undecided.

MIT already existed in the repository and remains unchanged. The package carries
that same notice. Final owner licence preference is still pending.

Trakt login feasibility, date semantics for real releases, playback ownership,
Umbrella version/compatibility and clickable widget headers remain unverified.

## 2026-11-12 — Publish the synthetic preview

The owner authorized public preview publication after configuring GitHub Pages
for Actions. Publish a ZIP download page with tests and no paid dependencies.
This supersedes the initial publication hold for this preview only. TV acceptance,
real service integration and a Kodi update repository remain separate work.

## 2026-11-12 — Trakt foundations without live account access

The next implementation batch covers authentication, local token persistence,
read API handling, normalized watch views, tests and packaging together. Device
login is caller-driven so a future Kodi UI can cancel and honor polling intervals.
Refresh ownership must be durable across invocations: ambiguous or interrupted
rotation requires reauthentication instead of retrying a potentially consumed token.

Use only original standard-library Python implementation and synthetic responses.
No client secret, real credentials, new paid service or third-party runtime package
is introduced. Existing MIT notices remain unchanged. No live transport or login
menu is enabled until application registration, secret-free refresh and device
validation pass. Aired/released status continues to mean metadata, not playability.

The 0.2.0 package includes inactive foundations and preserves demo routes/state.
PR checks validate Python 3.8 and 3.12 plus the package; the actual TV interpreter
and SQLite capability remain unverified. Independent review covers the combined
commit before the maintainer merges. Merging main publishes the synthetic preview;
it does not activate a real account or an automatic Kodi update channel.

## 2026-11-12 — Connectivity and repository candidates

Use PRs exclusively for protected main. Parallel implementation covers bounded HTTPS
transport, session/library orchestration and local update-repository generation, with
independent review of the integrated head. Public material remains tool-neutral.

Transport uses only the two fixed Trakt hosts and rejects redirects. Network I/O is
inactive in the Kodi preview; tests inject responses rather than use accounts.
Account/session coordination rechecks credential generation before serving cached data
and uses conditional token-store updates so stale login/logout results cannot overwrite
a newer account. Cached list/progress responses live only in bounded invocation memory.

The repository generator targets a reserved HTTPS path and creates a candidate artifact
for review, separate from dist/site. It is not deployed by the Pages workflow. Public
repository activation and retained-version/rollback policy remain future gates. The
existing manual-video preview advances to 0.3.0 on merge. Original MIT notices remain
unchanged, with no third-party source/assets or paid service added.

## 2026-11-12 — Combined workflow and retained-candidate batches

Bundle related sub-batches in one PR so the maintainer reviews one integrated result.
Use parallel implementation with independent review; no PR review/status comments.
Keep evidence and limitations in the PR description, then mark the draft ready.
Protected main remains PR-only and the maintainer merges.

The visible 0.4.0 preview adds local saved movies (including future releases) and
an aired-unwatched episode filter while preserving all-episode browsing and existing
widget routes. These remain synthetic actions, never queued future Trakt writes.

Account list selections use the service's stable user UUID, not a mutable username.
They may persist across token refresh/restart, but never substitute for verification
of the current account. Private list IDs are separate from cached metadata/history.
Explicit library disconnect clears all saved list choices in this local profile
without fetching account identity; normal account switches stay isolated. Hashing an account key is a namespace, not encryption or anonymization.

Explicit action contracts support one mark-watched or owned-list movie addition.
They do not auto-retry: a lost response can hide a successful write, and repeated
history plays are not deduplicated by Trakt. Unknown results require reconciliation.
Remote mark-unwatched/history deletion and scrobbling remain outside this batch.
No live action is enabled by installing the preview, even with a manually copied
profile. Action attempts invalidate invocation read caches.

Repository retention is opt-in through an explicitly reviewed, checksum-pinned local
inventory. The generator never downloads retained packages, promotes older versions
into the current index, or overwrites a different package at an existing version.
This prepares a future update channel without activating one. Existing MIT terms
remain unchanged; no new dependency, paid service or third-party code/assets added.

## 2026-11-12 — Activation readiness and PR event coverage

Keep one reviewed PR for the device-readiness, account-flow and detached-repository
verification sub-batches. Main remains protected and no review/status comments are
posted. Existing PR checks already covered creation/update/reopening; explicitly add
ready_for_review so draft promotion reruns validation/security without new automation
that writes to PR discussions. External review automation is maintainer-managed.

Device readiness is local and deliberately limited to safe version/capability fields.
It does not read account settings, profiles, watch history or network services, create
a token store, or label the device integration as passed. The controller for future
account UI uses injected callbacks and mocked responses; confirmation is tied to the
observed session so a delayed dialog cannot replace or disconnect a newer account.
No live route or client registration is supplied by this batch.

A read-only candidate verifier runs after generation and before CI artifact upload.
It detects damaged/mismatched artifact contents without mutating them. Checksums and
structural checks are not signatures or independent source approval. The reserved
repository endpoint remains inactive. No new dependency, paid service, licence change
or third-party code/assets is introduced.

## Browsing expansion (0.6.0)

Keep the current skin and expose a Widget sources directory plus stable content
URLs. List filters and season navigation extend the synthetic preview while live
activation remains gated. A release date is metadata, not evidence of a playable
source. Movie watched status stays unknown when list/paused responses cannot establish
it; do not infer unwatched from absence. Release checks compare isolated builds
without publishing repository artifacts or adding dependencies.

## Explicit Real-Debrid planning and inactive contracts (0.7.0)

Real-Debrid is a first-class planned component, distinct from metadata and source
discovery. Develop original injected authorization, API and playback contracts with
fabricated responses; do not ship a shared client secret or activate account access.
The service's open-source workflow obtains private user-bound credentials at runtime.

Retain both the Umbrella experiment and a direct-resolution candidate until evidence
supports the first live path. Source-provider selection, secure persistent credentials,
transport, Kodi playback and one resume/scrobbling owner remain explicit gates. No paid
service purchase, new dependency, third-party source reuse or licence change is made.

## Provider coordination and complete watch-state evidence (0.8.0)

Continue a larger parallel batch with independent review: separate provider storage,
bounded API transport, session/refresh coordination and full movie watched snapshots.
No live route or account is enabled. Treat interrupted provider refresh conservatively
as reauthentication, without assuming the service's refresh token is single-use.
A failed or incomplete movie watched snapshot must never imply everything is unwatched.

Reconcile every product, release and quality backlog item in backlog.md. Distinguish
implemented code, fabricated service evidence, unresolved choices and pending TV checks.
Existing source/provider, licence and release choices stay open; no paid service, new
dependency or third-party source is introduced by this batch.

## Experimental repository-first channel and quality checks (0.9.0 / 0.2.0)

The owner authorized continuing the remaining safe batches in one larger PR and
specifically requested repository-first Kodi installation. This supersedes earlier
manual-download-only and repository-publication holds. Publish the experimental
preview repository through the existing Pages workflow after the maintainer merges
protected main. No direct main push, automatic merge or PR discussion comment is needed.

Ship video 0.9.0 and repository 0.2.0. The website offers a root bootstrap ZIP, then
Install from repository → HomeFX Preview Repository → Video add-ons → HomeFX Preview.
Retain the manual video download. Keep the existing skin installed separately; no
skin code/assets are redistributed. Account/provider/title-search contracts remain
inactive and use fabricated tests; no live credentials or playable sources are added.

Use a reviewed inventory to preserve every recorded package version and immutable
path/hash. Require current packages to match fresh builds and compare history against
the reviewed base revision. Current versions alone enter the index. Limits fail
closed; increasing bounds needs review rather than automatic deletion. Retention
supports investigation and explicit downgrade, not a guarantee of profile rollback.

Build a complete verified preview tree, check isolated repeatability, then verify the
exact deployed artifact against public HTTPS bytes. Deployment and HTTP checks do not
replace pending repository install/upgrade or other device acceptance. Preserve live
account, playback, subtitle, resume and scrobbling gates.

Add development-only Ruff correctness checks and hash-locked tooling installs, while
keeping full-SHA external Action pins and weekly manual update triage. The official
Kodi add-on checker is still a documented coverage gap. Existing MIT notices and the
pending final owner licence preference remain unchanged; no paid service or runtime
third-party Python dependency is added.


## Complete-series browsing and playback observations (0.10)

Extend the existing series workflow with bounded complete-series reads. Regular
seasons are the default scope; specials require an explicit option and never become
an implicit automatic-playback choice. Missing watched evidence stays unknown,
and a failed or incomplete compound read cannot become a successful partial list.
Full browsing keeps season/episode order; aired-unwatched results put paused items
first and then order by air date. These are metadata views, not playable catalogues.

Playback observation is a separate inactive state machine. Dispatch acceptance does
not establish AV start; end callbacks do not establish a watched threshold. No new
completion threshold, scrobbling owner, resume reconciliation policy or automatic
next-playback behavior is chosen here. All need explicit integration acceptance.

The existing skin remains in use. In-app widget setup and safe repository version
information help collect device evidence without importing backups or private data.


## Enriched resume entries and personal calendar (0.11)

Keep the original pause-only view available. A separate explicit enrichment operation
can fill absent release metadata and reconcile watched evidence within bounded calls.
Fail the joined result on identity conflicts, account changes or service failure; do
not silently reinterpret an incomplete history as unwatched or retry writes. Progress
percentages do not establish playback resume seconds.

Personal calendar coverage follows the documented watched/collected/watchlisted scope.
Optional show IDs narrow that result only. A complete arbitrary-list schedule remains
future work; filtering cannot manufacture episodes absent from the provider calendar.
The date window is locally bounded, without assuming a paid entitlement or service
quota. No live route or new provider is enabled by these contracts.

Release preparation produces a verified local proposal for review. It does not overwrite
checked-in releases, prune old archives, publish or install packages. Published identity,
path and hash records remain immutable; current-version changes require a new version.

## Explicit account assembly and interaction (0.12)

Keep live entry-point routes disabled. Explicit development factories may create
private local stores and assemble sessions, but construction must not log in,
refresh, contact providers or expose credential values. Validate configuration before
storage creation and attach shared provider limits to both transports. Trakt mutation
requests remain unconfigured in this assembly.

The common account interaction accepts both providers' known error types while
preserving generation-safe replacement, cancellation and disconnect behavior. An
unrecognized provider refusal is a failure; it is not guessed to mean pending or
explicit denial. No application registration or entitlement is assumed.

The dialog adapter receives Kodi-shaped objects from a future caller; it imports no
Kodi modules and is not instantiated by the current entry point. Device codes are
shown only in the intended private dialog. Provider-specific confirmations distinguish
local deletion, saved Trakt choices and remote authorization. The adapter opens no URL
or browser and does not replace real TV responsiveness and cleanup tests.

## Preserve valid storage, reject corruption (0.13)

Harden existing Trakt stores without changing the credential schema or deleting
malformed state. Preserve supported preference migrations and ordered selections.
Validate stored integers before mutation and refresh deadlines after lock acquisition.
Demo data retains default recovery on reads, while unsafe writes fail. See
[storage boundaries](storage-boundaries.md) for the filesystem assumptions.

## 2026-11-13 — Target Kodi 21.2's Python line

Use Python 3.11 as the current source/runtime minimum, based on the official Kodi
21.2 Android dependency pin (3.11.7) and the owner's accepted target. This replaces
the earlier conservative 3.8 support policy without rewriting historical test
results. Keep 3.12 as the newer-runtime and development-tooling check; duplicating
one version in both jobs would add no compatibility coverage. Do not bundle or
attempt to upgrade Kodi's embedded interpreter through the add-on.

Align CI, Ruff and current package syntax validation. Preserve the 3.8 syntax
contract for video archives through 0.17.2 and use 3.11 for later releases. Do not
change published bytes, the Kodi Python API dependency, live-activation gates or
claim TV acceptance from cloud tests. [Evidence and check names](development.md)
are recorded in ordinary development guidance.

## Combined movie views in Development Video (0.17.26 candidate)

Bind the [combined movie widget](combined-movies.md) to the account and filter.
Recheck the current selection whenever the widget opens so that editing the
selection does not require a new skin shortcut. A single movie can belong to
multiple lists. Join by Trakt ID before applying account history and reject
conflicting normalized metadata instead of picking whichever list came first.

Limit this combined read to five selected lists and 10,000 unique movies.
Use the existing per-list views for larger selections. Keep the existing movie
ordering, watched and pause rules, request limits and single-list references.
The public Preview remains synthetic.

## Selected episode views in Development Video (0.17.27 candidate)

Apply the [selected episode views](selected-series.md) to the current selection
on each open. Reuse the existing Next feed's identity and limits, with separate
account-bound references for each new view. Join regular seasons once per
distinct show and use one set of pauses for the whole view. Validate all shows
before paging so a missing history response cannot produce a partial success.

Keep the calendar and account-wide Continue separate. A selected show's future
release metadata can extend beyond the calendar window. A paused movie can
appear in account-wide Continue and never belongs in an episode-only row.

## Show progress across selected lists (0.17.28 candidate)

Use the same bounded, deduplicated regular-season data as the selected episode
views. A [show progress tile](show-dashboard.md) counts watched episodes
against episodes known to have aired. Unknown watch evidence does not prove
that a show is unstarted or caught up. Require at least one aired episode for
either classification and keep uncertain shows available under All.

Bind season links to the current show and progress filter. A show that moves
between filters can invalidate a saved detail link. Reuse the selected-show
data within each season open and keep no persistent progress snapshot.

## Selected title catalogue (0.17.29 candidate)

Use one [catalogue](selected-catalogue.md) for the four widget views and local
search. Count membership by media kind and Trakt ID before filtering or paging.
This requires complete list reads even for a narrow query. Keep the query in
the dialog session and leave watch history out of catalogue requests.

Bind details to the view and title so a change to the first matching list can
preserve a valid detail. Reuse single-list discovery and season links for the
first matching list. Existing links must still validate their original source.

## Catalogue release dates (0.17.30 candidate)

Use the release date for movies and the first air date for shows, with one
UTC clock reading per catalogue open. Treat date-only movie releases as midnight
UTC. The release instant belongs to Released. Next 30 days includes the upper
boundary and excludes the current instant. Keep unknown dates separate.

Recheck date membership on each detail open. Sort the complete view by instant
before paging and keep the existing catalogue order for ties. Preserve original
folder and action links. This uses only selected-list metadata and leaves
regional release choices and provider availability unresolved.

## Manual Development Video catalogue timing

Use an explicit, confirmed main menu action for T07 and Q04. Time one complete
All catalogue load with a monotonic clock, including runtime construction and
the account and selection checks. Recheck the result after progress closes.
Show aggregate counts and elapsed time only for a valid result. Keep no
measurement history and never trigger a repeat or login. Leave ordinary widget
refreshes silent. Measure rendering and skin navigation separately on the TV.

Only the Development Video harness changes. Its version remains 0.1.0 and the
checksum-named ZIP identifies the build. Preview and repository packages stay
unchanged.

## Selected title membership (0.17.31 candidate)

Use the existing catalogue identity of media kind and Trakt ID. Count each
selected list once. The new Only in one list view complements Shared across
the same selection. A separate directory action checks the original view's
membership again before showing the current list names. Use the complete
catalogue read for this check, including titles outside the displayed page.

Keep list names and ownership labels inside the containing-lists directory.
Use selection positions to distinguish duplicate names without exposing raw
IDs. Folder links reuse the existing account-bound list routes. Keep discovery
and season actions bound to their original representative list.

## Filter local catalogue matches (0.17.32 candidate)

Extend the existing selected-list search. Filter and page the same guarded
snapshot by media kind or list count. Show counts only for nonempty groups.
The search stays in memory and does not issue title links while browsing.

An explicit folder choice derives a single opaque link under the original
selection guard. Containing lists rechecks the title in All. Seasons uses
the first matching selected list and warns that it reads Trakt history.
The Development Video entry point passes only a validated HomeFX folder URL
to Kodi. Neither the query nor a result label becomes a command argument.

## Movie progress groups (0.17.33 candidate)

Use the same filters for one saved list and across selected lists. Keep
Watched ordered by release date because the watched snapshot supplies
membership without a viewing timeline. Treat unknown dates separately.
Require a complete pause read before reporting a released unwatched title
without a partial pause. Playback may have started without a saved pause.
Keep filter identity through paging and recheck details on each open.

## 2026-12-24 — Immutable package capacity

Allow 128 package records across the video and repository add-ons. Preserve
all published versions, checksums, root aliases and byte limits. Size file
and tar counts for the paired ZIP and checksum in both locations. Keep
enough room for a packaged revert of each changed add-on and validate
[the full artifact](release-preparation.md#rehearse-a-full-preview-offline)
when the layout changes.

## 2026-12-25 — Native HomeFX playback

HomeFX will coordinate source selection and playback through Kodi's built-in
player. This supersedes the Umbrella-first evaluation order. Native control
lets HomeFX associate a selection with its playback events and return focus
to the correct widget. The inspected Umbrella routes provided no verified
acknowledgement for that association. Keep Umbrella optional and separate.

Evaluate CocoScrapers first behind a replaceable source interface. Adoption
depends on compatibility, licence, service terms and authorized sources.
Keep Real-Debrid resolution separate from discovery. Use Kodi's existing
OpenSubtitles.com service for external subtitles and leave credentials with
the service. Defer a direct subtitle API client.

The [seven implementation batches](playback-plan.md#implementation-batches)
describe future work. Preview stays synthetic and Development stays read-only.
This decision activates no accounts, playback, remote writes or dependencies.

## 2026-12-29 — Owner rulings R1 through R7

These decisions settle the product direction for the [implementation batches](playback-plan.md#implementation-batches).
They supersede earlier pending ownership and licence preferences. Preview stays
synthetic and Development read-only. Device trials, live accounts, playback,
remote changes and public access still require separate approval.

- **R1 — Resume and history (B).** Kodi plays the media. HomeFX alone manages
  resume and Trakt reporting for playback it initiated and can identify.
  Ignore unrelated events. Prevent duplicate reporting with other add-ons.
  Use Trakt for synchronized account history once reporting is approved.
- **R2 — Lists (B).** Allow explicit adds and removals for the user's Watchlist
  and owned lists only. Confirm destructive actions. After a lost response,
  read back the result before offering a manual retry. Never retry blindly.
- **R3 — Viewing corrections (B).** Offer Mark watched, Undo latest viewing
  and Remove selected viewing. Preserve other plays and explain when the title
  remains watched. Clearing all history would require separate enablement and
  destructive confirmation. Apply R2's recovery rule to history changes too.
- **R4 — Native Real-Debrid (B).** Verify registration and device authorization,
  session recovery and entitlement before resolving one explicitly supplied,
  authorized supported link. Test native Kodi handoff before expanding scope.
  Umbrella remains optional.
- **R5 — Personal sources first (final discovery option B).** Open Source
  Selection first. Respect an explicit choice. Otherwise prefer local media,
  a user-supplied authorized link, then Real-Debrid Cloud. Avoid waiting on
  external discovery when a suitable personal source exists. With a reviewed
  provider configured and enabled by the user, search externally on confirmed
  absence or on explicit request. Errors and unknown results cannot establish
  absence. Require a selection before resolution or playback. See the
  [source scenarios](playback-plan.md#source-selection-scenarios).
- **R6 — Private first (B).** Retain owner and invited Trakt access. Consider
  wider access after device, recovery, privacy, update and terms checks,
  production registration, service approval and a separate owner decision.
  Public package hosting does not widen account access.
- **R7 — Conditional GPL and brand protection (C).** Keep MIT in force.
  The target for eligible future releases is GPL-3.0-only with a compatible
  brand policy and verifiable official releases. Existing MIT grants stand.
  GPL permits redistribution, including commercial redistribution. Complete
  the [compatibility review](playback-plan.md#licence-compatibility-review)
  before changing any licence declaration. Return unresolved conflicts to
  the owner and seek qualified review for uncertain legal questions.

## 2026-12-29 — R8B and R9C

The owner approved **R8B and R9C** on 29 December 2026. These decisions
extend [R1 and R3](#2026-12-29--owner-rulings-r1-through-r7) and resolve
the open questions about completion and conflicting resume positions.
They apply to movies and episodes. [Batch 6](playback-plan.md#follow-up-batches)
covers implementation. Live playback, account access and writes remain gated.

### R8B — Follow Trakt for watched completion

Follow the verified Trakt completion behavior. The [historical client
documentation](https://app.readthedocs.org/projects/traktpy/downloads/pdf/latest/#page=11)
describes a threshold around 80%. Verify the current service contract and
the exact boundary before activation. Do not hard-code an assumed cutoff.

Require confirmed playback for the selected media, a valid duration and
reliable progress. Seeking near the end, an end callback alone, failure or
cancellation cannot mark a title watched. Preserve manual corrections.
Reconcile uncertain outcomes before changing Continue Watching or Next.
A confirmed completion can retire an older resume point. The next episode
still requires an aired, eligible successor and an explicit choice.

### R9C — Suggest the latest verified activity

For the same account and title, compare verified activity times across
local and Trakt records. Prefer the newer position even after a deliberate
rewind. If the TV recorded 65 minutes at 20:00 and Trakt recorded 40 at
22:00, suggest 40. Offer one position when both agree. When Trakt cannot
be read, offer a verified local position if available. Never reuse another
account's progress. A newer confirmed completion supersedes an older pause.

For conflicting positions with missing, tied or unreliable timestamps, ask
which position to use. Require confirmation for different editions or
incompatible durations. Identify the source and time of each usable choice,
and offer Start from beginning and Cancel. Do not apply an invalid offset.
A suggestion never seeks automatically or overwrites remote progress.

## 2026-12-29 — HomeFX Skin

The owner approved the following direction for [B10 and the skin batches](skin-plan.md).

### R10 — Four tabs

Build an original, optional HomeFX skin with exactly **Home**, **My List**,
**Search** and **Settings** in that order. Mix movies and series by default.
Offer All, Movies and Series within the relevant views. A remote user can
move between tabs without going through a media-type screen.

This expands the earlier existing-skin scope. Keep HomeFX Video usable
independently and preserve existing widget URLs and user layouts. Keep the
installed skin in place during development. No third-party skin code or
assets are included. R7 still governs licensing and branding.

### R11 — Public and private Trakt playlists

Include public Trakt playlists alongside the signed-in viewer's accessible
personal lists, including private ones. Show the creator and visibility
before pinning. Public visibility does not imply ownership. A local Home
pin must not like, edit or follow a list on Trakt. R2 still limits account
changes. R6 still limits who can connect to the application.

Keep account access and data checks in HomeFX Video. Recheck the active
profile and permissions before showing rows or opening a previous selection.
Discard withdrawn lists and never show another profile's private choices.
Use fabricated data until the separate service and device checks pass.

## 2026-12-29 — Video first across Kodi skins and platforms

Prioritise HomeFX Video with the existing Arctic Zephyr Reloaded layout on
Android. Keep browsing and playback routes independent of any skin. The
optional four-tab skin can use spare capacity and cannot gate Video releases.
Keep saved URLs working. Custom widget placement depends on skin support.

Target portability across Kodi platforms for all HomeFX add-ons. Verify
capabilities per feature before claiming support. Preserve private storage
and verified TLS requirements. Keep platform audits outside Android startup,
widget refresh and playback paths. See the [verification plan](development.md#platform-verification).

## 2026-12-29 — Product and distribution boundaries

Build a lightweight Trakt-first personal library for everyday use. Prefer
a simple default and useful viewing scenarios on modest phones and TVs.
Use Kodi directories, player and skin engine. A separate server, player or
native app would need a demonstrated gap and a new decision.

Keep ordinary use free, without advertising or paywalls. Donations would
require separate consideration without operational commitments. No payment
work, outreach, agreements, commercial fork or commercial integration is
approved. Keep provider choices configurable behind the existing interfaces
so future licensed services need no change to the HomeFX identity. R7 stands.

### Original HomeFX identity

Design an original cinematic interface with poster rows and familiar
streaming-style navigation. Use invented examples, original or rights-cleared
artwork and appropriately licensed metadata. Across source, fixtures, UI,
archives, guides and public materials, exclude third-party branding, copied
screens, distinctive layouts, extracted assets, logos, proprietary fonts
and branded demos. Use names only for necessary factual compatibility or
legal references. Never imply endorsement or partnership.

Arctic Zephyr Reloaded is a personal compatibility reference. Respect its
noncommercial terms. Do not use it as a commercial fork base. Third-party
skin material requires separate review and explicit rights for the intended
use. See the [bounded audit](security.md#brand-and-release-review).

### Offline viewing sequence

Defer managed downloads. First extend the [authorized local trial](playback-plan.md#phone-airplane-mode-check)
to the Galaxy S23 after separate approval. Keep the existing device and
service gates. Future offline viewing belongs in Video, with an optional
My List shortcut under R10. This direction supersedes immediate download
implementation and leaves the earlier synthetic experiment outside main.

## 2026-12-31 — Search to Video and cinematic Home

The owner approved A2, B2 and C2 together. These extend R10 and R11.

- **A2** — One Search tab. Match titles locally as the viewer types. Only
  an explicit Search Trakt action sends a query. Retain query, filter,
  results and focus within the current interaction. No persistent history.
- **B2** — Selecting a result opens details. Require an aired episode
  choice for a series. Let the viewer request personal sources through
  Video, then choose a source and resume or start over. No automatic
  playback. A metadata match alone provides no playback rights.
- **C2** — Keep the four tabs in order. Use an original cinematic layout
  with a featured title, poster rows and clear remote focus. Preserve
  independent Video access and existing widgets. Compare performance
  and navigation with the baseline before accepting the redesign.

The [offline plan](skin-plan.md#unified-search-and-return) uses fabricated
data. Account, provider, artwork, device and release checks still apply.
