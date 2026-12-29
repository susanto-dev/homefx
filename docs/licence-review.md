# R7 compatibility review

**Pending as of 2026-12-29. Keep MIT.** This inventory covers
[PR #240 at f0044c2](https://github.com/susanto-dev/homefx/tree/f0044c274ad272e55b45fb5670a150bcdfe87c51).
It supplies evidence for [G01 and G02](playback-plan.md#licence-compatibility-review).
It grants no legal clearance. Confirm the scope and repeat the checks on
the proposed release before any licence change.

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
- The two Development manifests also declare MIT. Review their generated
  packages, guides and site separately. Preserve all 108 retained archives
  and existing MIT grants. Only the two current ZIPs were compared above.

## Evidence still required

| Area | Evidence and next check |
|---|---|
| Rights | Full Git history through f0044c2 has 327 non-merge commits with one author name, Susanto Budi Nugroho, and two author addresses. No Co-authored-by trailers were found. Confirm the rights of the named copyright holder, susanto-dev, including any contributions, employer claims or imported material. Git attribution alone cannot establish those rights. |
| Artwork | The README describes original placeholders. Check creation records and reuse rights for icon.png, poster.png and fanart.png against the artwork history at c4286e1 and cff39d2. Keep separate evidence for logo and name rights. |
| Kodi and services | Review current Kodi branding and distribution rules for the intended channel. The [checker evaluation](tooling-licenses.md) is incomplete. Confirm [Trakt access](trakt-authentication.md), [Real-Debrid terms](playback-plan.md#security-terms-and-costs), [subtitle service conditions](subtitle-feasibility.md), applicable privacy rules and attribution before expanding use. No service permission follows from a code licence. |
| Distribution | Review proposed origin and modification notices and trademark reservations against [GPLv3 section 7](https://opensource.org/license/gpl-3-0). Check corresponding source delivery and distinguish official releases from forks. SHA-256 alone cannot authenticate a publisher. Verify signing, official IDs and reporting instructions separately. |

For each open item, record the applicable version and terms, evidence,
required notices, reviewer and disposition. Refer unresolved legal questions
for qualified review. Keep relicensing blocked until all applicable checks
are documented and conflicts resolved or affected material excluded.
