# Preparing an immutable release proposal

`tools/prepare_release.py` prepares a complete prospective inventory and its ZIPs
in a new local staging directory. It does not edit tracked releases, publish files,
update GitHub settings or create a commit. No dependency or paid service is added.

## Check available capacity

Before changing runtime sources, use a clean checkout of the current release
with the [build dependencies](development.md) installed. Run either command
from the repository root.

```sh
python3 tools/release_capacity.py
python3 tools/release_capacity.py --json
```

This offline report verifies the local inventory, ZIP hashes, archive contracts
and both current packages against fresh temporary builds. Keep inputs unchanged
during verification. Each inventoried ZIP counts once, including both current
versions. The archive total excludes sidecars and site aliases. Inventory bytes
include the file's actual whitespace.

At `7531802` (video 0.17.41, repository 0.2.0), **one package slot remains**.

| Resource | Used | Limit | Remaining |
|---|---:|---:|---:|
| Package records | 55 | 56 | 1 |
| ZIP bytes | 12,211,557 | 67,108,864 | 54,897,307 |
| Inventory bytes | 11,917 | 65,536 | 53,619 |

A valid report exits successfully even when a limit is reached. JSON lists
such limits in `exhausted` and gives `used`, `limit` and `remaining` for each
resource under `usage`. Invalid inputs or exceeded limits exit with status 1
and no report. Remaining slots do not predict the number of future releases.
A proposal may need multiple records or exceed a byte limit. If capacity runs
out, stop and seek a retention decision. Do not prune or rewrite old packages.

## Package limit and rollback

The limit is **56 package records** across both add-ons, including the two
current packages. Only this count changes. The inventory, archive, site, tar
and per-file byte limits remain unchanged, as do the 256 site-file and 256
artifact-member limits. Every existing ZIP, checksum, indexed path and root
download URL stays in place.

At `842a65d` (video 0.17.30, repository 0.2.0), applying this limit leaves
12 records free with 44 used. The same inventory uses 8,719,951 ZIP bytes
and 9,530 inventory bytes. With fabricated Development settings, the old
and new limits produced the same 194 files byte for byte.

Keeping 48 would leave four records at that checkpoint. Deleting old versions
would break pinned history and downloads. The extra eight records cost 32
artifact members at full capacity because each ZIP and its checksum appear
in the repository and again at the site root. Choosing 56 leaves seven members
for site changes. At 57 only three members would remain, and 58 would
require 257 members with this layout.
Rehearse again when adding files or directories. If any limit blocks a build,
stop for a separate retention or layout decision.

Older tooling rejects inventories above 48. Use tooling that reads the full
history when preparing a rollback. Keep every published record and package
a source revert under a new version. At 55 records, changing both add-ons
would require two slots. Changing one consumes the last slot, leaving no
space for a subsequent packaged revert under this limit. Check capacity
before committing to either path.

## Rehearse a full preview offline

To check how a full inventory travels through the site and artifact builders,
keep the checkout unchanged and use a system temporary directory outside it.

```sh
python3 tools/rehearse_retention.py
python3 tools/rehearse_retention.py --json
```

The rehearsal verifies the local history against freshly built current packages.
In private temporary storage it fills free slots with copies of the current video
package built under unused lower versions. The inventory writer must reject one
more package specifically for exceeding the count limit. The tool builds a full
Preview with both Development downloads using fabricated settings, verifies the
repository, then unpacks a local uncompressed PAX tar through the Pages artifact
validator and compares every file and directory. Temporary outputs are removed.
No credentials, network requests, publication or changes to tracked history are
involved. A failed check exits with status 1 and no counts.

At `7531802`, 55 retained packages and one synthetic video package filled
all 56 slots. The configured preview passed the artifact round trip. The
inventory writer rejected record 57 even with room left in the tar.

| Synthetic full preview | Used | Limit | Remaining |
|---|---:|---:|---:|
| ZIP bytes | 12,531,575 | 67,108,864 | 54,577,289 |
| Repository inventory bytes | 12,744 | 65,536 | 52,792 |
| Site files | 242 | 256 | 14 |
| Site file bytes | 26,559,601 | 134,217,728 | 107,658,127 |
| Tar members including directories | 249 | 256 | 7 |
| Tar bytes including headers and padding | 27,033,600 | 134,217,728 | 107,184,128 |

These figures describe the synthetic builds only. Download sizes, tar metadata
and future packages can vary. The rehearsal does not compare against a Git base,
authorize a release or change retention limits. Use the capacity report above
for the actual number of available slots.

## Prepare and check a proposal

After final runtime changes, update the add-on version and run:

