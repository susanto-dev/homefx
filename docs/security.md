# Security design

HomeFX Preview uses synthetic data without account login or service requests.
Watched overrides and demo list selections stay local. The separate
[Development Video](development-video.md) supports explicit Trakt authorization
and read-only access to personal lists and progress. The
[Development Test program](development-device-test.md) uses another profile for
account diagnostics. Neither enables remote list or history edits, Real-Debrid
access or playback. Never package a user profile.

Development builds include public client settings without a shared client
secret or user token. The profile token database uses
owner-only directory/file permissions on POSIX systems and fails closed on other
platforms. Android/Kodi SQLite and permission support still need device testing. Tokens and device prompts
have redacted object representations; public failures omit raw transport/response
details. This does not sanitize an arbitrary caller that logs request arguments.

Trakt and the inactive Real-Debrid integration use durable refresh claims.
One invocation claims the token pair and clears it from the active row before
dispatch. Only the matching owner and generation can complete an unexpired
claim. A successful rotation installs the new pair. Disconnect or a replacement
login invalidates a stale completion.

If the local request limiter blocks refresh before opening a connection, the
owner can restore the unused grant with its original expiry. This advances the
generation and ends the attempt without an automatic retry. A remote HTTP 429,
an uncertain dispatch or an expired claim still requires reauthentication.
Connected I/O has a shorter budget than the claim lifetime. Socket timeouts
cannot interrupt operating-system DNS resolution. Late responses cannot
restore an expired claim.

The store is not encrypted and is not a vault against other code running as Kodi.
Local disconnect clears active rows; secure-delete is best effort, not guaranteed
forensic erasure from filesystem snapshots/backups. Local disconnect does not
revoke authorization at the service. Do not export profile files. Preview
does not create a token database.

Validate remote responses, bound requests and caches, retain TLS verification, handle
rate limits and cancellations, and avoid duplicate watch-history writes. Read-only
metadata access and Trakt write actions have separate acceptance criteria.

Before release: review dependencies and exact licences, scan source/history for
secrets, inspect packaged bytes, and record scanner coverage and failures. Original
artwork may be shipped; third-party skins/art/code require a separate provenance and
compatibility review. Design for content users are authorized to access.

## Automated checks and manual triage

`Security scans` runs on main pushes, PRs targeting main, manual dispatch, and
Mondays at 01:23 UTC (09:23 Asia/Kuala_Lumpur). GitHub scheduled jobs can be delayed;
public-repository schedules may be disabled after prolonged repository inactivity.
The existing GitHub-managed CodeQL configuration remains separate and unchanged.

On documentation-only changes selected by the workflow, the Python job
validates the inventories and skips the vulnerability scans. Scheduled and
manual runs include the full scans. Bandit scans add-on and build Python.
pip-audit queries published advisories for `requirements.txt` (currently no
third-party runtime Python packages) and the pinned security, build and
quality tools, including their declared transitive dependencies. Audit
packages are development-only and excluded from the Kodi ZIP. These checks do not
scan Kodi/Android, undocumented dependencies, or transitive GitHub Action packages.
Action commit pins still require manual provenance/advisory review. Audits are not
licence-compatibility reviews or a guarantee of vulnerability absence.

JSON reports are retained for seven days and counts appear in the run summary.
Any Bandit or pip-audit finding or scanner failure fails the check. Independent
scans still run and reports are uploaded. A missing or skipped report is not a
clean result. Review the
run promptly, assess affected code/version and exposure, then make a manual fix or
record a narrow justified exception. Re-run to verify. Never suppress everything
just to get a green result. Do not paste credentials or private data into issues.

No workflow creates issues, suggestions, remediation PRs, or commits. No Dependabot
version-update configuration is installed. Keep Dependabot alerts enabled if desired,
but disable **Dependabot security updates** in repository security settings to prevent
its separate automatic PRs. The owner confirmed Dependabot security updates were disabled on 2026-11-12.
The integration could not independently read that setting (HTTP 403); no further
setting change is needed based on the owner confirmation.

Initial local scan: three XML-parser findings in tools/package.py (B405 and two B314).
They concern parsing the checked-in manifest and the generated ZIP manifest.
The manually reviewed fix uses defusedxml for both source and ZIP readback,
rejects DTDs/entities, and bounds source manifest reads to 1 MiB. Regression tests
cover malicious source and archive readback. No warning suppression was added.
The initial tool dependency audit reported no known vulnerabilities.
defusedxml is PSF-licensed, development-only, and already included in the audited
tool inventory. It adds no paid service or Kodi runtime dependency.

