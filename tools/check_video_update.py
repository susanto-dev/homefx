"""Check a local Development Video ZIP and optionally compare its Trakt app identity."""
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
                        help="Known prior Video download and adjacent .sha256 for identity comparison only")
    args = parser.parse_args(argv)
    try:
        with warnings.catch_warnings():
            # Parser diagnostics can include file paths or input bytes.
            warnings.simplefilter("ignore", SyntaxWarning)
            warnings.simplefilter("ignore", DeprecationWarning)
            download, same = development_download.compare_video(
                _files(args.video_zip), _files(args.previous) if args.previous else None)
    except Exception:
        print("Development Video update check failed.", file=sys.stderr)
        return 1
    print("Source version:", download.source_version)
    print("Runtime fingerprint:", download.runtime_sha256)
    print("Trakt app identity:", {None: "not compared", True: "unchanged", False: "changed"}[same])
    if same is False:
        print("Keep the previous ZIP. A different app identity uses a separate local profile scope.")
    if same is not None:
        print("The previous runtime was not checked against source.")
    print("Local files only. Installation and login remain unverified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
