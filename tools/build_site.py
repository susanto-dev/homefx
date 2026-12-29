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
            if nodes > repository.MAX_SITE_MEMBERS or path.is_symlink():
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


def _video_section(video):
    # verify_video bound the final filename component to the complete ZIP bytes.
    name = html.escape(video.name)
    checksum = html.escape(Path(video.name).stem.rsplit('-', 1)[-1])
    return f'''<section id="development" tabindex="-1">
<h2>HomeFX Development Video</h2>
<p><strong>Optional manual ZIP for the owner and invited testers only.</strong>
Use this separate video add-on and profile for read-only Trakt metadata and widgets.
No playback, remote writes or repository auto-updates.</p>
<p><strong>Updating?</strong> Keep your login and lists when the add-on ID and Trakt app identity are unchanged.
<a href="install.html#development-zip-updates">Check before updating</a>.</p>
<h3>Verify the ZIP</h3>
<p>You can skip the Preview repository. Once you’ve <a href="#source">added the HomeFX source</a>,
open <strong>Add-ons → Install from zip file → HomeFX</strong>. Match this exact filename.</p>
<p class="download"><a href="{name}">{name}</a></p>
<div class="identity">
<p>ZIP SHA-256: <code>{checksum}</code></p>
<p>If you downloaded a copy, <a href="install.html#check-the-video-zip">check its SHA-256</a>
against all 64 characters above. Stop if they differ.</p>
<a href="{name}.sha256">Development Video ZIP SHA-256 checksum</a>
</div>
<h3>Check the installed build</h3>
<p>Restart Kodi fully. Open <strong>Video add-ons → HomeFX Development Video →
Device / build information (no network)</strong>. Compare both TV fields below.</p>
<div class="identity">
<p>Source version: <code>{html.escape(video.source_version)}</code></p>
<p>Runtime fingerprint: <code>{html.escape(video.runtime_sha256)}</code></p>
<p>The fingerprint identifies the bundled code and artwork. It differs from the ZIP checksum.</p>
</div>
<p>Also look for <strong>Installed runtime files: match</strong> on the TV.
If any result differs or is unavailable, pause setup and
<a href="install.html#check-the-installed-video-build">check the installed version</a>.</p>
<p><strong>First connection</strong> requires the account holder’s consent and a separate login.
Tokens are stored unencrypted in the video profile.</p>
<a href="https://github.com/susanto-dev/homefx/blob/main/docs/development-video.md">Video test checklist</a>
</section>'''


def _page(version, archive, bootstrap, digest, development_archive=None, video_archive=None):
    page = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HomeFX downloads for Kodi</title>