No paid scanner subscription is introduced. Bandit and pip-audit are Apache-2.0
open-source tools used only in development. Public standard-runner compute is free;
account artifact-storage limits still apply. Tool upgrades and licence reviews are
manual. The development inventories pin versions and reviewed package hashes. Installs use
`--require-hashes --only-binary=:all:`. Ruff adds fatal Python lint checks; see
[tooling licences and checker limitations](tooling-licenses.md).


## External Action pins and update discovery

Every external `uses:` in `.github` must use a full 40-character commit SHA.
Local Actions must reside under `.github` and are inspected too. Docker-style
Action references are currently rejected rather than treated as commit-pinned.
The guard reads YAML including reusable workflow references, not comments.
Pages publication runs the local guard before building. Security scans run guard
failure fixtures, then online discovery on main pushes, manual runs and the same
weekly schedule. PR runs use only offline validation, with no API token passed to
PR code. Nested upstream composite Actions and reusable workflow references are
recursively inspected at the pinned commits during online runs.

The pinned Pages wrapper formerly delegated to a floating upload-artifact tag.
It was replaced with a local tar step and a directly SHA-pinned official uploader.
No upstream implementation code was copied into the repository.

`action-audit` reports contain each pin, latest stable release tag/resolved commit,
and whether the release is ahead, behind or divergent. Annotated tags are resolved
to their commit. Missing release metadata is labelled for manual tag review;
network/parse failures or unpinned dependencies fail the job. New releases alone
are informational, never automatic approvals or updates. Review changelogs, source,
provenance and compatibility before manually changing any SHA, then run checks.
Reports are retained seven days. No write token, automatic PRs or fix operation.

Local commands (install tools/security-requirements.txt first):
`python tools/action_audit.py` and `python tools/action_audit.py --online`.
Online mode optionally accepts GH_TOKEN for authenticated GitHub API reads.
Never log that value. The checker covers nested uses, not bundled libraries,
runtime downloads or the runner image. SHA pinning protects against moved tags;
it does not prove an Action is trustworthy or free of vulnerabilities.

## Transport and session boundary

The standard-library transport uses fixed HTTPS hosts, default certificate/hostname
verification, strict route/header/body allowlists and no environment proxies or
redirect following. It bounds JSON bytes/nesting/numeric values, rejects duplicate
keys and nonfinite numbers, and does not expose raw service failures. Socket I/O
shares a deadline; cancellation is checked between blocking operations. DNS duration
remains OS-bound, so actual cancellation/load behavior must be measured on TV.

[Offline TLS tests](../tests/test_transport_tls.py) exercise both the Trakt
and inactive Real-Debrid transports over local socket pairs. Both accept a
temporary certificate trusted for its subject alternative name, `service.invalid`.
Both reject an untrusted certificate and a trusted certificate for the wrong
host before sending HTTP headers. Runtime trust settings stay unchanged.
Live service and Android/Kodi TLS behavior still need separate verification.

Session reads check credential generation around remote calls and cache hits. A
401 clears only the generation used by that request, never a newer account. Conditional
login installation prevents stale login completion from restoring a disconnected or
replaced session. No data call is retried automatically. Library cache entries are
copied and bounded to invocation memory; local library disconnect clears them, while
external account changes are noticed on the next access. No background worker or
private persistent metadata cache is introduced. Preview keeps live account
actions disabled even with manually installed profile files.

The candidate channel remains a CI review artifact. The separate experimental preview
channel is included in the Pages deployment on merge. SHA-256 checks verify index/package
bytes but are not signatures or a substitute for trusted HTTPS publication. Source-controlled
release inventories preserve retained versions; checks reject removal, replacement and
current packages that differ from the reviewed archives. Postdeployment HTTP verification
compares the exact uploaded artifact. Installation, upgrades and rollback still need TV tests.

## Private selections and explicit action contracts

Optional account preferences store only bounded selected-list IDs under a SHA-256
namespace derived from the verified user UUID. They use a separate owner-private
SQLite file, never tokens, titles, watch history or a copy of account settings.
The hash is not encryption or anonymization. The profile remains sensitive and
must not be shared. Library disconnect clears all saved choices in that local
profile, even if account identity was never fetched; it does not contact Trakt.
Credentials are invalidated before preference clearing. A persistent preference
epoch rejects delayed saves from before that clear, so an in-flight selection
cannot restore choices after disconnect.

The stable UUID is rechecked after token-generation changes before restoring choices.
Missing or malformed identity fails closed; mutable usernames are not a fallback.
Cache keys include library identity, credential generation and local action revision.
Compound reads reject changes during the operation. These checks protect invocation
isolation, not arbitrary code already running as the Kodi user.

