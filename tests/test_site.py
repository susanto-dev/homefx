"""The public preview contains only its verified repository and install artifacts."""
from pathlib import Path
from html.parser import HTMLParser
import hashlib
import json
import shutil
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import build_site
import package
import verify_repository
import check_published
from site_fixtures import PreviewSiteTests


class ListingLinks(HTMLParser):
    """Collect browser links and the subset suitable for Kodi 21.2 HTTPDirectory.

    Kodi expects href first and filename display text. This fixture checks those
    constraints, without reproducing the parser or constituting a device test.
    https://github.com/xbmc/xbmc/blob/21.2-Omega/xbmc/filesystem/HTTPDirectory.cpp
    """
    def __init__(self):
        super().__init__()
        self.active = None
        self.kodi_names = set()
        self.hrefs = []
        self.ids = []
        self.tags = []
        self.viewport = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        self.tags.append(tag)
        if 'id' in attributes:
            self.ids.append(attributes['id'])
        if tag == 'meta' and attributes.get('name') == 'viewport':
            self.viewport = attributes.get('content')
        if tag == 'a':
            self.hrefs.append(attributes.get('href', ''))
            self.active = [attrs[0][1], ''] if attrs and attrs[0][0] == 'href' else None

    def handle_data(self, data):
        if self.active is not None:
            self.active[1] += data

    def handle_endtag(self, tag):
        if tag == 'a' and self.active is not None:
            target, label = self.active
            if target == label.strip():
                self.kodi_names.add(target)
            self.active = None


