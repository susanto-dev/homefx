"""Stage a static experimental Kodi repository and credential-free preview page."""
import argparse
import html
import os
from pathlib import Path
import shutil
import tempfile

from package import ROOT, build, validate
import repository
import guide_page
import verify_repository
import build_development_test
import development_download


def _tree_bytes(root):
    """Bound an existing destination before accepting an identical rebuild."""
    files, directories, total, nodes = {}, set(), 0, 0
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Unsafe site output")
    for directory, subdirs, names in os.walk(str(root), followlinks=False):
        for name in subdirs + names:
            nodes += 1
            path = Path(directory) / name
            if nodes > 512 or path.is_symlink():
                raise ValueError("Unsafe site output")
            relative = path.relative_to(root).as_posix()
            if path.is_dir():
                directories.add(relative)
            elif path.is_file():
                with path.open("rb") as stream:
                    data = stream.read(repository.MAX_CONTENT + 1)
                total += len(data)
                if len(data) > repository.MAX_CONTENT or total > 128 * 1024 * 1024:
                    raise ValueError("Site output exceeds bounds")
                files[relative] = data
            else:
                raise ValueError("Unsafe site output")
    return files, directories


def _page(version, archive, bootstrap, digest, development_archive=None, video_archive=None):
    page = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HomeFX — Kodi preview repository</title>