Explicit action contracts permit one mark-watched history addition or a movie addition
to an owned list. Liked-list status is not permission to write. Validated input precedes
refresh or network work; no mutation callback is configured in the preview. Calls are
never queued or automatically retried. A timeout or malformed response can hide a
successful remote action, so the result stays uncertain and local watched state is
not changed. Reconcile service state before any manual retry; repeated history plays
can create duplicate records. Remote history deletion is not implemented.
Same-session reads are blocked while an action is pending, and cache revisions
change both before the request and at completion, including response loss. This
prevents a concurrent read from keeping pre-write state cached after the result.

## Readiness report and account-flow UI boundary

The on-demand Device readiness screen exposes only allowlisted, bounded local version
and capability fields. It runs before profile loading and does not read secrets,
account configuration or private lists/history. It neither logs nor writes a report,
contacts a service, nor tests playback. Prefer these safe fields over a full backup.

The account-flow controller sends a user code only to its explicit display
callback, never diagnostics. Device codes/tokens are not returned in flow outcomes.
Replacement/disconnect confirmation is tied to observed credential generation; a
changed session cannot be overwritten by a stale confirmation. Local disconnect does
not revoke remote authorization or erase backups, and cleanup failure is not success.

Repository-candidate verification is a read-only integrity check, not a source-trust
or malware guarantee. PR checks run on creation, update, reopening and promotion;
they upload only candidate/report artifacts and have no public-comment operation.

## Provider credentials and resolved links

The inactive Real-Debrid open-source grant receives user-bound client credentials
after consent. These secrets are not bundled public application credentials. The Kodi preview does not construct provider storage or enable account access. The
inactive provider stack includes a separate private store, durable refresh claims and
bounded transport; their Android behavior and live service recovery remain gates.

Resolved URLs are sensitive. Error messages and representations omit response bodies,
source links, filenames and tokens. URL syntax checks reject credential-bearing and
local-address forms; they do not resolve DNS or constrain subsequent redirects. Live
network/player adapters must enforce destination policy. Explicit resolution is one
attempt with no retry after an uncertain response, and no Remote Traffic option.

The provider store uses a separate realdebrid directory and validates private regular
files, record state and clocks. It is unencrypted and cannot protect secrets from
other code running as Kodi or from copied backups. Conservative interrupted-refresh
recovery clears active material and requires reauthorization. Session errors and
representations omit account secrets and resolved links. The API transport never
follows redirects or opens returned media URLs; source/player destination validation
remains a live-integration gate.


## Shared request budgets

The request limiter stores only provider names, attempt timestamps
and cooldowns in a separate private SQLite file. It stores no account IDs, credentials,
queries or history. Real-Debrid reservations cap attempts at 250 per rolling 60 seconds
within one local profile; Trakt shares server-provided 429 cooldowns without guessing
a numeric quota. Both transports can use the limiter, but the preview creates neither
accounts nor limiter storage. Independent devices/profiles are not coordinated.

Atomic reservations count attempts even if I/O later fails. Local blocks do not issue
requests or extend cooldowns; no sleeps, queues or automatic retries are introduced.
Retry-After values are bounded; invalid clocks, storage corruption and unsafe paths
fail closed. This unencrypted state is not a defence against code running as Kodi or
restored profile backups. Android storage and clock behavior require device validation.


## Series reads and playback observations

Complete-series joins are bounded and fail closed on incomplete or conflicting
metadata. Their watched/progress snapshots must belong to the same account generation
and data revision; errors cannot silently classify missing history as unwatched.
No persistent metadata cache is introduced.

The playback observer accepts correlated in-memory events only. It stores no media
URL or account token, performs no writes to services, and never concludes a title is
watched from an end callback. A future Kodi adapter must supply reliable attempt
identity and serialize callbacks; this module does not establish device behavior.
Widget setup and repository-version probes run before local profile loading.


## Enriched browsing boundaries

Resume enrichment and personal-calendar reads validate identifiers and date windows
before authenticated operations. Compound results must keep one account generation
and mutation revision. Request/row bounds limit enrichment; errors are not disguised
as a successful partial history. No source URLs, credentials or persistent watch data
are added to these metadata views. Transport rate-limit injection remains optional for direct development use. The
explicit account factories always attach shared provider limits. Preview
does not construct these assemblies.


## Account construction and dialog boundaries

