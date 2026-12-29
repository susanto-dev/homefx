# R7 compatibility review

**Pending as of 2026-12-29. Keep MIT.** The initial inventory covers
[PR #240 at f0044c2](https://github.com/susanto-dev/homefx/tree/f0044c274ad272e55b45fb5670a150bcdfe87c51).
It supplies evidence for [G01 and G02](playback-plan.md#licence-compatibility-review).
It grants no legal clearance. Confirm the scope and repeat the checks on
the proposed release before any licence change.

## Retained source comparison

At [01b4323](https://github.com/susanto-dev/homefx/tree/01b4323b15d1233439849ff7434666c238506e3b)
on 29 December 2026, all 111 ZIPs matched their [inventory hashes](../releases/inventory.json)
and their bytes at first inclusion on main. The first-parent history of
`releases/archives/*.zip` showed 111 additions and no modifications or
deletions. All 4,454 member contents matched the corresponding Git blobs
under `addons/`, including the MIT notices.

To repeat the comparison, find each archive's first main revision with
`git log --first-parent --diff-filter=A 01b4323 -- <archive>`. Compare
each uncompressed member with `git show <revision>:addons/<member>`.
Use these revision details when tracing a report or checking rollback.

- Preview 0.8.0 entered the archive alongside 0.9.0 in
  [#8](https://github.com/susanto-dev/homefx/pull/8). Six members differ
  from the newer source there. Use the earlier [3468381](https://github.com/susanto-dev/homefx/tree/346838145b1161c673d4c1bd3558c0aad5ba6bff)
  for all 0.8.0 members.
- Preview 0.14.1, 0.17.11 and 0.17.52 changed during review before landing
  in [#16](https://github.com/susanto-dev/homefx/pull/16),
  [#44](https://github.com/susanto-dev/homefx/pull/44) and
  [#190](https://github.com/susanto-dev/homefx/pull/190), respectively.
  The first feature branch copies differ from the retained ZIPs. Use
  the merged revisions for all three.

This comparison establishes source matches for archived files only.
It cannot authenticate a publisher, prove ownership, verify every past
deployment or establish complete corresponding source for a future licence.

## Skin prototype and published archives

At [4365175](https://github.com/susanto-dev/homefx/tree/4365175b38d491bbeff5625ae27865ed4a48097f),
the only tracked skin file was [Home.xml](../skin/1080i/Home.xml), introduced
in [51cd337](https://github.com/susanto-dev/homefx/commit/51cd337885dc89ccc0182b9c924ddb7fe7f5e37b).
HomeFXMenu, HomeFXText and HomeFXTitle are font references. The prototype
supplies no font binaries. Before S08 packaging, record the source, version,
redistribution terms and required notices for each actual font and asset.
Repository history establishes when a file entered the tree. Authorship
and permission to relicense still need separate evidence.

Rechecked all 110 [inventory](../releases/inventory.json) SHA-256 values
against the ZIPs and compared each package's LICENSE bytes with the root MIT
notice and its addon.xml licence declaration with MIT. All matched. No ZIP
member was named Home.xml or ended in .ttf or .otf. The offline skin tools
remain outside the add-ons. This check covers the published archives only.

## Preview 0.17.97

All 42 ZIP members matched source. Compared with 0.17.96 only the
manifest version, trakt_library.py and trakt_views.py changed. No new
imports, third-party assets or licence changes. The separate offline
recorders and benchmarks are outside the ZIP. SHA-256 is
`00fc1ed4bf4e57ecf7bf7ab388c1a726c1666264c7bc270dc2d31fd10bda30b4`.
Across all 111 published inventory records, archive hashes matched,
each packaged LICENSE matched the root notice and every manifest
declared MIT. No archive included Home.xml, TTF or OTF files.
This comparison leaves prior rights and terms questions open.

## Preview 0.17.96 candidate

The candidate adds one ZIP to the 109 published records. Its SHA-256 is
`ff86a3c1be88b649d03641ca8ca9f209e879f7fd2cc7a199a66680d9dc437a1e`.
All 42 members match the Preview source. Compared with 0.17.95, the
manifest version and two search and library modules changed. There are
no new imports, artwork or licence changes. The separate Development
Video entry point also changed. The offline check below uses fabricated settings.

## Candidate comparison

Compared Preview 0.17.95 at [b0b4b28](https://github.com/susanto-dev/homefx/commit/b0b4b28988afa2ca1ae44db62ba2655457c2fc36)
with the baseline below. Only the manifest version and two existing
search and library modules changed in Preview. No new imports or artwork.
All 42 members and both Repository members match source, and both licence
files still match MIT. Preview ZIP SHA-256 is
`e49db8976cf7b5323e1e5a6d11576f9f56d7732b50c2a71fbff191549fc77ad5`.
Development Video also changed. The offline comparison below uses a
fabricated configuration. Repeat with the actual proposed release before
any licence change.

## What ships

Compared every member of the two current ZIPs in `releases/archives/` with
its corresponding file under `addons/` at that revision. All 44 matched byte
for byte. Both manifests declare MIT and both notices match [LICENSE](../LICENSE).

| Package | Contents | SHA-256 |
|---|---|---|
| Preview 0.17.94 | 37 Python files, three PNGs, manifest and licence | `a67d262aa70378faaeba50d22ab9fa2f76d92ba8b42cf575ed9b8d9fd77521be` |
| Repository 0.2.0 | Manifest and licence | `3b61f6e8771c1c3fa77cff09a3d4e98c2871c7181f0fe9193b2deba60abeaef9` |

- The [runtime inventory](../requirements.txt) has zero third-party pins.
  Preview declares Kodi's `xbmc.python` 3.0.1. Static Python imports resolve
  to standard library names, local `resources` and Kodi modules. This does
  not identify the authorship of embedded snippets or dynamic imports.
- The build, quality and security locks have 3, 1 and 31 pins respectively,
  32 distinct name/version pairs including transitives. No separate tool
  distributions were present in these ZIPs. [Tooling evidence](tooling-licenses.md)
  covers defusedxml, markdown-it-py, mdurl and Ruff. Verify remaining tool
  terms for applicable uses and any generated material before redistribution.

## Offline Development package check

At `149b9e1`, built both 0.1.0 ZIPs in temporary directories with
[the fabricated configuration](../tests/test_development_download.py) and
[the offline builder](../tools/build_development_test.py). Both SHA-256
sidecars and CRC checks passed. Deployment configuration can change these ZIPs.

| Package | Members matching source and root MIT notice byte for byte | Generated members checked separately |
|---|---|---|
| Development program | 38 (35 Python files, icon, manifest and licence) | One configuration JSON |
| Development video | 41 (36 Python files, three PNGs, manifest and licence) | Configuration JSON and build JSON |

Both manifests declare MIT. Both configurations matched the fixture. The
video build record identified 0.17.96 and matched an independent calculation
of the runtime fingerprint from the sorted, length-prefixed paths and bytes.
The runtime SHA-256 was
`c69457f723b6d5f0f367d427bef307a5c91b8e11d356387800f097ee6ebe0c96`.
This identifies the packaged source before adding the build and
configuration records. Verify the configured download separately.

## Release compatibility blocker

All 110 archives in the 0.17.96 candidate matched their inventory hashes.
Each had one licence file matching the current root notice and an MIT
manifest declaration. [Repository generation](../tools/repository.py)
and [verification](../tools/verify_repository.py) compare historical notices
with the root file. The retained manifest check also requires MIT. Replacing
the root text alone would reject historical packages and break rollback.

Before any transition, test a mixed inventory against explicit licence and
notice expectations per release. Accept each unchanged historical ZIP and
reject substituted notices, mismatched declarations and altered hashes.
Keep all published bytes and prior grants intact. Review the MIT checks in
both builders and the MIT wording in the [site](../tools/build_site.py)
and [guides](../tools/guide_page.py) against the approved scope.

## Tool metadata and release hashes

On 2026-12-29, 14 installed distributions matched locked versions. To
cover all 32 distinct pins, the review also queried the [PyPI release
JSON endpoint](https://docs.pypi.org/api/json/#get-a-release) for each
name and version in the [build](../tools/build-requirements.txt),
[quality](../tools/quality-requirements.txt) and [security](../tools/security-requirements.txt)
locks. All 473 distinct pinned SHA-256 values appeared in the corresponding
release file lists. This compares metadata without installing packages or
independently authenticating their publishers.

| Declared licence or classifier | Tools and transitive dependencies |
|---|---|
| MIT | PyYAML, charset-normalizer, filelock, markdown-it-py, mdurl, packageurl-python, pip-requirements-parser, platformdirs, pyparsing, rich, ruff, tomli, tomli_w, urllib3 |
| Apache 2.0 | CacheControl, bandit, cyclonedx-python-lib, license-expression, msgpack, py-serializable, requests, sortedcontainers, stevedore, pip_api, pip_audit |
| Apache-2.0 OR BSD-2-Clause | packaging |
| BSD-2-Clause | Pygments, boolean.py |
| BSD-3-Clause | idna |
| MPL-2.0 | certifi |
| PSFL or PSF-2.0 | defusedxml, typing_extensions |

These declarations describe tooling. Check actual notices, bundled
components and any redistributed output before relying on them for
licence compatibility. Recheck changed pins and hashes after upgrades.

## Installed audit tool notices

On 2026-12-29, inspection of the installed distribution licence files
supplemented the [build and quality tool review](tooling-licenses.md).
These ten additional locked versions are local tooling. No permission
to redistribute their contents is inferred from the HomeFX licence.

| Installed versions | Files and review points if redistributed |
|---|---|
| Bandit 1.9.4, stevedore 5.10.0, requests 2.34.2 | Apache 2.0 texts. Requests also ships a separate NOTICE. Preserve applicable attribution, licence and change notices. |
| Pygments 2.21.0, idna 3.20 | Pygments references AUTHORS in its two-clause BSD text. Preserve the applicable copyright, conditions and disclaimer. The idna three-clause text also restricts endorsement. |
| PyYAML 6.0.3, rich 15.0.0, charset-normalizer 3.5.2, urllib3 2.8.0 | MIT texts. Preserve the copyright and permission notices for included copies or substantial portions. |
| certifi 2026.10.23 | The licence file identifies a modified Mozilla CA bundle and MPL 2.0. Check covered files, notices and source availability before bundling it. |

## Remaining release file notices

On 2026-12-29, compared 18 PyPI wheel SHA-256 values with the
[security lock](../tools/security-requirements.txt) before inspecting
notice files in memory. No package was installed or executed. Used the
universal wheels except for msgpack and tomli (CPython 3.11 manylinux
x86-64). The versions below plus the 14 local checks cover all 32
locked names at least once. This sample cannot establish the contents
of other platform builds or clear rights for HomeFX.

| Locked tool versions | Evidence from the sampled files |
|---|---|
| boolean.py 5.0 | LICENSE.txt contains BSD redistribution terms. |
| CacheControl 0.14.4, msgpack 1.2.4, sortedcontainers 2.4.0 | Apache 2.0 references in LICENSE.txt, COPYING and LICENSE respectively. Include the full applicable licence with redistributed material. |
| cyclonedx-python-lib 11.12.0, pip_api 0.0.35, pip_audit 2.10.0, py-serializable 2.2.0 | Apache 2.0 licence files. Preserve applicable CycloneDX NOTICE attribution. |
| filelock 4.3.0, pip-requirements-parser 32.0.1, platformdirs 4.14.5, pyparsing 3.3.3, tomli 2.5.0, tomli_w 1.2.0 | MIT notices, including mit.LICENSE in the requirements parser. |
| packaging 26.3 | Both LICENSE.APACHE and LICENSE.BSD accompany the alternative licence declaration. Document the selected terms if redistributed. |
| typing_extensions 4.16.0 | Python Software Foundation licence file. Preserve the full text and applicable history. |
| packageurl-python 0.17.6 | Wheel metadata declares MIT but no standalone licence was found. The locked source archive (SHA-256 prefix `1252ce3a1023`) contains mit.LICENSE crediting the purl authors. Retain it if distributing this tool. |
| license-expression 30.4.4 | Apache 2.0 NOTICE for code. The bundled ScanCode index has separate terms below. |

The index's `license_key_index.json.ABOUT` names nexB Inc. and others,
the [ScanCode source](https://scancode-licensedb.aboutcode.org/) and
CC BY 4.0. The wheel includes `cc-by-4.0.LICENSE`. If redistributing
this data, review attribution, source and licence links and indicate
modifications. Check generated reports separately for included data.

## Kodi branding and distribution

On 2026-12-29, checked the [Kodi trademark policy](https://kodi.wiki/view/Official%3ATrademark_Policy)
under Third Party Addons and Repos. It restricts Kodi and XBMC wordmarks
in names outside the official repository and prohibits misleading claims
of affiliation or endorsement. All four HomeFX manifests name susanto-dev
as provider. Their names are HomeFX Preview, HomeFX Preview Repository,
HomeFX Development Video and HomeFX Development Test. None includes
either wordmark.

Kodi [documents independent ZIPs and repositories](https://kodi.wiki/view/About_Add-ons).
HomeFX distributes add-ons through its own Pages source. It does not
distribute Kodi itself. The download page identifies the publisher,
separates the free Kodi download and warns about copied pages before
installation. This is an origin check, not a digital signature.
Review any proposed logos against the [visual identity guidelines](https://kodi.wiki/view/Official%3AVisual_Identity_Guidelines)
and refer ambiguous uses to the XBMC Foundation. This review establishes
no trademark rights in the HomeFX name or artwork.

## Future release notices and source access

On 29 December 2026, compared the four manifests and the
[download page builder](../tools/build_site.py) at `0ce97e2` with the
[GPLv3 text](https://opensource.org/license/gpl-3-0). This is a review
of the conditional R7 target. MIT still applies.

- **Origin and marks.** Sections 7(b)–(e) allow certain additional terms
  for material added with the rights holders’ authorization. Review the
  exact credits to retain, a reasonable way to identify modified versions,
  limits on using author names in publicity and any reservation of rights
  in specified marks. Identify affected files and put the terms or a pointer
  in those files. A reservation cannot establish ownership of the name or
  artwork. Sections 4 and 10 rule out using this process to ban resale or
  require approval to redistribute covered code.
- **Package notices.** For any eligible future source distribution, check
  sections 4 and 5 for the licence copy, copyright and warranty notices,
  prominent dated modification notices, applicable additional terms and
  licensing of the whole covered work. Check the interactive notice rule
  and its exception against each interface. Keep prior MIT notices intact.
- **Download evidence.** All four manifest source URLs and the page footer
  point to the project root. They do not identify the revision used for
  each download. Section 1 turns on the preferred form for modification,
  so inspect the Python, generated files and artwork separately. For any
  object code using section 6(d), verify equivalent access to corresponding
  source at no extra charge. If hosted elsewhere, provide clear directions
  beside the download and maintain availability. Rehearse retrieval from a
  fresh profile, including required build and installation scripts. Compare
  against the exact release and account for any regenerated files.

No additional terms are proposed for adoption here. The owner still needs
rights evidence and qualified review of exact wording and release contents.

## Evidence still required

| Area | Evidence and next check |
|---|---|
| Rights | Full Git history through 1da4270 has 440 non-merge commits with one author name, Susanto Budi Nugroho, and two author addresses. No Co-authored-by trailers were found. Confirm the rights of the named copyright holder, susanto-dev, including any contributions, employer claims or imported material. Git attribution alone cannot establish those rights. |
| Artwork | The README describes original placeholders. The poster and fanart date to `c4286e1`. Only the icon changed in `cff39d2`. Verify creation records and reuse rights for each image. Keep separate evidence for logo and name rights. |
| Kodi and services | Recheck Kodi branding for channel or artwork changes. The [checker evaluation](tooling-licenses.md) is incomplete. Confirm [Trakt access](trakt-authentication.md), [Real-Debrid terms](playback-plan.md#security-terms-and-costs), [subtitle service conditions](subtitle-feasibility.md), applicable privacy rules and attribution before expanding use. No service permission follows from a code licence. |
| Distribution | Apply the [notice and source checks](#future-release-notices-and-source-access) to the exact proposal and distinguish official releases from forks. SHA-256 alone cannot authenticate a publisher. Verify signing, official IDs and reporting instructions separately. |

For each open item, record the applicable version and terms, evidence,
required notices, reviewer and disposition. Refer unresolved legal questions
for qualified review. Keep relicensing blocked until all applicable checks
are documented and conflicts resolved or affected material excluded.

## Preview 0.17.98

All 42 ZIP members matched source. Only the manifest version and
trakt_widget_ui.py changed from 0.17.97. The change reuses locally built
menu strings and adds no imports, assets or third-party code. The ZIP
SHA-256 is
`00dfae690d01eca326566188e7f52aa7b64503d353fd8063fd86f5b8981025f4`.
All 112 candidate inventory hashes and MIT notices matched. The 111
previous archives remain unchanged. R7 rights questions remain open.
