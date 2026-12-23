"""Verify a local Development Video ZIP and compare its bytes, runtime and Trakt app identity."""
import argparse
from pathlib import Path
import sys
import warnings

import build_development_test as builder
import development_download


def _files(path):
    """Read the exact named pair from stable local files without extracting anything."""
    archive = path.absolute()
    if not archive.name.startswith(builder.VIDEO_ID + "-" + builder.VERSION + "-") or archive.suffix != ".zip":
        raise development_download.DownloadError()
    checksum = archive.with_suffix(".zip.sha256")
    return {archive.name: builder._read(archive, builder.MAX_ZIP),
            checksum.name: builder._read(checksum, 512)}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid update check arguments. Use --help for usage.\n")


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("video_zip", type=Path, metavar="VIDEO_ZIP",
                        help="Current checkout's Video download with its adjacent .sha256")
    parser.add_argument("--previous", type=Path, metavar="OLD_VIDEO_ZIP",
                        help="Known prior Video download and adjacent .sha256 for offline comparison")
    args = parser.parse_args(argv)
    try:
        with warnings.catch_warnings():
            # Parser diagnostics can include file paths or input bytes.
            warnings.simplefilter("ignore", SyntaxWarning)
            warnings.simplefilter("ignore", DeprecationWarning)
            result = development_download.compare_video_details(
                _files(args.video_zip), _files(args.previous) if args.previous else None)
    except Exception:
        print("Development Video update check failed.", file=sys.stderr)
        return 1
    print("ZIP SHA-256:", result.zip_sha256)
    print("Source version:", result.download.source_version)
    print("Runtime fingerprint:", result.download.runtime_sha256)
    labels = {None: "not compared", True: "unchanged", False: "changed"}
    print("ZIP bytes:", labels[result.same_zip])
    print("Runtime files:", labels[result.same_runtime])
    print("Trakt app identity:", labels[result.same_app])
    if result.same_zip is None:
        print("Use --previous with a known earlier ZIP before deciding whether to update.")
    elif result.same_zip:
        print("The ZIPs are identical. Skip reinstalling if this build is already installed.")
    elif not result.same_app:
        print("Keep the previous ZIP. A different app identity uses a separate local profile scope.")
        print("Pause before installing and review the Trakt app settings.")
    elif result.same_runtime:
        print("Only packaging or build metadata differs. Check the ZIP SHA-256 against HomeFX downloads.")
    else:
        print("Keep the previous ZIP and saved rows. After updating, restart Kodi and check both TV build fields.")
    if result.same_zip is not None:
        print("The previous ZIP was not verified against its original source revision.")
    print("Local files only. Installation and login remain unverified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