Provider assembly validates configuration before creating private stores and performs
no network operation during construction. Imports create neither storage nor dialogs.
The explicit Trakt assembly leaves mutation requests disabled. Public client IDs and
registered redirect URIs are not proof that a registration or grant works; no shared
client-secret configuration is provided.

Device codes are intentionally shown only in the progress dialog, never stored in
profiles, public routes or diagnostics. Verification destinations are provider-specific
HTTPS locations; the adapter does not launch external URLs. Polling and waits are bounded; cleanup is attempted once and errors use fixed
diagnostics. Blocking callback responsiveness still needs device validation. Local disconnect is not remote
revocation or guaranteed erasure from backups.


The optional **Test private storage** action is separate from the read-only readiness
report. It runs only after confirmation, uses its own fresh private temporary directory
and synthetic SQLite values, and never opens account stores. Its fixed result does
not expose paths or exception text. Cleanup failure is explicit; an empty newly created
profile directory may remain. Passing does not protect against other code running as
Kodi or establish real credential lifecycle safety.

## Storage checks (0.13)

See [local storage boundaries](storage-boundaries.md) for per-operation path checks,
strict persisted-state validation, migration compatibility and fail-closed errors.
Concurrent path replacement by same-user code remains outside this boundary.

## Declared dependency consistency

The offline inventory guard runs before CI dependency installation and rejects
unsupported or conflicting pins/hashes in the four reviewed requirements files.
It does not resolve dependencies, verify hashes against PyPI or determine whether
packages are safe. Existing pip hash enforcement, advisory scans and manual update
triage remain necessary. GitHub's dependency graph already detects the declarations;
see [inventory scope and settings](dependencies.md). No automatic update PRs are
enabled by this batch.

### Compare the GitHub dependency graph with main

The **Compare the scheduled dependency graph** step runs only in the weekly
`Security scans` workflow on HomeFX `main`. It downloads GitHub's software bill of materials
(SBOM) to a temporary file using read access, unsets `GH_TOKEN` before the
offline comparison and removes the file on exit. It neither logs the raw
export nor uploads it as an artifact.

An inventory difference produces a warning for manual review. Check for
warnings even when the job passes. A failed download, invalid export or
comparison error fails the job. These outcomes are independent of the
Bandit and pip-audit gates.

Use a clean checkout of the default branch and the pinned security tools.
Save a fresh SBOM outside the checkout. Only the export requires network access.

```sh
snapshot=$(mktemp)
gh api repos/susanto-dev/homefx/dependency-graph/sbom > "$snapshot" &&
  python tools/check_sbom.py "$snapshot"
```

The offline comparison checks Python package versions by normalized name
and workflow Action pins. Exit 0 means the inventories match, 1 indicates
differences and 2 indicates an input or check failure. For graph-only entries,
inspect the reported zero-based index in the SPDX `packages` array inside
`sbom`. Compare differences with the actual
manifests at the reviewed commit and repeat the export after a merge.
A match establishes neither graph freshness nor advisory coverage.