class SiteBoundaryTests(PreviewSiteTests):
    def test_site_contains_verified_repository_and_matching_bootstrap(self):
        with tempfile.TemporaryDirectory() as temporary:
            site = self.copy_site(Path(temporary) / 'site')
            verified = verify_repository.verify(site / 'repository', channel='preview')
            video = 'plugin.video.homefx-' + package.validate() + '.zip'
            bootstrap = 'repository.homefx-' + verified['current']['repository.homefx'] + '.zip'
            indexed = list((site / 'repository').glob('*/*.zip'))
            expected = {'repository', 'advanced', 'index.html', 'install.html', 'widgets.html', 'LICENSE.txt'}
            for source in indexed:
                for suffix in ('', '.sha256'):
                    expected.add(source.name + suffix)
                    self.assertEqual((site / (source.name + suffix)).read_bytes(),
                                     Path(str(source) + suffix).read_bytes())
            self.assertEqual({p.name for p in site.iterdir()}, expected)
            self.assertEqual((site / 'advanced' / video).read_bytes(), (site / video).read_bytes())
            page = (site / 'index.html').read_text()
            self.assertIn('href="install.html"', page)
            self.assertIn('Device readiness', (site / 'install.html').read_text())
            self.assertIn('href="widgets.html"', page)
            expected_widgets = build_site.guide_page.build(package.ROOT / 'docs/widgets.md', guide='widgets')
            self.assertEqual((site / 'widgets.html').read_text(encoding='utf-8'), expected_widgets)
            self.assertIn('No Trakt login', page)
            self.assertIn('Experimental repository', page)
            self.assertIn('https://susanto-dev.github.io/homefx/', page)
            source = page.index('Install from repository')
            for notice in ('independent add-on by susanto-dev', 'XBMC Foundation or Trakt',
                           'href="https://kodi.tv/download/"', 'href="https://github.com/susanto-dev/homefx"',
                           'If the address differs, stop before installing.'):
                self.assertIn(notice, page[:source])
            self.assertIn('Install from repository', page)
            self.assertIn('href="' + bootstrap + '"', page)
            self.assertIn('does not include or redistribute a skin', page)
            self.assertNotIn('{{', page)
            self.assertFalse((site / 'repository' / 'CANDIDATE.txt').exists())
            self.assertTrue((site / 'repository' / 'CHANNEL.txt').exists())

    def historical_archive(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        site = self.copy_site(Path(temporary.name) / 'site')
        current = 'plugin.video.homefx-' + package.validate() + '.zip'
        indexed = site / 'repository/plugin.video.homefx'
        archive = min(path for path in indexed.glob('*.zip') if path.name != current)
        return site, archive

    def test_historical_root_alias_must_remain_identical_to_indexed_archive(self):
        site, archive = self.historical_archive()
        for indexed in (archive, archive.with_suffix('.zip.sha256')):
            alias = site / indexed.name
            original = alias.read_bytes()
            for change in ('missing', 'changed'):
                with self.subTest(download=alias.name, change=change):
                    if change == 'missing':
                        alias.unlink()
                    else:
                        alias.write_bytes(b'changed download')
                    with patch.object(verify_repository, '_verify_snapshot') as verify:
                        with self.assertRaisesRegex(check_published.PublishedCheckError, '^local download mismatch$'):
                            check_published._expected(site)
                        verify.assert_not_called()
                    self.assertEqual(indexed.read_bytes(), original)
                alias.write_bytes(original)
        check_published._expected(site)

    def test_matching_corrupt_downloads_still_fail_repository_verification(self):
        site, archive = self.historical_archive()
        for path in (archive, site / archive.name):
            path.write_bytes(b'changed archive')
        with patch.object(verify_repository, '_verify_snapshot', wraps=verify_repository._verify_snapshot) as verify:
            with self.assertRaisesRegex(verify_repository.VerificationError, '^package checksum$'):
                check_published._expected(site)
            verify.assert_called_once()

    def test_kodi_main_listing_keeps_only_repository_with_manual_zip_in_advanced(self):
        with tempfile.TemporaryDirectory() as temporary:
            site = self.copy_site(Path(temporary) / 'site')
            names = {path.name for path in site.glob('*.zip')}
            self.assertGreaterEqual(len(names), 2)
            parser = ListingLinks()
            parser.feed((site / 'index.html').read_text())
            bootstrap = 'repository.homefx-' + verify_repository.verify(site / 'repository', channel='preview')['current']['repository.homefx'] + '.zip'
            # Only one ZIP is offered on the unconfigured main source page.
            self.assertEqual({name for name in parser.kodi_names if name.endswith('.zip')}, {bootstrap})
            self.assertIn('advanced/', parser.kodi_names)
            self.assertEqual(parser.viewport, 'width=device-width,initial-scale=1')
            self.assertIn('#preview', parser.hrefs)
            self.assertEqual(parser.ids.count('preview'), 1)
            self.assertNotIn('#development', parser.hrefs)
            self.assertNotIn('development', parser.ids)
            self.assertFalse(any('development' in href or 'check-a-saved-row-after-restart' in href
                                 for href in parser.hrefs))
            self.assertFalse({'form', 'script', 'iframe', 'input'} & set(parser.tags))
            advanced = ListingLinks()
            advanced_page = (site / 'advanced/index.html').read_text()
            self.assertNotIn('Development Video', advanced_page)
            self.assertNotIn('Program diagnostics', advanced_page)
            advanced.feed(advanced_page)
            self.assertEqual({name for name in advanced.kodi_names if name.endswith('.zip')},
                             {'plugin.video.homefx-' + package.validate() + '.zip'})
            # Ensure the fixture rejects the two browser-valid failure modes.
            for name in names:
                for invalid in ('<a class="download" href="{0}">{0}</a>',
                                '<a href="{0}">Download repository ZIP</a>'):
                    rejected = ListingLinks()
                    rejected.feed(invalid.format(name))
                    self.assertNotIn(name, rejected.kodi_names)

    def test_identical_site_is_accepted_but_changed_destination_is_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            site = self.copy_site(Path(temporary) / 'site')
            before = build_site._tree_bytes(site)
            self.assertEqual(build_site.build_site(site), site)
            self.assertEqual(build_site._tree_bytes(site), before)
            (site / 'index.html').write_text('existing release')
            with self.assertRaisesRegex(ValueError, 'Site output differs'):
                build_site.build_site(site)
            self.assertEqual((site / 'index.html').read_text(), 'existing release')
            self.assertEqual(list(Path(temporary).glob('.homefx-site-*')), [])

    def test_failed_verification_does_not_leave_publishable_partial_tree(self):
        with tempfile.TemporaryDirectory() as temporary:
            site = Path(temporary) / 'site'
            with patch.object(build_site.verify_repository, 'verify', side_effect=ValueError('bad')):
                with self.assertRaises(ValueError):
                    build_site.build_site(site)
            self.assertFalse(site.exists())
            self.assertEqual(list(Path(temporary).iterdir()), [])

    def test_guide_render_failure_does_not_promote_partial_site(self):
        with tempfile.TemporaryDirectory() as temporary:
            site = Path(temporary) / 'site'
            with patch.object(build_site.guide_page, 'build', side_effect=['first guide', ValueError('invalid guide')]):
                with self.assertRaises(ValueError):
                    build_site.build_site(site)
            self.assertFalse(site.exists())
            self.assertEqual(list(Path(temporary).iterdir()), [])

    def test_default_inventory_is_forwarded_and_failed_retention_never_downgrades(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'releases').mkdir()
            inventory = root / 'releases/inventory.json'
            inventory.write_text('invalid retention')
            original = build_site.repository.build
            with patch.object(build_site, 'ROOT', root), \
                    patch.object(build_site.repository, 'build', wraps=original) as builder:
                with self.assertRaises(ValueError):
                    build_site.build_site(root / 'site')
                self.assertEqual(builder.call_args.kwargs['retain_manifest'], inventory)
                self.assertEqual(builder.call_args.kwargs['channel'], 'preview')
            self.assertFalse((root / 'site').exists())

    def test_reviewed_retained_archive_is_in_public_tree_but_not_current_index(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'old-source'
            shutil.copytree(package.ADDON, source)
            manifest = source / 'addon.xml'
            manifest.write_text(manifest.read_text().replace('version="' + package.validate() + '"',
                                                            'version="0.0.1"', 1))
            archive = package.build(source, root / 'archives')
            inventory = root / 'inventory.json'
            inventory.write_text(json.dumps({'schema': 1, 'packages': [{
                'id': 'plugin.video.homefx', 'version': '0.0.1',
                'path': 'archives/' + archive.name,
                'sha256': hashlib.sha256(archive.read_bytes()).hexdigest()}]}))
            site = build_site.build_site(root / 'site', retain_manifest=inventory)
            retained = site / 'repository/plugin.video.homefx' / archive.name
            self.assertEqual(retained.read_bytes(), archive.read_bytes())
            verified = verify_repository.verify(site / 'repository', channel='preview')
            self.assertEqual(verified['retained'], 1)
            self.assertEqual(verified['current']['plugin.video.homefx'], package.validate())
            self.assertNotIn('version="0.0.1"', (site / 'repository/addons.xml').read_text())

    def test_unsafe_destination_and_package_output_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / 'target'
            target.mkdir()
            link = root / 'site'
            link.symlink_to(target, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'Unsafe site output'):
                build_site.build_site(link)
            site = root / 'actual-site'
            with self.assertRaisesRegex(ValueError, 'Package output must be outside site'):
                build_site.build_site(site, package_output=site / 'package')
            self.assertFalse(site.exists())
