# Packaging and preview releases

The [current package limit](release-preparation.md#package-limit-and-rollback)
is 128 across both add-ons. Earlier capacity reports below use the limits
in effect at each publication.

## Verified publications through PR #98

Each linked Pages run built and deployed the listed merge, then compared
every public file with the uploaded artifact. The counts cover the whole
site, including the separate Development downloads. See the
[release notes](recent-releases.md) for changes to each version.

| Preview | Published merge | Pages run | Public files | Bytes |
|---|---|---|---:|---:|
| 0.17.34 | [#90](https://github.com/susanto-dev/homefx/pull/90) `053f055` | [51133723737](https://github.com/susanto-dev/homefx/actions/runs/51133723737) | 210 | 21,439,148 |
| 0.17.35 | [#91](https://github.com/susanto-dev/homefx/pull/91) `1ba4f98` | [51139898232](https://github.com/susanto-dev/homefx/actions/runs/51139898232) | 214 | 22,078,526 |
| 0.17.36 | [#93](https://github.com/susanto-dev/homefx/pull/93) `60cceba` | [51151665261](https://github.com/susanto-dev/homefx/actions/runs/51151665261) | 218 | 22,716,117 |
| 0.17.37 | [#94](https://github.com/susanto-dev/homefx/pull/94) `3edfca5` | [51155987325](https://github.com/susanto-dev/homefx/actions/runs/51155987325) | 222 | 23,353,754 |
| 0.17.38 | [#95](https://github.com/susanto-dev/homefx/pull/95) `04662e9` | [51176894121](https://github.com/susanto-dev/homefx/actions/runs/51176894121) | 226 | 23,993,166 |
| 0.17.39 | [#96](https://github.com/susanto-dev/homefx/pull/96) `2307dc3` | [51180355995](https://github.com/susanto-dev/homefx/actions/runs/51180355995) | 230 | 24,635,689 |
| 0.17.40 | [#97](https://github.com/susanto-dev/homefx/pull/97) `f6c3a25` | [51188939380](https://github.com/susanto-dev/homefx/actions/runs/51188939380) | 234 | 25,277,699 |
| 0.17.41 | [#98](https://github.com/susanto-dev/homefx/pull/98) `bb0a1ea` | [51192513981](https://github.com/susanto-dev/homefx/actions/runs/51192513981) | 238 | 25,919,263 |

[PR #89](https://github.com/susanto-dev/homefx/pull/89) introduced 0.17.34 at
`efff314`. Its [Pages run](https://github.com/susanto-dev/homefx/actions/runs/51133692064)
was cancelled. The #90 merge kept the same add-on sources, inventory and
ZIPs. [PR #92](https://github.com/susanto-dev/homefx/pull/92) at `ebf0ee7`
[verified 0.17.35 again](https://github.com/susanto-dev/homefx/actions/runs/51142384236)
with the same file and byte counts.

At #98, the [capacity report](release-preparation.md#check-available-capacity)
showed **55 of 56 packages**, 12,211,557 archive bytes and 11,917 inventory
bytes. Check capacity again before adding a package. Preview remains
synthetic and repository 0.2.0 is unchanged. Live service behavior and
[TV acceptance](testing-on-tv.md) still need separate checks.

## Source checkpoint after PR #87

[PR #87](https://github.com/susanto-dev/homefx/pull/87) merged at
`dcf9fb7` with Preview 0.17.33 and repository 0.2.0. The change allows
15 minutes for each validation job. The [Pages run](https://github.com/susanto-dev/homefx/actions/runs/51124980506)
verified 206 public files (20,802,803 bytes).
The [capacity report](release-preparation.md#check-available-capacity) verified
47 of 56 package records, 9,664,761 ZIP bytes and 10,181 inventory bytes.
The [TV checklist](testing-on-tv.md) tracks device acceptance separately.

- [Preview build and verification](#build-and-verify) and [publication checks](#publication-and-http-verification)
- [Release archive through 0.17.24](release-archive.md) and [0.17.24 verification incident](#december-2026-maintenance-retain-01724)
- [0.17.25 through 0.17.30](recent-releases.md)
- [0.17.31 membership](#selected-title-membership-01731), [0.17.32 search](#filtered-local-catalogue-search-01732) and [0.17.33 progress views](#three-movie-progress-views-01733-candidate)

## Release checkpoint after PR #83

[PR #83](https://github.com/susanto-dev/homefx/pull/83) merged at
`6008df35c1665ec4c3f3e21a637c1459c74b77f3` with Preview 0.17.32 and
repository 0.2.0. [Publication](https://github.com/susanto-dev/homefx/actions/runs/51111911974)
verified **202 public files (20,171,387 bytes)**. Validation, CodeQL,
security and configuration checks passed. The #81 deployment was
superseded and the #82 Pages run was cancelled.

Preview remains synthetic. The separate Development Video
ZIP includes [filtered local search](selected-catalogue.md). Its displayed
version stays at 0.1.0. Check the complete SHA-256 filename and installed
build information before the [one-row TV check](testing-on-tv.md).

### Capacity after PR #83

At this merge the [capacity report](release-preparation.md#check-available-capacity)
verified **46 of 56 package records**, 9,349,481 of 67,108,864 archive bytes
and 9,964 of 65,536 inventory bytes. [PR #78](https://github.com/susanto-dev/homefx/pull/78)
raised only the count limit. The full configured rehearsal at the 0.17.30
baseline used 249 of 256 artifact members. Check each proposal and repeat
the rehearsal after layout changes. Preserve every ZIP, URL and checksum.

## Release checkpoint after PR #74

| Evidence | Result |
|---|---|
| Merged source | [PR #74](https://github.com/susanto-dev/homefx/pull/74) at `88b75a56a0ccfb15de091587fafc003c1d55bf68` includes Preview 0.17.30 and repository 0.2.0 |
| Verified publication | [PR #71 publication](https://github.com/susanto-dev/homefx/actions/runs/50964634442) verified 190 files for 0.17.29 at `dae9cf3b510eeb54537943e0cd7c637176699adc` |
| Verified publication | [PR #74 publication](https://github.com/susanto-dev/homefx/actions/runs/51079266185) built, deployed and [verified 194 public files](https://github.com/susanto-dev/homefx/actions/runs/51079266185/job/157734051302) (18,904,796 bytes) for 0.17.30 |
| Pending | [TV acceptance](testing-on-tv.md) of the current widget journeys |

Validation, CodeQL, security and configuration preflight passed on the #74 merge.

### Capacity decision

At #74, `python tools/release_capacity.py` reported **44 of 48 packages**,
8,719,951 of 67,108,864 archive bytes and 9,530 of 65,536 inventory bytes.
That checkpoint left four records free under the previous limit. The
[capacity review](release-preparation.md#package-limit-and-rollback)
subsequently increased the limit without pruning history.

## Release history

The records below describe individual changes at the time of preparation or
verification. See the [readiness summary](backlog.md) for later publication
evidence and the remaining TV checks.

## Build and verify

`python tools/package.py` creates a local video ZIP and SHA-256 sidecar. Runtime
files are allowlisted; version comes from addon.xml. Fixed timestamps and ordering
support repeatability in the same toolchain. Inspect the source revision, notices,
scan coverage and package hashes before merging. Preserve explicit pending device
gates rather than describing a cloud build as a successful Kodi installation.

`python tools/repository.py --retain-manifest releases/inventory.json` builds a local
candidate under `dist/repository`, including both current packages, addons.xml,
SHA-256 markers and retained archives. Its CANDIDATE.txt distinguishes this review
artifact from the public preview. Verify it with
`python tools/verify_repository.py dist/repository`.

`python tools/build_site.py` stages a complete site, including the verified preview
repository at `repository/`, its CHANNEL.txt notice, and root bootstrap/video ZIPs
with sidecars. The root ZIPs must exactly match the indexed packages. It uses
`releases/inventory.json` by default when present. Verify the embedded tree with
`python tools/verify_repository.py dist/site/repository --channel preview`.
Builders accept fresh or byte-identical destinations and refuse differing output;
use a fresh directory for changed source. Failed staging does not replace the site.

Kodi's repository manifest uses SHA-256 index and ZIP verification, checked against
the [official repository guide](https://kodi.wiki/view/Add-on_repositories) and
[Kodi 21.2 implementation](https://github.com/xbmc/xbmc/blob/21.2-Omega/xbmc/addons/Repository.cpp).
These checks detect corruption, not authenticity if hosting is compromised. HTTPS,
reviewed source and restricted deployment permissions remain trust boundaries; no
package-signing infrastructure or upstream code reuse is claimed.

## Immutable release history

`releases/inventory.json` is the reviewed local history. Each record contains exactly
`id`, `version`, relative `path` and `sha256`, within a schema-1 object with `packages`.
Both current package versions must be present and byte-identical to fresh builds.
Run `python tools/release_history.py releases/inventory.json --base-ref BASE_SHA`
against the reviewed base revision. CI compares prior records so removing or changing
an existing identity, path or hash fails. An initial base without an inventory has no
prior records to compare. No build downloads or executes retained archive code.

Retain every recorded version at its immutable path. Only current versions enter
addons.xml; older packages do not become update targets. Publish the complete staged
site, never an index assembled separately from its packages. Conflicting bytes at an
existing version require a new version, not replacement. History checks establish
consistency, not independent source approval or provenance.

The limits are 64 KiB for the inventory, [128 package records](release-preparation.md#package-limit-and-rollback)
including current versions and 64 MiB of retained ZIP input. Individual
package and content limits also apply. Stop for review at a limit. Never
prune history silently. The generated `release-inventory.json` describes
the complete tree. A manual downgrade still requires profile and saved
widget compatibility checks, especially after migrations.

## Publication and HTTP verification

Publish preview builds and deploys `dist/site` on main pushes or manual dispatch from
main. PR events validate without deploying. Build access is read-only; deployment
alone receives Pages write and OIDC permissions. External Actions use reviewed full
commit SHAs, and Python tooling installs use pinned artifact hashes. Runner images
and package registries remain external inputs. Weekly discovery produces reports for
manual triage, not automatic update PRs or discussion comments. GitHub-managed
security checks may independently annotate PR findings; these workflows do not post
comments. The deployment guard rejects a run that no longer matches current main.
Do not rerun historical deployment workflows predating that guard.

The postdeployment check uses the exact downloaded Pages build artifact, not a fresh
rebuild. `tools/unpack_site.py` rejects unsafe archive members, bounds reads and
validates the complete site before making a new staging directory available. It never
executes archived files or uses unrestricted extraction. Then
`python tools/check_published.py PATH_TO_EXTRACTED_SITE` verifies
local topology, repository and root-package equivalence, then compares every expected
file byte-for-byte over HTTPS at `https://susanto-dev.github.io/homefx/`. Redirects,
HTTP failures and mismatches fail the check. It does not enumerate unexpected remote
files. Propagation failures need investigation and an explicit rerun; a successful
check proves HTTP integrity only, never Kodi installation, updates or playback.

The page exposes repository-first instructions, manual video download, SHA-256
sidecars and the existing MIT notice. It uses no accounts, analytics or external
assets. Public GitHub Pages and standard public-repository runners require no paid
plan; account quotas still apply. No custom domain, paid service or larger runner is
provisioned. Development tooling is separate from the standard-library-only add-on.

## Repeatability and acceptance

`python tools/check_reproducibility.py` creates two isolated complete site/candidate
builds using the reviewed inventory. It verifies both repository channel types,
compares all paths and bytes, and confirms root bootstrap/video archives and sidecars
match the repository packages. Validation runs under Python 3.11 and 3.12 independently;
it does not establish cross-toolchain byte identity, signatures or provenance.

The official Kodi add-on checker remains an explicit coverage gap; project manifest,
XML and archive validators do not substitute for it. Fresh repository installation,
video installation, upgrade, offline behavior, checksum rejection and rollback remain
pending on the actual device; follow [TV testing](testing-on-tv.md). Account activation,
playback, subtitles, resume and scrobbling require separate evidence and are not enabled
by publishing this synthetic channel.


## December 2026 maintenance: retain 0.17.24

PR #59 merged as `45e8bb857d34f202a3a8590a2c1f31b10743f067`.
[Validation](https://github.com/susanto-dev/homefx/actions/runs/46458774089),
merge-time Security, configuration and CodeQL passed. Its
[publication run](https://github.com/susanto-dev/homefx/actions/runs/46458774606)
built and deployed successfully, then failed published-byte verification on an
HTTP 503 for the root `plugin.video.homefx-0.17.0.zip`. No byte mismatch was reported.
The one-day uploaded Pages artifact is no longer available, so that full original
comparison remains unverified; the failed run must not be described as green.

On 10 December, fresh read-only requests matched 157 hosted files totaling
13,909,464 bytes against the verified repository reconstructed from retained
archives: all 81 repository files and 76 root ZIP/checksum aliases. All 38 packages,
including current video 0.17.24, repository 0.2.0 and the formerly failing ZIP,
matched exactly. This excludes landing/guide pages and Development downloads and
does not replace full verification against the original deployed artifact.
No reproducible verifier defect was found; strict checks and no-retry behavior stay.

The maintenance change updates only a development-tool dependency and evidence
records. No add-on version bump, new archive, runtime change or credential migration
is needed. Normal merge-triggered publication rebuilds the site and runs its complete
artifact-based verifier. Existing video 0.17.24 / repository 0.2.0 and all 38 archive
records/bytes remain immutable. Development package bytes also remain unchanged
when the existing public configuration is unchanged. No workflow dispatch or
independent deployment is performed. A new publication failure must be investigated.
There is no new TV test or add-on reinstall required solely for this maintenance.

## Development Video changes alongside Preview 0.17.25–0.17.30

Each version adds one immutable Preview archive and retains repository 0.2.0.
Keep existing profiles, accounts and widgets. Live results, timings and TV
navigation remain unverified. See the publication checkpoint above.

## Long-list navigation (0.17.25)

[Release record](recent-releases.md#long-list-navigation-01725)

## Combined movie progress (0.17.26)

[Release record](recent-releases.md#combined-movie-progress-01726)

## Episodes across selected lists (0.17.27)

[Release record](recent-releases.md#episodes-across-selected-lists-01727)

## Selected show progress (0.17.28)

[Release record](recent-releases.md#selected-show-progress-01728)

## Selected list catalogue (0.17.29)

[Release record](recent-releases.md#selected-list-catalogue-01729)

## Selected title dates (0.17.30)

[Release record](recent-releases.md#selected-title-dates-01730)

## Selected title membership (0.17.31)

[PR #80](https://github.com/susanto-dev/homefx/pull/80) merged at
`77b4bc70bf0acadff9f5e4dd998e55fc85cc6ced`. [Publication](https://github.com/susanto-dev/homefx/actions/runs/51101399060)
verified 198 public files (19,537,213 bytes).

Development Video adds [Only in one list and Show containing lists](selected-catalogue.md).
From a catalogue title, open each matching selected list in full or in pages.
The inactive Real-Debrid path also checks that link resolution uses the
expected account generation. Live playback remains disabled.

Public Preview stays synthetic. Earlier archives and repository 0.2.0 remain
available. TV acceptance of the membership views remains pending.

## Filtered local catalogue search (0.17.32)

The [#83 checkpoint](#release-checkpoint-after-pr-83) confirms publication.
TV navigation and live search results still need device evidence.

Development Video adds [filters and folder actions](selected-catalogue.md)
to local title matching. Use movie, show and list-count groups, page within
matches and open containing lists or a show's seasons. Only the season action
reads watched progress. Public Preview stays synthetic. The release retained
previous versions and repository 0.2.0.

## Three movie progress views (0.17.33 candidate)

Development Video adds watched movies, released unwatched movies without a
partial pause and undated unwatched movies for [one list](movie-progress.md)
and [across selected lists](combined-movies.md). Both pickers offer paged
browsing. These views read Trakt history. Public Preview stays synthetic.
[PR #85](https://github.com/susanto-dev/homefx/pull/85) merged with one new
Preview archive and retained the earlier versions and repository 0.2.0.
The [#87 checkpoint](#source-checkpoint-after-pr-87) confirms publication.
Live results and TV navigation still need device evidence.

## Earlier release records

The original headings below link directly to each entry in the
[release archive](release-archive.md). They also keep existing bookmarks
working. Return to the [publication table](#verified-publications-through-pr-98).

### [Verified 0.17.0 publication]

### [Verified 0.17.1 publication after configuration preflight]

### [Observed repository publication]

### [Local preparation]

### [Confirmed repair publication and follow-up]

### [Read-only list journey preparation (0.15.0)]

### [Account-bound widget preparation (0.16.0)]

### [Verified 0.16.0 publication and journey validation]

### [Episode watch-progress preparation (0.17.0)]

### [Navigation and standalone packaging repair (0.17.1)]

### [Environment configuration preflight]

### [Concurrent local-edit repair (0.17.2)]

### [Kodi 21.2 Python target alignment]

### [Installation guide on the existing Pages site]

### [Verified installation guide publication after PR 27]

### [0.17.3 diagnostic candidate]

### [0.17.4 directory setup candidate]

### [Development test ZIP in the existing source]

### [Published 0.17.5 activation-address compatibility repair]

### [Verified 0.17.6 publication and device follow-up]

### [0.17.7 joined video entry candidate]

### [0.17.8 Development video candidate]

### [Verified Development video delivery after PR #37]

### [0.17.9 source and artwork proposal]

### [0.17.10 list-description proposal]

### [0.17.11 inactive artwork-cache proposal]

### [0.17.12 selected-list movie-progress proposal]

### [Native Kodi identity proposal (0.17.13)]

### [Selected-show unwatched proposal (0.17.14)]

### [Development-only demo packaging cleanup]

### [Widget MVP setup proposal (0.17.15)]

### [Selected-show progress proposal (0.17.16)]

### [Account-wide Continue Watching proposal (0.17.17)]

### [Personal calendar widget proposal (0.17.18)]

### [Selected-title discovery proposal (0.17.19)]

#### [Retained-package capacity]

### [Combined selected-list Next aired proposal (0.17.20)]

### [Paged title-browsing proposal (0.17.21)]

### [Discovery-result series proposal (0.17.22)]

### [Episode-feed series proposal (0.17.23)]

### [Explicit title search proposal (0.17.24)]

[Verified 0.17.0 publication]: release-archive.md#verified-0170-publication
[Verified 0.17.1 publication after configuration preflight]: release-archive.md#verified-0171-publication-after-configuration-preflight
[Observed repository publication]: release-archive.md#observed-repository-publication
[Local preparation]: release-archive.md#local-preparation
[Confirmed repair publication and follow-up]: release-archive.md#confirmed-repair-publication-and-follow-up
[Read-only list journey preparation (0.15.0)]: release-archive.md#read-only-list-journey-preparation-0150
[Account-bound widget preparation (0.16.0)]: release-archive.md#account-bound-widget-preparation-0160
[Verified 0.16.0 publication and journey validation]: release-archive.md#verified-0160-publication-and-journey-validation
[Episode watch-progress preparation (0.17.0)]: release-archive.md#episode-watch-progress-preparation-0170
[Navigation and standalone packaging repair (0.17.1)]: release-archive.md#navigation-and-standalone-packaging-repair-0171
[Environment configuration preflight]: release-archive.md#environment-configuration-preflight
[Concurrent local-edit repair (0.17.2)]: release-archive.md#concurrent-local-edit-repair-0172
[Kodi 21.2 Python target alignment]: release-archive.md#kodi-212-python-target-alignment
[Installation guide on the existing Pages site]: release-archive.md#installation-guide-on-the-existing-pages-site
[Verified installation guide publication after PR 27]: release-archive.md#verified-installation-guide-publication-after-pr-27
[0.17.3 diagnostic candidate]: release-archive.md#0173-diagnostic-candidate
[0.17.4 directory setup candidate]: release-archive.md#0174-directory-setup-candidate
[Development test ZIP in the existing source]: release-archive.md#development-test-zip-in-the-existing-source
[Published 0.17.5 activation-address compatibility repair]: release-archive.md#published-0175-activation-address-compatibility-repair
[Verified 0.17.6 publication and device follow-up]: release-archive.md#verified-0176-publication-and-device-follow-up
[0.17.7 joined video entry candidate]: release-archive.md#0177-joined-video-entry-candidate
[0.17.8 Development video candidate]: release-archive.md#0178-development-video-candidate
[Verified Development video delivery after PR #37]: release-archive.md#verified-development-video-delivery-after-pr-37
[0.17.9 source and artwork proposal]: release-archive.md#0179-source-and-artwork-proposal
[0.17.10 list-description proposal]: release-archive.md#01710-list-description-proposal
[0.17.11 inactive artwork-cache proposal]: release-archive.md#01711-inactive-artwork-cache-proposal
[0.17.12 selected-list movie-progress proposal]: release-archive.md#01712-selected-list-movie-progress-proposal
[Native Kodi identity proposal (0.17.13)]: release-archive.md#native-kodi-identity-proposal-01713
[Selected-show unwatched proposal (0.17.14)]: release-archive.md#selected-show-unwatched-proposal-01714
[Development-only demo packaging cleanup]: release-archive.md#development-only-demo-packaging-cleanup
[Widget MVP setup proposal (0.17.15)]: release-archive.md#widget-mvp-setup-proposal-01715
[Selected-show progress proposal (0.17.16)]: release-archive.md#selected-show-progress-proposal-01716
[Account-wide Continue Watching proposal (0.17.17)]: release-archive.md#account-wide-continue-watching-proposal-01717
[Personal calendar widget proposal (0.17.18)]: release-archive.md#personal-calendar-widget-proposal-01718
[Selected-title discovery proposal (0.17.19)]: release-archive.md#selected-title-discovery-proposal-01719
[Retained-package capacity]: release-archive.md#retained-package-capacity
[Combined selected-list Next aired proposal (0.17.20)]: release-archive.md#combined-selected-list-next-aired-proposal-01720
[Paged title-browsing proposal (0.17.21)]: release-archive.md#paged-title-browsing-proposal-01721
[Discovery-result series proposal (0.17.22)]: release-archive.md#discovery-result-series-proposal-01722
[Episode-feed series proposal (0.17.23)]: release-archive.md#episode-feed-series-proposal-01723
[Explicit title search proposal (0.17.24)]: release-archive.md#explicit-title-search-proposal-01724
