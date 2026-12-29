# Development

Use Python 3.11-compatible syntax and standard-library APIs for the Kodi add-on.
The target is the official Kodi 21.2 Android build, whose dependency source pins
Python 3.11.7. CI tests the maintained 3.11 patch line and Python 3.12; developers
can use either. This supersedes the earlier conservative 3.8 policy. It does not
establish device navigation, storage, TLS or performance acceptance.

Build tools require defusedxml 0.7.1
to reject unsafe XML, and pinned markdown-it-py/mdurl to render both guides. These dependencies are development-only; the Kodi add-on still uses no
third-party Python packages. Ruff 0.17.4 provides a pinned, read-only correctness check; it is also development-only.

The full test suite requires Unix socket pairs and OpenSSL 1.1.1 or newer
on `PATH`. The [offline TLS tests](../tests/test_transport_tls.py) use
`openssl req -addext` to generate a temporary key and certificate.
Kodi needs no extra executable.

```sh
python3 tools/check_dependencies.py
python3 -m pip install --require-hashes -r tools/build-requirements.txt
python3 -m pip install --require-hashes --only-binary=:all: -r tools/quality-requirements.txt
python3 tools/check_quality.py
python3 tools/run_tests.py --summary dist/tests/summary.json
python3 tools/package.py
python3 tools/repository.py
python3 tools/verify_repository.py dist/repository
```

To find expensive [scenarios](../tests/README.md), add `--slowest N` with a
positive count. For example, compare the five slowest saved widget restart
scenarios on the same machine before and after changing their setup.

```sh
python3 tools/run_tests.py --pattern test_widget_restart.py --slowest 5
```

The ranking on stderr includes each scenario's setup, subtests and cleanup.
It excludes discovery and shared class or module fixtures. The optional JSON
summary still contains only aggregate counts and success. Local test timings
do not measure Kodi performance.

The package command parses XML, checks the entry point/API dependency/assets/licence,
checks Python syntax against the 3.11 grammar, and creates an allowlisted ZIP with
fixed timestamps plus a SHA-256 sidecar. It is a focused project validator, not the
full Kodi add-on checker. The official Kodi add-on checker remains an explicit coverage gap. Ruff checks
Pyflakes F rules in addons and tools with a Python 3.11 target; it does not validate Kodi APIs.

Pure catalogue/routing logic lives under resources/lib; only default.py imports
Kodi modules. Tests use the standard-library unittest runner and synthetic fixtures.
Tests never log into services. This project does not need Docker, a server, or an
Android application. Trakt transport/session/library tests use injected connections
and fabricated responses. Local socket-pair tests exercise TLS and HTTP parsing without
contacting online services. The Kodi adapter does not enable either provider network stack. Real-Debrid storage,
transport and session tests use temporary SQLite stores and fabricated HTTP streams.
Never use the cloud development environment or CI for real debrid account traffic.

CI uses reviewed immutable Action pins, minimal read permissions,
stable check names, and no service secrets on PRs. Release permissions are
separate. A scan that skipped files or failed is not a clean scan. The Pages workflow runs tests before building and deploying the preview.
The separate Security scans workflow runs Bandit and pip-audit weekly and on
changes; see security.md for coverage, manual triage and report retention.
Secret scanning and repository security settings remain maintainer-managed.