<style>
*{box-sizing:border-box}body{font:18px/1.6 system-ui,sans-serif;background:#18263a;color:#eef5fa;
max-width:48rem;margin:auto;padding:clamp(1rem,4vw,2rem);overflow-wrap:anywhere}
h1,h2,h3{line-height:1.2}h1{font-size:clamp(2rem,7vw,3rem);margin:.35rem 0 1.5rem}
h2{font-size:1.55rem;margin:0 0 1rem}h3{font-size:1.2rem;margin:1.75rem 0 .75rem}
section,footer{margin:2rem 0;padding-top:1.5rem;border-top:1px solid #65788f;scroll-margin-top:1rem}
a{color:#9ce3ef;text-underline-offset:.2em}:focus-visible{outline:3px solid white;outline-offset:4px}
nav{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(17rem,100%),1fr));gap:.75rem}
nav a,.identity{background:#22364f;border-radius:.5rem;padding:1rem}
nav a{border:1px solid #65788f;text-decoration:none;color:inherit}
nav strong{display:block;color:#9ce3ef;text-decoration:underline;font-size:1.15rem}
nav a:hover{border-color:#9ce3ef}.links{display:flex;flex-wrap:wrap;column-gap:1.25rem;margin-top:.75rem}
.links a,.identity>a,section>a{display:inline-block;min-height:48px;padding:.65rem 0}
.download a{display:block;background:#9ce3ef;color:#18263a;padding:.85rem 1rem;border-radius:.4rem;font-weight:700}
code{font-size:.95em;-webkit-user-select:all;user-select:all}.identity code,.source{display:block;background:#111d2d;
padding:.65rem .8rem;border-radius:.3rem;margin-top:.4rem}
.identity p{margin:0 0 .8rem}.identity p:last-child{margin:0}li{margin:.7rem 0}ol{padding-left:1.5rem}
footer{font-size:.95rem}
</style></head><body>
<header>Kodi 21.2 · Android TV and Google TV
<h1>HomeFX downloads</h1>
<p>HomeFX is an independent add-on by susanto-dev. It has no official affiliation
with or endorsement from Team Kodi, the XBMC Foundation or Trakt.
<a href="https://kodi.tv/download/">Get Kodi free from its official site</a>.
Kodi works without HomeFX.</p>
<nav aria-label="Installation choices">
<a href="#preview"><strong>Preview repository</strong>Demo lists · No account</a>
{{VIDEO_LINK}}
</nav>
<div class="links"><a href="install.html">Installation and first-use guide</a>
{{RESTART_LINK}}</div></header>
<main>
<section id="source" tabindex="-1"><h2>Add the HomeFX source once</h2>
<p>On the TV, open <strong>Settings → File manager → Add source</strong>.
Enter this address including the final slash and name it <strong>HomeFX</strong>.</p>
<code class="source">https://susanto-dev.github.io/homefx/</code>
<p>Check the full address against the
<a href="https://github.com/susanto-dev/homefx">HomeFX project</a>.
A matching name, icon or checksum on a copied page cannot identify the publisher.
If the address differs, stop before installing.</p>
<p>Before installing a ZIP, review Kodi’s Unknown sources warning. Continue only if you trust the source and its code.</p>
</section>
<section id="preview" tabindex="-1">
<h2>HomeFX Preview</h2>
<p>Video add-on version {{VERSION}} — movie lists, episode browsing and home-screen widgets.</p>
<p><strong>Experimental repository. Synthetic data only.</strong> No Trakt login, playable sources or playback.
Watched changes affect local demo data only.</p>
<h3>Install the repository first</h3>
<p>Once you’ve <a href="#source">added the HomeFX source</a>, open
<strong>Add-ons → Install from zip file → HomeFX</strong> and select this repository ZIP.
If the listing is missing, download this file and transfer it to the TV.</p>
<p class="download"><a href="{{BOOTSTRAP}}">{{BOOTSTRAP}}</a></p>
<a href="{{BOOTSTRAP}}.sha256">Repository ZIP SHA-256 checksum</a>
<ol><li>Wait for the repository notification. Choose <strong>Install from repository → HomeFX Preview Repository →
Video add-ons → HomeFX Preview → Install</strong>.</li>
<li>Open HomeFX Preview and browse the demo lists. Choose a HomeFX folder in your existing skin’s widget settings.</li></ol>
<p>The repository supplies Preview installation and updates. It does not include or redistribute a skin.
Repository auto-updates and source-folder navigation still need TV verification.
Availability of this website is not a successful Kodi installation or upgrade test.</p>
</section>
{{DEVELOPMENT}}
<section><h2>Guides and other downloads</h2>
<div class="links"><a href="widgets.html">Set up home-screen widgets</a>
<a href="https://github.com/susanto-dev/homefx/blob/main/docs/testing-on-tv.md">TV test checklist</a></div>
<p><a href="advanced/">advanced/</a> — manual Preview installation{{DIAGNOSTICS}}. Most users do not need these downloads.</p>
</section></main>
<footer><a href="https://github.com/susanto-dev/homefx">Source and documentation</a>
<p>Original code and HomeFX artwork. <a href="LICENSE.txt">MIT licence</a>. No paid plugin, analytics, external fonts or account credentials are used by this download page.</p>
</footer></body></html>'''
    video_link = restart_link = development = ''
    if video_archive is not None:
        video_link = '<a href="#development"><strong>Development Video</strong>Trakt lists · Invited testers only</a>'
        restart_link = '<a href="widgets.html#check-a-saved-row-after-restart">Check a saved row after restart</a>'
        development = _video_section(video_archive)
    return (page.replace('{{VERSION}}', html.escape(version))
            .replace('{{BOOTSTRAP}}', html.escape(bootstrap))
            .replace('{{VIDEO_LINK}}', video_link)
            .replace('{{RESTART_LINK}}', restart_link)
            .replace('{{DIAGNOSTICS}}', ' and program diagnostics' if development_archive else '')
            .replace('{{DEVELOPMENT}}', development))


def _advanced_page(archive, development_archive=None):
    downloads = [(archive, 'Manual HomeFX Preview installation; demo data only.')]
    if development_archive is not None:
        downloads.append((development_archive, 'Program diagnostics and local disconnect for its own profile; not the video add-on.'))
    notice = ('<p>Program diagnostics are experimental owner/invited Development testing only. '
              'For real lists, check the main page for Development Video. The program cannot show your lists. '
              'Program credentials are never copied to the video add-on.</p><p>'
              'Diagnostics contact Trakt only after explicit consent on the TV and have no repository auto-updates. '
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
            '<p>Use the repository for normal Preview updates.</p>' + notice + links
            + '<p>These are byte-identical copies of the existing root downloads. Existing release URLs remain valid. '
            'No playback is enabled.</p></body></html>')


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
            page = guide_page.build(ROOT / "docs" / (guide + ".md"), guide=guide, video=video_archive)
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