```sh
python tools/prepare_release.py /tmp/homefx-release-proposal --base-ref REVIEW_BASE_SHA
```

The output must not exist, its parent must exist, and neither may use symlinks.
Use an external directory or a new subdirectory of `dist`; tracked source locations
are rejected. Use the actual reviewed base commit, not an invented ref or a shell
expression such as `HEAD^`. Source files and destination parents must stay unchanged
while preparing the proposal.

The helper first checks that the current inventory preserves every record at the
Git base. It builds the current video/repository packages with the existing bounded
validators and verifies every retained archive. A previously recorded version whose
bytes differ from the current build is rejected; bump the version instead of replacing
it. A missing new version is added under `archives/`. Existing identity, version,
relative path, hash and ZIP bytes are preserved exactly. No old version is pruned.

The full proposed inventory is then checked against the source inventory and fresh
package builds before the temporary stage is renamed into place. Failures remove
temporary staging and leave inputs and the requested output untouched. Inventory,
package-count and aggregate-byte limits are the same as the release validators.
This is local integrity evidence, not source approval, signatures or device testing.

### Rehearse the staged proposal

Before copying anything, run both checks from the checkout that produced
the proposal. Keep the checkout and staging directory unchanged and use a
system temporary directory outside the checkout. The proposal must preserve
every record in `releases/inventory.json` and match the updated sources.

```sh
python3 tools/release_capacity.py --proposal /tmp/homefx-release-proposal/inventory.json --json
python3 tools/rehearse_retention.py --proposal /tmp/homefx-release-proposal/inventory.json --json
```

- **Capacity** measures package count, ZIP bytes and the staged inventory file.
- **Rehearsal** builds the site with exactly those packages and fabricated
  Development settings. It verifies the repository, packs and unpacks the
  Pages artifact locally and compares every file and directory. Its
  `inventory_bytes` measures the generated repository inventory. For example,
  staging 0.17.41 and 0.2.0 unchanged gave 11,917 inventory bytes in staging
  and 12,520 in the site because the add-on IDs replace `archives/` in the
  paths. Both reports counted the same 55 ZIPs.