For code, workflow, dependency, asset and release changes, Validation runs the complete
available unittest suite and builds the package/site with Python 3.11 and 3.12.
Allowlisted documentation-only diffs use the targeted checks described below. Build, quality and security dependencies are installed from pinned, hash-locked
requirement files in their respective jobs. The Action-audit suite runs in Security
scans with its audited tool environment. All new Actions use the existing reviewed
commit pins. Validation has read-only permissions and does not deploy or create PRs.
Python 3.11 is the minimum supported source/runtime target; 3.12 catches newer-runtime
regressions and runs release/security tooling. Both matrix jobs run the full suite
and packaging checks, not two copies of the same interpreter. All CI runners are
explicitly Ubuntu 24.04 for this matrix; hosted image contents still change.
Each Validation job has 15 minutes, matching the Pages build. In
[run 51113882957](https://github.com/susanto-dev/homefx/actions/runs/51113882957),
the Python 3.12 tests passed in 554.749 seconds and the previous ten-minute
job limit expired during the reproducibility check.

Evidence is pinned to Kodi 21.2 source revision
[`d1a1d48c3cb3722d39264ffdd8132f755ffecd27`](https://github.com/xbmc/xbmc/tree/d1a1d48c3cb3722d39264ffdd8132f755ffecd27):
[Python 3.11.7 dependency](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/tools/depends/target/python3/PYTHON3-VERSION),
[depends Python selection](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/cmake/modules/FindPython.cmake),
and [Android build instructions](https://github.com/xbmc/xbmc/blob/d1a1d48c3cb3722d39264ffdd8132f755ffecd27/docs/README.Android.md).
The manifest's `xbmc.python` 3.0.1 denotes the Kodi add-on API, not the embedded
CPython version, and remains unchanged. No interpreter is bundled with HomeFX.

The required-check name changes from **Python 3.8 tests and package** to
**Python 3.11 tests and package**. If branch protection names the old check,
the maintainer must replace that requirement; a stale requirement must not be
satisfied with a misleading job label or bypassed. Repository settings are not
modified by the source change.

The repository generator writes a local candidate under `dist/repository` (or
`--output PATH`). It accepts a fresh directory or identical prior output, and refuses
to overwrite differing content. Use a new output directory for a changed candidate;
inspect before removing old build output. Validation uploads the Python 3.12 candidate
as a seven-day artifact for manual review. The candidate is separate from the experimental preview repository staged inside
`dist/site/repository`, which the Pages workflow deploys after a reviewed main merge. Never publish arbitrary CI artifacts as releases
without inspecting their source/head and completing the publication gates.

Main is protected and accepts PRs only. Do not bypass branch protection or use direct
main pushes. Keep code/review evidence in ordinary project language; local development
instructions belong here, contribution policy in CONTRIBUTING.md, and release gates
in releases.md.

For a retained-version candidate, pass `--retain-manifest PATH` to the repository
builder. The inventory names only local, reviewed ZIPs and their expected SHA-256
checksums. See releases.md for its schema and trust boundary. No build step downloads
old releases, and no retained archive code is executed. Use a fresh output directory
when candidate bytes change. Tests include the old-version/current-index distinction.

Validation and Security scans explicitly run for PR opened, synchronize, reopened
and ready_for_review events. Draft creation already runs checks; promotion reruns
them against the same source head. Wait for those fresh runs before treating the
ready PR as mergeable. They use existing full-SHA Action pins, read-only repository
permissions and no comment-posting step. Weekly security/update discovery remains.

The repository verifier is read-only and separate from generation. It validates the
candidate before CI uploads it and can inspect a detached/copied artifact locally.
It does not repair mismatches, publish files or establish source trust. Use a fresh
candidate directory when source changes; the generator's immutable-output guard stays.

The release repeatability check runs `python tools/check_reproducibility.py`. It builds
two temporary sites and two independent candidate repositories. For each
build, it verifies the same snapshots it compares. The candidate and Preview
repositories must agree on every file except their separate channel notices,
including every retained ZIP and checksum. Both sites must also match across
builds. Pass `--development` with the configured build environment to include
both Development downloads. The check leaves the ordinary dist output untouched
and covers one source revision and local toolchain.

## Retained package syntax checks

Run `python3 tools/benchmark_retention.py` separately from CI to count Python
parses during Preview repository generation and verification. The command
builds two temporary repositories from the local release inventory. The first
parses every Python member. The second reuses successful checks only when
both the source bytes and the required Python grammar match. The command
compares all file paths and bytes and both verification results before
printing aggregate counts.

For the 55 packages at video 0.17.41 and repository 0.2.0, both outputs
contained the same 115 files.

| Repository step | Parses without reuse | Parses with reuse |
|---|---:|---:|
| Build retained packages | 1,793 | 248 |
| Verify all packages | 1,830 | 250 |

The verifier starts fresh and includes the current packages. The counts
exclude the separate syntax checks on current add-on sources during packaging.
Each pass can remember up to 512 entries and 8 MiB of source bytes. Inputs
that do not fit still get parsed. Every archive retains its checksum, member
and manifest checks. These counts measure parser calls only. Use the separate
repeatability check above for the complete site.

## Release history and deployed bytes

For video 0.17.2 and repository 0.2.0, record both current ZIPs and every retained
version in `releases/inventory.json`. Run
`python tools/release_history.py releases/inventory.json --base-ref BASE_SHA`
against the reviewed base; existing records cannot be removed or changed. Builders
validate retained hashes, archive contents and exact current build bytes. Bounds
fail closed rather than pruning old releases. See [release policy](releases.md).

Before a rollback, [identify downloaded ZIPs by their bytes](release-preparation.md#identify-downloaded-zips-offline)
and compare the candidate with the version shown in Kodi.

The site builder defaults to that inventory when present and embeds a verified preview
repository plus matching root bootstrap/video downloads. Use fresh output directories
for changed builds. No skin is bundled. The existing skin's widget behavior remains
a device acceptance item, as do repository installation and updates.

After Pages deployment, `python tools/check_published.py PATH_TO_EXTRACTED_SITE`
compares the exact deployed build artifact with public HTTPS responses. Do not rebuild
the expected files for this check. HTTP integrity is independent of TV acceptance;
CI must not label live accounts, navigation or playback as passed.

Hash locks restrict accepted dependency artifacts, not all supply-chain risk. Refresh
pins and hashes together after manual review; weekly dependency/Action discovery does
not create update PRs. Install security tooling with
`python -m pip install --require-hashes -r tools/security-requirements.txt`.


For a version change, [prepare a verified release proposal](release-preparation.md)
in a fresh external or dist subdirectory. The helper does not modify releases in
place. Review its inventory and new ZIPs, integrate only the intended new records,
then run the history guard against the reviewed base. Never replace published bytes
to make a changed same-version build pass.

The account assemblies and UI adapter are explicit, inactive development entry points.
See [service runtime](service-runtime.md), [shared interaction](provider-account-flow.md)
and [dialog contract](account-ui.md). Supply the same cancellation probe throughout;
no constructor should contact providers. The optional on-device storage self-check is
separate from account assembly and uses only synthetic data after confirmation.

Use the [test runner](testing.md) for aggregate local/CI results. Focused runs are
useful during development, but do not replace full discovery before review. A
report of passing tests is not a measurement of source-line or branch coverage.

The [dependency inventory guard](dependencies.md) uses only the standard library and
runs before dependency installation in CI. It checks the supported declaration
format and cross-file consistency; pip hash verification and vulnerability scans
remain separate gates. No dependency graph or update settings are changed by it.

The current video source validator requires nonblank add-on name/provider fields,
one mandatory Kodi Python 3.0.1 import, one video plugin extension and one metadata
extension, singleton MIT/all metadata and reviewed asset declarations. These are
HomeFX preview policies; nonblank identity fields are stricter than the inspected
official schema's string-presence requirement. Historical archive validation remains
separate, and changing build policy does not rewrite retained releases.

## Public Trakt configuration preflight

See [environment setup](account-setup.md#github-configuration-environments).
`tools/check_trakt_config.py` checks process environment values offline and emits
fixed diagnostics only. Tests use fabricated identities and redirects; no actual
account belongs in CI. The dedicated main-only workflow selects Development by
default and Production only by explicit manual choice. It does not change release
bytes, add a client-secret requirement or enable provider access.

## Installation and widget guides on Pages

Edit the canonical [installation guide](install.md) or [widget setup guide](widgets.md).
The site builder renders them as `install.html` and `widgets.html` with local CSS
and no remote assets. The landing page links to both guides. Each guide links to
the other, the downloads and its GitHub source. Keep the guide text in Markdown
only. Neither guide ships in a Kodi ZIP.

Use a fresh site output directory after changes. Check local links, anchors and
phone-width rendering, then run packaging, site topology, artifact-unpacking,
published-byte and reproducibility tests. The site allowlist requires both pages.
After a main merge the existing Pages workflow publishes automatically and checks
each hosted page against the deployed artifact byte for byte. PR checks do not
deploy. Review the hosted guides after merge without dispatching another build.
Kodi navigation still needs a separate TV test.

## Installation navigation checks

`python tools/run_tests.py --pattern test_documentation.py` checks local file links
and heading anchors across the README and installation/account/widget handoff docs,
plus backlog/release evidence, including project GitHub `blob/main` links mapped to
this checkout. Heading checks use the guide renderer and the current plain ASCII
linked headings; this is not a general GitHub Markdown/Unicode slug validator. It also checks
README → Pages guides and landing page → each guide → downloads navigation. The normal
full suite includes these checks. External HTTP availability is checked separately
after publication; offline link checks do not establish hosted or TV acceptance.

## Separate Development device-test download

The [device-test guide](development-device-test.md) describes direct ZIP installation
from the existing HomeFX File manager source. The main-only Pages build selects
Development and explicitly embeds its public ID/redirect only in the separate
Development program and video ZIPs. No secret is accepted; no provider request runs in CI. The public preview's
runtime, video/repository packages and repository index remain unchanged. The redundant manual
Development artifact workflow has been removed; Pages is the single delivery path.
The shared builder remains required by both Development ZIPs and their validators.

Builder/runner tests use fabricated public configuration and isolated temporary
profiles. Run `python tools/run_tests.py --pattern 'test_development_*.py'` with the
build dependencies installed; workflow structure coverage also requires PyYAML and
runs in the security job. PR checks do not use real environment values.

Development downloads use content-addressed ZIP filenames and a checksum sidecar.
They are current experimental candidates outside the retained release inventory;
older test URLs may disappear after a later merge, but a digest filename never
receives different bytes. Existing recorded video/repository archives remain
immutable and retained. No test profile, database or generated configuration belongs
in source control. Actual-device installation, TLS, login, refresh and persistence
remain separate from fabricated tests and HTTP byte verification.

## Change-aware checks

`tools/ci_scope.py` allows the lighter path only for a nonempty diff containing
`README.md`, `CONTRIBUTING.md`, `SECURITY.md` or Markdown beneath `docs/`.
All other paths, mixed changes, renames involving code, unknown/missing history and
empty diffs select full checks. Manual and scheduled runs always select full checks.
No third-party filtering Action, dependency or secret is introduced.

Validation compares the PR base or the main push's `before` commit with the checked-out
HEAD. Required matrix check names remain unchanged and always report. On a docs-only
change, Python 3.12 runs `python tools/run_tests.py --documentation` once: all project
Markdown links plus guide rendering/navigation tests, with an aggregate report.
Python 3.11 reports that no runtime check was requested. Neither result claims runtime
coverage. Code/workflow/dependency/release changes retain both full suites, quality,
archive history, manifest/package checks, repository verification and repeatability.

Security skips Python source/dependency vulnerability scans for docs-only PR/push
diffs, with an explicit scope explanation. Weekly/manual full scans and the final
failure gate remain. External Action pin/workflow guards continue on every run,
including the new scope-boundary tests. Platform-managed CodeQL is unchanged.

Pages compares against the latest successful main Pages publication via a read-only
Actions API request, not the immediate push commit. The base must exist locally and
be an ancestor. Thus code awaiting publication after a failed/superseded run cannot
be hidden by a later documentation merge. Missing history/API results select the
full suite. Manual publication checks always use the full suite; this does not
authorize an independent dispatch.

Even for docs-only publication, archive-history protection, site/package generation,
repository verification, reproducibility, current-main deployment protection and
comparison with the exact uploaded artifact remain mandatory. Every main merge still
runs normal publication: skipping deployment based only on its latest diff could
leave an earlier code merge unpublished. No version/archive changes are introduced
by this CI policy. Workflow summaries distinguish selected checks from omitted work.

## Artwork-cache benchmark

`python tools/benchmark_tmdb_cache.py` exercises 100 fabricated title IDs with no
service credentials or network. It reports cold/warm request counts, local timings
and database bytes, then removes its temporary profile. This is not a Kodi/TV or
image-decoding benchmark; see [cache policy and activation gates](tmdb-artwork.md).

## Development package cleanup

The shared Development builder excludes `catalogue.py`, `state.py` and `routes.py`
from both Development ZIPs. These modules implement the public Preview's invented
catalogue, local demo edits and demo route schema; neither Development entry uses
them. They remain in source, the public Preview package and regression tests.
Real-account selections/storage and shared inactive provider code are not deleted.

Artifact tests build both Development packages and import every bundled runtime
module in isolated Python processes with network calls forbidden. They also check
that the three excluded demo modules cannot be resolved from those packages.
Existing native-entry tests and full suites remain required. A future Development
feature needing demo modules must explicitly revisit this boundary rather than
rely on checkout imports masking missing files.

This is package-size cleanup, not measured TV speed improvement. It does not erase
profiles, migrate credentials, retire the diagnostic program or delete retained
releases. Reinstallation/file replacement is Kodi's responsibility; do not manually
delete files from a user's live profile to enforce the package inventory.

## Platform verification

Run `python3 -m tools.platform_readiness` from the checkout for offline
manifest and simulated capability checks. The audit and current Python
builds require a single default.py entry with one matching provides
declaration. Platform-specific library overrides fail both checks. An all-platform declaration
describes install eligibility only. Kodi's Python API version and the
embedded Python interpreter version are separate requirements.

| Target | Next evidence |
|---|---|
| Android and Google TV, Kodi 21.2 | Preserve the existing Arctic Zephyr Reloaded layout. Compare one saved row before and after a full restart. Record first usable titles, warm reopen, focus, Back, request counts and peak memory on the same device and dataset. |
| Linux and macOS | Repeat with a standard Kodi skin and check Python, SQLite, TLS trust, translated profile paths and private file permissions on each build. |
| Windows | Check synthetic browsing separately. Private stores require POSIX permissions today. Review a Windows access-control implementation and test isolation before enabling account features. |
| Other Kodi hosts | Check package availability, Python compatibility, storage isolation, TLS and player callbacks individually before advertising support. |

Use ordinary Kodi directories even when a skin lacks custom Home rows.
Never load platform audits on a widget request. Keep profile checks intact
and avoid extra background polling. Compare each change against the same
Android baseline before declaring a speed improvement. Host timings for
synthetic data do not measure rendering, network latency or playback on TV.
