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

Under the previous 48-record limit at commit `9426ec7c9f1baeea512a683c2f64147be96e4d1b` (video 0.17.26,
repository 0.2.0), the counts were as follows.

| Resource | Used | Limit | Remaining |
|---|---:|---:|---:|
| Package records | 40 | 48 | 8 |
| ZIP bytes | 7,471,490 | 67,108,864 | 59,637,374 |
| Inventory bytes | 8,662 | 65,536 | 56,874 |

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

Older tooling rejects inventories above 48. Once record 49 is added, keep
tools that can read the complete history when preparing a rollback. Preserve
every published record and package a source revert under a new version.
Budget a slot for each changed add-on. The offline comparison and rehearsal
do not verify upgrades or rollback on a TV.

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

At `88b75a5` (video 0.17.30), 44 original records plus four synthetic video
records filled all 48 slots. The writer rejected record 49.

| Synthetic full preview | Used | Limit | Remaining |
|---|---:|---:|---:|
| ZIP bytes | 9,974,985 | 67,108,864 | 57,133,879 |
| Repository inventory bytes | 10,908 | 65,536 | 54,628 |
| Site files | 210 | 256 | 46 |
| Site file bytes | 21,416,414 | 134,217,728 | 112,801,314 |
| Tar members including directories | 217 | 256 | 39 |
| Tar bytes including headers and padding | 21,821,440 | 134,217,728 | 112,396,288 |

With the 56-record limit applied to `842a65d`, 44 original packages and 12
synthetic video packages passed the configured preview and artifact round trip.
The writer rejected record 57.

| Synthetic full preview | Used | Limit | Remaining |
|---|---:|---:|---:|
| ZIP bytes | 12,485,056 | 67,108,864 | 54,623,808 |
| Repository inventory bytes | 12,706 | 65,536 | 52,830 |
| Site files | 242 | 256 | 14 |
| Site file bytes | 26,440,786 | 134,217,728 | 107,776,942 |
| Tar members including directories | 249 | 256 | 7 |
| Tar bytes including headers and padding | 26,910,720 | 134,217,728 | 107,307,008 |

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

To measure the staged proposal before copying it, use the checkout that
produced it. The proposal must preserve every record in the checkout's
`releases/inventory.json` and match the updated runtime sources.

```sh
python3 tools/release_capacity.py --proposal /tmp/homefx-release-proposal/inventory.json --json
```

Neither capacity command compares against a Git base or changes the release gates.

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
`CONTINUE_FEEDS`, `SELECTED_FEEDS`, `DASHBOARD_FEEDS` and `CATALOGUE_FEEDS`. Label changes alone
preserve the key. The JSON report includes a count for each map per release
and separate `lost` and `gained` counts under each move's `declarations`.
A gain warns about reversing the move. Only counts and fixed categories
appear in the report.

For example, run the following command against retained history.

```sh
python3 tools/upgrade_audit.py plugin.video.homefx 0.17.36 0.17.29
```

| Rollback step | Values lost despite unchanged route signatures |
|---|---|
| 0.17.36 to 0.17.35 | Two Continue watching feeds, movies only and episodes only. The mixed folder remains available. |
| 0.17.35 to 0.17.34 | Four selected episode date windows |
| 0.17.34 to 0.17.33 | Four dashboard feeds |
| 0.17.33 to 0.17.32 | Three movie filters |
| 0.17.30 to 0.17.29 | Four catalogue feeds |

Check affected rows on a disposable profile before changing a working setup.
Try a supported view in the target's picker and verify the saved row after
restart. The counts describe declarations in packaged source only.

The audit recognizes simple top-level dictionaries of up to 256 literal
string pairs, each string up to 128 characters. Older modules without a
given map count as zero declarations. Dynamic definitions, duplicates,
oversized maps and detected mutations give unknown counts. Inline validator
rules, indirect mutations and the actual behavior of Kodi require separate
review.
