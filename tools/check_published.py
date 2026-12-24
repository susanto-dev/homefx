"""Compare the public preview with a verified, quiescent local site artifact.

Run explicitly after publication from the same build artifact. HTTP integrity does
not establish Kodi installation, updates, navigation or playback. No retries are
made: propagation failures require investigation before manually rerunning.
"""
import argparse
import hashlib
from pathlib import Path
import re
import ssl
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

import build_site
import package
import guide_page
import verify_repository
import development_download

BASE_URL = "https://susanto-dev.github.io/homefx/"
REQUEST_TIMEOUT = 10
TOTAL_TIMEOUT = 300


class PublishedCheckError(ValueError):
    """Fixed categories and verified public paths, never response bodies or raw errors."""


def _public_name(name):
    # Names reach this boundary only after complete local artifact validation.
    # Keep diagnostics bounded even if a future caller changes that contract.
    if (type(name) is str and re.fullmatch(r"[A-Za-z0-9_./-]{1,240}", name)
            and not name.startswith("/") and ".." not in name.split("/")):
        return name
    return "unavailable"


def _request_diagnostic(name, error):
    category, status = "request_unavailable", "unavailable"
    if isinstance(error, HTTPError):
        category = "http_status"
        if type(error.code) is int and 100 <= error.code <= 599:
            status = str(error.code)
    else:
        reason = error.reason if isinstance(error, URLError) else error
        if isinstance(reason, TimeoutError):
            category = "timeout"
        elif isinstance(reason, ssl.SSLCertVerificationError):
            category = "certificate_verification"
        elif isinstance(reason, ssl.SSLError):
            category = "tls_error"
        elif (isinstance(error, PublishedCheckError) and error.args
              and error.args[0] == "published redirect rejected"):
            category = "redirect_rejected"
        elif (isinstance(error, PublishedCheckError) and error.args
              and error.args[0] == "published response rejected"):
            category = "response_rejected"
    return ("published request failed; file: " + _public_name(name)
            + "; category: " + category + "; HTTP status: " + status)


def _require(condition, message):
    if not condition:
        raise PublishedCheckError(message)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise PublishedCheckError("published redirect rejected")


def _fetch(url, limit, timeout):
    # Default HTTPS certificate validation and environment proxy support are kept.
    # Only check() supplies URLs, from its fixed origin and validated file names.
    opener = build_opener(_NoRedirect())
    with opener.open(Request(url), timeout=timeout) as response:
        _require(response.status == 200, "published response rejected")
        _require(response.geturl() == url, "published redirect rejected")
        return response.read(limit)


def _expected(site):
    return _verified_site(site)[0]


def _required_roots(files, directories):
    """Reject incomplete sites and inconsistent aliases before unpacking any ZIPs."""
    _require('repository' in directories, 'local site topology')
    _require(all(name in {'repository', 'advanced'} or name.startswith('repository/') for name in directories),
             'local site topology')
    roots = {'index.html', *guide_page.PAGES, 'LICENSE.txt', 'advanced/index.html'}
    _require(roots <= files.keys(), 'local site topology')
    _require(bool(files['index.html']), 'local site page')
    _require(0 < len(files['advanced/index.html']) <= guide_page.MAX_PAGE_BYTES, 'advanced page bounds')
    for page in guide_page.PAGES:
        _require(0 < len(files[page]) <= guide_page.MAX_PAGE_BYTES, 'local guide bounds')
    # Matching copies can both be corrupt. The repository verifier still
    # validates the inventory and checks every archive in this snapshot.
    for name, data in files.items():
        parts = name.split('/')
        if len(parts) == 3 and parts[0] == 'repository' and name.endswith(('.zip', '.zip.sha256')):
            roots.add(parts[-1])
            _require(files.get(parts[-1]) == data, 'local download mismatch')
    return roots