In the rehearsal JSON, `synthetic: false` means the tool used the proposal
without adding filler packages. `original_packages` counts the checkout
records and `added_packages` counts new records. Check `usage` for remaining
site files, tar members and byte allowances. A proposal can fit while leaving
no slot for a packaged revert. Use the [full rehearsal](#rehearse-a-full-preview-offline)
to test the overflow guard separately. Neither command checks a Git base
or publishes files.

### Integrate reviewed files

Review the proposal and its difference from `releases/inventory.json`. Integrate only
new archive files and the reviewed inventory update. Do not replace the whole
`releases` directory: documentation and existing sidecars are not proposal contents.
Run the release-history check against the reviewed Git base after integration, then
run normal tests, packaging and repeatability checks. Protected main still receives
changes through a reviewed PR; the existing merge-triggered Pages workflow publishes
only after its gates pass.

The proposal always contains all inventoried ZIPs, even when a current package is
unchanged. An unchanged repository bootstrap can therefore be reused byte-for-byte
when only the video add-on changes. Re-running against the same source into another
fresh destination produces the same proposal bytes. Nothing in this process verifies
Kodi installation, update, rollback, live accounts or playback on the TV.

## Inspect hosted repository files after the Pages artifact expires

For the same scope as the [December maintenance check](releases.md#december-2026-maintenance-retain-01724),
use a clean checkout of the reviewed release commit with the
[build dependencies](development.md) installed. Keep its source, inventory and
archives unchanged during the check. Run this command only when you intend to
contact the public HomeFX site.

```sh
python3 tools/check_retained.py
```

The command validates the current packages and retained archives against
`releases/inventory.json`, rebuilds the Preview repository in temporary storage
and verifies its contents before any request. It compares every expected file
under `repository/` and every root ZIP and SHA-256 alias with the current HTTPS
responses. It uses the publication verifier's fixed host, byte limits and time
budget. Redirects, HTTP errors and differing bytes fail the check without retries.
Investigate failures before manually rerunning. Record the checkout commit,
check time and reported file and byte totals with the result.

This diagnostic excludes the landing and installation pages, root licence,
advanced folder and Development downloads. It cannot detect extra hosted files
or establish what was deployed at an earlier time. A successful check leaves
any failed publication run unresolved. The full postdeployment check still
requires `python3 tools/check_published.py PATH_TO_EXTRACTED_SITE` with the exact
uploaded artifact. Kodi installation and updates require separate device checks.

## Identify downloaded ZIPs offline

If a browser renamed a Preview or repository ZIP, use a clean, trusted checkout
with the [build dependencies](development.md) installed. Give the paths to
1–56 regular files in the order you want to check them.

```sh
python3 tools/identify_packages.py "$HOME/Downloads/HomeFX (1).zip" "$HOME/Downloads/HomeFX.zip" --json
```

The command verifies local release history and matches each file by SHA-256.
A renamed copy still matches. Repacking can change the digest. An unknown
file, a symlink in the path or invalid history fails the whole batch without
a partial report. For Development Video, use the [update check](#check-a-development-video-update-offline)
instead.

Omit `--json` for a readable report. Each JSON list entry gives the input
`position` (starting at 1), `addon`, matched `version`, checkout version
(`current`), `sha256` and `bytes`. A match establishes only that the file
agrees with this checkout. Check the installed version in Kodi. For the same
add-on, use that version first and the matched candidate second to
[compare files](#compare-retained-packages-offline) and
[audit the rollback](#audit-an-upgrade-or-rollback-path-offline).

## Check a Development Video update offline

Use a trusted checkout matching the new download with the [build dependencies](development.md)
installed. Get the Development Video ZIP and its checksum from the
[HomeFX download page](https://susanto-dev.github.io/homefx/). Keep the exact
`plugin.video.homefx.development-0.1.0-<SHA-256>.zip` name and adjacent
`.zip.sha256` file. Use regular files without symlinks. A matching checksum
alone cannot establish the source of a download.

Replace `VIDEO_ZIP` with the new ZIP path. For a comparison, supply the
original trusted ZIP you installed and its own checksum alongside. The
pairs can be in different folders. Renamed downloads fail validation.
Keep all files unchanged during the check.

```sh
python3 tools/check_video_update.py VIDEO_ZIP
python3 tools/check_video_update.py VIDEO_ZIP --previous OLD_VIDEO_ZIP
```

The tool checks the new ZIP against the checkout and validates its public
configuration format. Compare **ZIP SHA-256** with the download page, then
check **Source version** and **Runtime fingerprint** [on TV](install.md#check-the-installed-video-build).
All three values describe the new file. The TV checks **Installed runtime files**
against its local build record separately. A match alone cannot identify the ZIP.

With `--previous`, read each comparison even when the command succeeds.
Without it, all three say `not compared`.

| Comparison result | Next step |
|---|---|
| **ZIP bytes** unchanged | Skip reinstallation if that ZIP is already installed. |
| **Trakt app identity** changed | The client ID or redirect URI differs. Keep the previous ZIP and [review the separate storage scope](development-video.md#limits-updates-and-removal), even if runtime files match. |
| **Runtime files** changed, identity unchanged | Keep the old ZIP and saved rows. After a [manual update](install.md#development-zip-updates), restart Kodi and check the build fields. |
| Only **ZIP bytes** changed | Recheck the published digest and review packaging or build metadata. Either can change the ZIP without changing runtime files. |

Runtime comparison uses file names and uncompressed contents, including
the manifest and licence. It excludes `resources/development.json` and
`resources/build.json`. An older Video ZIP can lack the build record.
Its absence alone leaves runtime files unchanged. A different set of
modules in a supported older layout counts as a change. The comparison
ignores the previous fingerprint.

The tool checks the previous ZIP's structure and checksum without verifying
it against historical source. Neither archive runs. The tool cannot tell
which build Kodi has installed or whether login works. If verification
fails, keep the working installation and recheck both file pairs and the
checkout revision.

## Compare retained packages offline

Use a clean checkout with the [build dependencies](development.md) installed.
Choose one add-on ID and two distinct versions from
[`releases/inventory.json`](../releases/inventory.json). Give the installed
version first and the proposed version second. Reversing them shows the
opposite direction.

```sh
python3 tools/compare_packages.py plugin.video.homefx 0.17.26 0.17.27
python3 tools/compare_packages.py plugin.video.homefx 0.17.27 0.17.26 --json
```

The same command accepts `repository.homefx` when two versions are retained.
Only inventoried packages are eligible. Keep sources and release inputs
unchanged while the command checks the complete local history, including
fresh builds of both current packages. It reads ZIP members in memory without
extracting or running them. An invalid comparison exits nonzero without a
partial report.

The report includes ZIP sizes and SHA-256 hashes. Under `members`, files are
grouped as `added`, `changed`, `removed` or `unchanged` by relative path and
uncompressed content. Each group is sorted by path. The JSON fields `before`
and `after` give byte counts and SHA-256 hashes, with `null` for an absent
file. ZIP timestamps and compression can affect the archive hash without
changing any member.

Use the changed paths to review code and data migrations. A byte comparison
cannot establish safe rollback, profile compatibility, or which build is on
a device. Continue to check release history against the reviewed Git base.

## Audit an upgrade or rollback path offline

Use a clean, unchanged checkout with the [build dependencies](development.md)
installed. Choose an add-on ID. By default the audit walks every retained
version in numeric order. To check a particular move, give two distinct
retained versions in installed-to-target order. The second example reviews
a rollback.

```sh
python3 tools/upgrade_audit.py plugin.video.homefx
python3 tools/upgrade_audit.py plugin.video.homefx 0.17.31 0.17.26 --json
python3 tools/upgrade_audit.py repository.homefx
```

The command verifies the entire local inventory, including both current builds
and packages outside the selected range. It reads verified ZIP members in memory
without running archived code. An invalid selection or history exits nonzero
without a partial report. A single retained release has no transition.

Read **Direct** for the change between endpoints and **Step** for each
intermediate change that needs review. A route added and later removed can
disappear from the direct comparison. The JSON report includes every adjacent
pair under `steps`, even when the review list is empty. The `current` version
is the checkout version, which can lie outside the selection.

- Check the Kodi manifest contract for platform support, video entry point and
  `xbmc.python` API, or repository minimum Kodi version, index and checksum
  algorithm. The syntax policy reports which Python grammar the retained
  archive validator applies. It does not identify a device's Python runtime.
- Check saved widget URLs when Preview route names or list filters change.
  Private widget signatures count route names paired with their expected
  parameter sets in the packaged Trakt module. A changed parameter set loses
  one signature and gains another. Public Preview does not dispatch these
  private routes. Development ZIPs are outside the retained inventory.
- A loss means a declaration is absent at the target. A gain indicates the
  same risk on the reverse move. Only counts are reported. The audit reads
  simple top-level `ROUTES`, `LIST_FILTERS` and `_FIELDS` literals. A missing
  private module contributes zero signatures. Unrecognized declarations and
  modules over 128 KiB require manual review and give `null` counts.
- Inspect changes to `default.py`, the Preview URL parser and demo profile
  storage with the [package comparison](#compare-retained-packages-offline).
  Back up the profile before device tests. Check saved rows, restart and
  navigation in each direction.

A successful audit only means the report completed. Static declarations can
miss runtime changes, including how parameters or stored data are interpreted.
Continue the separate Git-base history check and device acceptance tests.

### Check saved filter and feed values

A saved widget can lose a choice even when the route still accepts the same
field names. Compare the keys in `MOVIE_FILTERS`, `SHOW_PROGRESS_VIEWS`,
`CALENDAR_FEEDS`, `CONTINUE_FEEDS`, `SELECTED_FEEDS`, `DASHBOARD_FEEDS` and
`CATALOGUE_FEEDS`. Label changes alone preserve the key. The JSON report
includes a count for each map per release
and separate `lost` and `gained` counts under each move's `declarations`.
A gain warns about reversing the move. Only counts and fixed categories
appear in the report.

Run the audit in both directions to check a planned move and its reversal.

```sh
python3 tools/upgrade_audit.py plugin.video.homefx 0.17.33 0.17.41
python3 tools/upgrade_audit.py plugin.video.homefx 0.17.41 0.17.33
```

Across these nine retained versions, the upgrade adds 15 feed choices.
Rolling back removes those choices even though the route signatures stay
the same. The table pairs the audit counts with labels from the archived
widget declarations. Steps with no reported change are omitted.

| Rollback step | Choices lost | Alternative in the target picker |
|---|---|---|
| 0.17.40 to 0.17.39 | Four separate movie release and show premiere rows | Mixed Released or Upcoming |
| 0.17.38 to 0.17.37 | Personal calendar for selected shows only | Whole personal calendar |
| 0.17.36 to 0.17.35 | Two Continue watching rows for movies or episodes only | Mixed Continue watching |
| 0.17.35 to 0.17.34 | Four episode windows covering the last 7 or 30 days, next 7 days and today | Aired unwatched or Upcoming episodes |
| 0.17.34 to 0.17.33 | Four dashboard filters for upcoming, paused, unknown watch status and no known aired episodes | All shows in the dashboard |

These alternatives can change which titles appear, especially when moving
to the whole calendar. In a disposable profile, choose a supported view in
the target's picker and verify its contents after restart before replacing
a working row.

The audit recognizes simple top-level dictionaries of up to 256 literal
string pairs, each string up to 128 characters. Older modules without a
given map count as zero declarations. Dynamic definitions, duplicates,
oversized maps and detected mutations give unknown counts. Inline validator
rules, indirect mutations and the actual behavior of Kodi require separate
review.