<style>body{font:18px/1.6 system-ui,sans-serif;background:#18263a;color:#eef5fa;max-width:48rem;margin:4rem auto;padding:0 1.5rem}a{color:#9ce3ef;overflow-wrap:anywhere}h1{font-size:3rem;line-height:1.1}code{overflow-wrap:anywhere}li{margin:.5rem 0}.download{display:inline-block;background:#9ce3ef;color:#18263a;padding:.8rem 1.2rem;border-radius:.4rem;font-weight:700}a:focus-visible{outline:3px solid white;outline-offset:5px}</style>
</head><body><main><p>Kodi 21.2 · Personal home-screen widgets</p><h1>HomeFX Preview</h1>
<p>Video add-on version {{VERSION}} — movie lists, episode browsing and home-screen widgets.</p>
<p><strong>Experimental repository. Synthetic data only.</strong> No Trakt login, playable sources or playback. Watched changes affect local demo data only. Repository auto-updates and the new source-folder navigation still need TV verification.</p>
<p><a href="install.html" class="download">Installation and first-use guide</a></p>
<p>New to Kodi? Follow the phone-friendly guide for Android/Google TV installation, restart, safe checks and demo widget setup.</p>
<p><a href="widgets.html" class="download">Set up home-screen widgets</a></p>
<p>Download the repository ZIP:</p>
<p><a href="{{BOOTSTRAP}}" class="download">{{BOOTSTRAP}}</a></p>
<p><a href="{{BOOTSTRAP}}.sha256">Repository ZIP SHA-256 checksum</a></p>
<h2>Install the repository first</h2><ol>
<li>In Kodi, open Settings → File manager → Add source. Enter <code>https://susanto-dev.github.io/homefx/</code> and name it HomeFX.</li>
<li>Open Add-ons → Install from zip file → HomeFX, then select <code>{{BOOTSTRAP}}</code>. Review any Unknown sources prompt before proceeding. Alternatively, download that ZIP above and transfer it to the TV.</li>
<li>Choose Install from repository → HomeFX Preview Repository → Video add-ons → HomeFX Preview → Install.</li>
<li>Open HomeFX Preview and browse the demo lists. In your existing skin's widget settings, choose a HomeFX folder as a widget source.</li></ol>
<p>The repository supplies HomeFX preview installation and updates. Keep your existing skin installed separately: this repository does not include or redistribute a skin. Availability of this website is not a successful Kodi installation or upgrade test.</p>
<p><a href="advanced/">advanced/</a> — manual Preview installation and program diagnostics. Most users do not need these downloads.</p>
{{DEVELOPMENT}}
<p><a href="https://github.com/susanto-dev/homefx/blob/main/docs/testing-on-tv.md">TV test checklist</a> · <a href="https://github.com/susanto-dev/homefx">Source and documentation</a></p>
<p>Original code and HomeFX artwork. <a href="LICENSE.txt">MIT licence</a>. No paid plugin, analytics, external fonts or account credentials are used by this download page.</p>
</main></body></html>'''
    development = ""
    if video_archive is not None:
        name = html.escape(video_archive.name)
        development += ('<h2>Development video — owner testing only</h2>'
            '<p>Separate video add-on and private profile for read-only Trakt metadata and widgets. '
            'No playback, remote writes or repository auto-updates.</p>'
            '<p><strong>First connection:</strong> Sign in separately with the account holder’s consent to read lists. '
            '<strong>Updating?</strong> Keep your login and lists when the add-on ID and Trakt app identity are unchanged. '
            '<a href="install.html#development-zip-updates">Check before updating</a>.</p>'
            '<p><a href="' + name + '">' + name + '</a></p>'
            '<p><a href="' + name + '.sha256">Development Video ZIP SHA-256 checksum</a></p>'
            '<p>Install from zip file → HomeFX. Restart Kodi and open Video add-ons → HomeFX Development Video '
            '→ Device / build information (no network). Compare both fields below.</p>'
            '<p>Source version: <code>' + html.escape(video_archive.source_version) + '</code><br>'
            'Runtime fingerprint: <code>' + html.escape(video_archive.runtime_sha256) + '</code></p>'
            '<p>The fingerprint identifies the runtime only. Use the ZIP checksum above to verify the entire download.</p>'
            '<p><a href="https://github.com/susanto-dev/homefx/blob/main/docs/development-video.md">Video test checklist</a></p>')
    page = page.replace("{{DEVELOPMENT}}", development)
    for token, value in (("VERSION", version), ("ARCHIVE", archive),
                         ("BOOTSTRAP", bootstrap), ("DIGEST", digest)):
        page = page.replace("{{" + token + "}}", html.escape(value))
    return page


def _advanced_page(archive, development_archive=None):
    downloads = [(archive, 'Manual HomeFX Preview installation; demo data only.')]
    if development_archive is not None:
        downloads.append((development_archive, 'Program diagnostics and local disconnect for its own profile; not the video add-on.'))
    notice = ('<p>Program diagnostics are experimental owner/invited Development testing only. '
              'They contact Trakt only after explicit consent on the TV and have no repository auto-updates. '
              'Older experimental candidate URLs may retire; digest-named bytes are never overwritten. '
              '<a href="https://github.com/susanto-dev/homefx/blob/main/docs/development-device-test.md">'
              'Program installation and privacy instructions</a>.</p>' if development_archive else '')
    links = ''.join('<h2>' + html.escape(description) + '</h2><p><a href="' + html.escape(name) + '">'
                    + html.escape(name) + '</a></p><p><a href="' + html.escape(name)
                    + '.sha256">SHA-256 checksum</a></p>' for name, description in downloads)
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>HomeFX advanced downloads</title><style>body{font:18px/1.6 system-ui;'
            'max-width:48rem;margin:2rem auto;padding:0 1rem;background:#18263a;color:#eef5fa}'
            'a{color:#9ce3ef;overflow-wrap:anywhere}h2{font-size:1.2rem}</style></head><body>'
            '<h1>Advanced downloads</h1><p><a href="../">Back to HomeFX</a></p>'
            '<p>Use the repository for normal Preview updates. Development Video is on the main source page. '
            'Do not install the program test when you want real-list video browsing.</p>' + notice + links
            + '<p>These are byte-identical copies of the existing root downloads. Existing release URLs remain valid. '
            'Program credentials are never copied to the video add-on. No playback is enabled.</p></body></html>')


def build_site(output=None, package_output=None, retain_manifest=None, development_environment=None):
    """Build a fresh or identical complete site; never mutate an existing release.

    No network/publication occurs. Package scratch output is temporary unless the
    caller explicitly supplies package_output; it must be outside the site tree.
    A checked-in inventory, when present, is the default retention input.
    Development configuration is opt-in; None never reads process configuration.
    """
    site = Path(output) if output is not None else ROOT / "dist/site"
    site = site.absolute()
    if any(path.is_symlink() for path in (site,) + tuple(site.parents)):
        raise ValueError("Unsafe site output")
    if package_output is not None:
        scratch = Path(package_output).absolute()
        if scratch == site or site in scratch.parents:
            raise ValueError("Package output must be outside site")
    if retain_manifest is None:
        default = ROOT / "releases/inventory.json"
        if default.exists() or default.is_symlink():
            retain_manifest = default
    site.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".homefx-site-", dir=str(site.parent)) as temporary:
        temporary = Path(temporary)
        staged = temporary / "site"
        staged.mkdir()
        archive = build(output=package_output if package_output is not None else temporary / "package")
        version = validate()
        repo = repository.build(staged / "repository", retain_manifest=retain_manifest,
                                channel="preview")
        verified = verify_repository.verify(repo, channel="preview")
        bootstrap = "repository.homefx-" + verified["current"]["repository.homefx"] + ".zip"
        video_archive = repo / "plugin.video.homefx" / archive.name
        if (archive.read_bytes() != video_archive.read_bytes()
                or archive.with_suffix(".zip.sha256").read_bytes()
                != video_archive.with_suffix(".zip.sha256").read_bytes()):
            raise ValueError("Video package differs from repository")
        # Retain root aliases as well as indexed archives; only current choices are listed.
        for ident in verified['current']:
            for source in (repo / ident).glob('*.zip'):
                shutil.copyfile(source, staged / source.name)
                shutil.copyfile(source.with_suffix('.zip.sha256'), staged / (source.name + '.sha256'))
        shutil.copyfile(ROOT / "LICENSE", staged / "LICENSE.txt")
        digest = archive.with_suffix(".zip.sha256").read_text().split()[0]
        development_archive = video_archive = None
        if development_environment is not None:
            for video, folder in ((False, "development"), (True, "development-video")):
                test_archive = build_development_test.build(temporary / folder, development_environment, video=video)
                pair = (test_archive, test_archive.with_suffix(".zip.sha256"))
                for source in pair:
                    shutil.copyfile(source, staged / source.name)
                files = {source.name: (staged / source.name).read_bytes() for source in pair}
                if video:
                    video_archive = development_download.verify_video(files)
                else:
                    development_archive = development_download.verify(files)
        advanced = staged / 'advanced'
        advanced.mkdir()
        for name in (archive.name, development_archive):
            if name is not None:
                for suffix in ('', '.sha256'):
                    shutil.copyfile(staged / (name + suffix), advanced / (name + suffix))
        (advanced / 'index.html').write_text(_advanced_page(archive.name, development_archive), encoding='utf-8')
        (staged / "index.html").write_text(
            _page(version, archive.name, bootstrap, digest, development_archive, video_archive), encoding="utf-8")
        for guide in guide_page.GUIDES:
            page = guide_page.build(ROOT / "docs" / (guide + ".md"), guide=guide)
            (staged / (guide + ".html")).write_text(page, encoding="utf-8")
        if site.exists():
            if _tree_bytes(site) != _tree_bytes(staged):
                raise ValueError("Site output differs; use a fresh output directory")
        else:
            os.rename(str(staged), str(site))
    return site


def main(argv=None, environment=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", action="store_true",
                        help="Include the explicitly configured Development test download")
    args = parser.parse_args(argv)
    configured = (os.environ if environment is None else environment) if args.development else None
    print(build_site(development_environment=configured))


if __name__ == "__main__":
    main()