On 28 December 2026 the export for HomeFX included both filelock 4.2.10
and 4.3.0. At `0ce5a5e`, the security inventory pinned only 4.3.0.
The older entry appeared only in the graph. The [security run](https://github.com/susanto-dev/homefx/actions/runs/52211196150)
reported no advisories across 32 tooling dependencies. The review could
not read Dependabot, code scanning or secret scanning alerts (HTTP 403).
Those alert counts remain unknown. Review them separately with authorized
access before concluding that there are no outstanding alerts.

## December 2026 tooling maintenance

The [7 December weekly scan](https://github.com/susanto-dev/homefx/actions/runs/47795355940)
failed its final gate because the tooling audit reported 30 advisories for
`filelock==4.2.10`. Bandit and the empty Kodi runtime dependency audit passed.
The scan correctly failed; this was not a skipped scan or a flaky test.
New advisories were published after the previously successful merge-time audit.

The targeted update pins `filelock==4.3.0`, which addresses all 30 reported
advisories (one lists 4.2.12 as its fix and the other 29 list 4.3.0). For example,
[GHSA-69rv-9gxw-r2jh](https://github.com/advisories/GHSA-69rv-9gxw-r2jh)
describes unsafe lock handling in shared writable directories. This does not
establish that HomeFX was exploited. Filelock is a transitive audit-tool/cache
dependency, not a Kodi runtime dependency, and is absent from add-on ZIPs.
No advisory is ignored or scan gate relaxed.

Both replacement wheel/source hashes were checked against downloaded PyPI release
bytes. [Filelock 4.3.0](https://pypi.org/project/filelock/4.3.0/) retains the MIT
licence and supports Python 3.11 or later. No new dependency, service subscription
or paid scanner is introduced. Future scans must continue to query current
advisories; a clean run is time-specific, not a guarantee of vulnerability absence.

## Brand and release review

On 30 December 2026 the widget guidance was checked against the
[original design decision](decisions.md#original-homefx-identity). Use the
current skin or browse HomeFX folders directly. Keep the [version and
licence record](widget-mvp.md#skin-source-and-license-evidence) for
compatibility. An inspected package is neither a prerequisite nor a grant
of reuse rights.

A local build with fabricated Development settings contained 466 files
and 9,155 ZIP members across 228 package copies. A case-insensitive search
of names and contents for the reference skin, a maintainer and the shortcut
add-on, the Kodi mirror and the two optional source repositories found
one matching member. Development Video's `development_info.py` recognizes
the active skin locally to report its version. None of the 112 retained
ZIPs matched. This text check cannot establish artwork provenance or
clear redistribution rights.

On 29 December 2026 the review of main at `841ea7a` covered 639 tracked
files including tests, fixtures and skin XML, all 4,454 members of 111
retained ZIPs, and a default local build of 456 files with 8,950 ZIP
members across distribution paths. The build excluded optional Development
configuration. The separate [Video changes](https://github.com/susanto-dev/homefx/pull/262)
affect tests, offline tools and plans only.

- Searched filenames and decoded text for a bounded set of entertainment
  service names, inline images, SVG, embedded fonts and long encoded
  strings. Six uses of a branded layout label appeared across five guides.
  Public checks found two in `install.html` and one in `widgets.html`.
  After [#285 deployed](https://github.com/susanto-dev/homefx/actions/runs/52605674218),
  both public URLs returned HTTP 200. The two install references and one
  widget reference now say “vertical multi-widget”. Neither page contained
  the former label. The skin version, provider
  setup names and optional dependency in the Umbrella review are factual
  compatibility references. No endorsement is intended.
- Grouped binary content by SHA-256 and visually inspected all four distinct
  PNGs. The striped poster, fanart and former square icon trace to
  `c4286e1`. The house and TV icon dates to `cff39d2`. No matching
  branded label, bundled fonts or copied interface captures were found
  in the inspected packages. The [artwork evidence](licence-review.md#evidence-still-required)
  still needs creation and rights records. This check cannot determine
  authorship or clear trademarks. The [artwork candidate](tmdb-artwork.md)
  stays blocked while its attribution requires third-party branding.
- Verified all retained hashes. The inventory used 24,069 of 65,536 bytes,
  111 of 128 records and 30,554,073 of 67,108,864 ZIP bytes. The largest
  ZIP was 334,563 bytes against 16 MiB. The default site used 61,746,474
  of 134,217,728 bytes, 456 of 536 files and 462 of 544 filesystem entries.
  A separate local retention rehearsal with fabricated Development settings
  packed and unpacked the corrected guides with the existing inventory.
  The site used 462 files and 62,737,077 bytes. The tar used 469 of 544
  members and 63,621,120 of 134,217,728 bytes. Its repository inventory
  used 25,288 of 65,536 bytes. Live configuration may differ.
  Reserve one revert record per
  changed add-on and check byte limits before grouping reviewed changes
  into a Preview milestone. These guide edits consume no package slot.

On 29 December at `1da4270`, a repeat check of 654 tracked paths and
the contents of all 112 archives found no matches for the former label,
five other streaming service names, inline image URLs or embedded CSS
font declarations. Files containing null bytes outside ZIP containers
and within their members yielded the same four distinct PNGs. This
bounded text and binary check cannot detect every visual imitation.
The ZIPs used 30,888,791 bytes, with a maximum of 334,718. The preceding
deployment verified 466 public files totalling 63,407,670 bytes.
Keep one of the 16 remaining records available per changed add-on.

Keep earlier grants, hashes, URLs and history intact. If retained content
is disputed, document the affected versions and seek a rights decision
before changing distribution. Prefer a corrected new version where permitted.

For changes at a trust boundary, require focused regression evidence for
that boundary. Review provenance and pinned dependencies, secret exposure,
TLS and response validation, untrusted input, account separation, private
storage, redaction and update integrity using existing checks and manual
triage. On `841ea7a` run 52509614819 reported 32 tooling dependencies,
zero advisories and zero skipped. The runtime inventory was empty. The SBOM
included all 32 pins and five Action commits plus the previously recorded
stale filelock entry. Dependabot, code scanning and secret scanning alert
reads returned HTTP 403. Their findings remain unknown.