def _verified_site(site):
    """Validate one bounded site snapshot and return its exact bytes, directories and repository report."""
    files, directories = verify_repository._snapshot(site)
    roots = _required_roots(files, directories)
    # Strip exactly the repository directory prefix. Keep nested names and
    # byte objects intact so the HTTP comparison uses the validated content.
    prefix = 'repository/'
    repo_files = {name.removeprefix(prefix): data for name, data in files.items() if name.startswith(prefix)}
    repo_dirs = {name.removeprefix(prefix) for name in directories if name.startswith(prefix)}
    result = verify_repository._verify_snapshot(repo_files, repo_dirs, channel='preview')
    current_video = 'plugin.video.homefx-' + result['current']['plugin.video.homefx'] + '.zip'
    advanced_names = {current_video}
    program = development_download.verify(files)
    video_build = development_download.verify_video(files)
    for video, prefix, development_archive in (
            (False, development_download.PREFIX, program),
            (True, development_download.builder.VIDEO_ID + '-', video_build.name if video_build else None)):
        page = 'index.html' if video else 'advanced/index.html'
        if development_archive is not None:
            roots.update({development_archive, development_archive + '.sha256'})
            link = ('<a href="' + development_archive + '">' + development_archive + '</a>').encode('ascii')
            _require(link in files.get(page, b''), 'local Development download link')
            if not video:
                advanced_names.add(development_archive)
                _require(('href="' + development_archive + '"').encode('ascii') not in files['index.html'],
                         'diagnostic download on main page')
        else:
            _require(('href="' + prefix).encode('ascii') not in files.get(page, b''),
                     'missing local Development download')
    for name in advanced_names:
        for suffix in ('', '.sha256'):
            target = 'advanced/' + name + suffix
            roots.add(target)
            _require(files.get(target) == files.get(name + suffix), 'advanced download mismatch')
        _require(('<a href="' + name + '">' + name + '</a>').encode('ascii')
                 in files.get('advanced/index.html', b''), 'advanced download link')
    _require(b'<a href="advanced/">advanced/</a>' in files['index.html'], 'advanced folder link')
    _require(('href="' + current_video + '"').encode('ascii') not in files['index.html'],
             'manual download on main page')
    _require({name for name in files if not name.startswith('repository/')} == roots, 'local site topology')
    _verify_pages(files, result, program, video_build)
    return files, directories, result


def _verify_pages(files, result, program, video_build):
    """Check local page consistency against verified repository and Development downloads."""
    _require(files["LICENSE.txt"] == (package.ROOT / "LICENSE").read_bytes(), "local site licence")
    if video_build is not None:
        # Bind the entire configured page to the verified ZIPs. A correct link
        # alongside a stale or duplicate build record must not pass.
        current_video = 'plugin.video.homefx-' + result['current']['plugin.video.homefx'] + '.zip'
        bootstrap = 'repository.homefx-' + result['current']['repository.homefx'] + '.zip'
        expected = build_site._page(result['current']['plugin.video.homefx'], current_video, bootstrap,
                                    hashlib.sha256(files[current_video]).hexdigest(), program, video_build)
        _require(files['index.html'] == expected.encode('utf-8'), 'local Development Video build information')
    else:
        fields = (b'ZIP SHA-256:', b'Source version:', b'Runtime fingerprint:')
        _require(not any(field in files['index.html'] for field in fields),
                 'unexpected Development Video build information')
    for page in guide_page.PAGES:
        _require(('href="' + page + '"').encode('ascii') in files['index.html'], 'local guide link')
        # Match the complete guide so stale or duplicate identifiers cannot
        # accompany a valid reference, even in an artifact without a Video ZIP.
        guide = Path(page).stem
        expected = guide_page.build(build_site.ROOT / 'docs' / (guide + '.md'), guide=guide, video=video_build)
        _require(files[page] == expected.encode('utf-8'), 'local guide mismatch')


def check(site, fetch=None):
    """Read-only check of every expected file; injected fetch(url, limit, timeout).

    The timeout budget is checked between operations and after each fetch. Socket
    timeouts bound network operations, but operating-system DNS resolution can
    exceed them; the budget is not a hard process deadline. Unexpected hosted
    files are not enumerated. Use an immutable build artifact as the local input.
    """
    deadline = time.monotonic() + TOTAL_TIMEOUT
    try:
        files = _expected(site)
    except Exception:
        raise PublishedCheckError("local site verification failed") from None
    return _compare(files, fetch, deadline)


def _compare(files, fetch, deadline):
    """Compare only locally validated public paths and bytes within the original budget."""
    fetch = _fetch if fetch is None else fetch
    for name, expected in sorted(files.items()):
        remaining = deadline - time.monotonic()
        _require(remaining > 0, "published check budget exceeded")
        url = BASE_URL + quote(name, safe="/")
        try:
            actual = fetch(url, len(expected) + 1, min(REQUEST_TIMEOUT, remaining))
        except Exception as error:
            raise PublishedCheckError(_request_diagnostic(name, error)) from None
        _require(time.monotonic() <= deadline, "published check budget exceeded")
        _require(type(actual) is bytes and actual == expected, "published content mismatch; file: " + _public_name(name))
    return {"files": len(files), "bytes": sum(map(len, files.values()))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    args = parser.parse_args()
    try:
        result = check(args.site)
    except PublishedCheckError as error:
        parser.exit(1, "Published check failed: " + str(error) + "\n")
    print("Checked {files} public files ({bytes} bytes).".format(**result))
    print("HTTP integrity checked; Kodi and device acceptance remain separate.")


if __name__ == "__main__":
    main()
