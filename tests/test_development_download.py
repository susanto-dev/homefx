"""Direct-source Development downloads use fabricated public configuration only."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import shutil
import stat
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_development_test as builder
import build_site
import check_published
import check_reproducibility
import development_download as download
import guide_page
import unpack_site
from test_guide_page import PageElements
from test_site import ListingLinks

CONFIG = {'HOMEFX_TRAKT_ENVIRONMENT': 'Development', 'TRAKT_CLIENT_ID': 'fabricated-public-id',
          'TRAKT_REDIRECT_URI': 'urn:homefx:fabricated'}


def setUpModule():
    # Build once across scenario groups. Mutations use private copies.
    temporary = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(temporary.cleanup)
    DownloadFixture.prepare(Path(temporary.name))


class DownloadFixture(unittest.TestCase):
    @classmethod
    def prepare(cls, root):
        cls.root = root
        cls.plain = build_site.build_site(cls.root / 'plain')
        cls.site = build_site.build_site(cls.root / 'configured', development_environment=CONFIG)
        cls.files, _, cls.repository = check_published._verified_site(cls.site)
        cls.current = cls.repository['current']
        cls.bootstrap = 'repository.homefx-' + cls.current['repository.homefx'] + '.zip'
        cls.name = download.verify(cls.files)
        cls.pair = {name: cls.files[name] for name in (cls.name, cls.name + '.sha256')}


class ArchiveTests(DownloadFixture):
    """Reject incomplete, tampered and noncanonical Development downloads."""

    def rewrite(self, transform):
        with ZipFile(io.BytesIO(self.pair[self.name])) as source:
            entries = [(entry, source.read(entry)) for entry in source.infolist()]
        entries = transform(entries)
        output = io.BytesIO()
        with ZipFile(output, 'w') as archive:
            for entry, data in entries:
                archive.writestr(entry, data)
        data = output.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        name = download.PREFIX + builder.VERSION + '-' + digest + '.zip'
        return {name: data, name + '.sha256': (digest + '  ' + name + '\n').encode('ascii')}

    def reject(self, files):
        with self.assertRaisesRegex(download.DownloadError, '^invalid Development download$'):
            download.verify(files)

    def test_incomplete_extra_wrong_hash_and_checksum_pairs_fail(self):
        mutations = [
            {self.name: self.pair[self.name]},
            {self.name + '.sha256': self.pair[self.name + '.sha256']},
            dict(self.pair, **{self.name + '.extra': b'private'}),
            dict(self.pair, **{self.name: self.pair[self.name] + b'changed'}),
            dict(self.pair, **{self.name + '.sha256': b'wrong'}),
        ]
        for files in mutations:
            with self.subTest(names=sorted(files)):
                self.reject(files)
        with patch.object(builder, 'MAX_ZIP', len(self.pair[self.name]) - 1):
            self.reject(self.pair)

    def test_rehashed_unknown_members_paths_links_and_source_changes_fail(self):
        def append(name, mode=stat.S_IFREG | 0o644):
            def transform(entries):
                entry = ZipInfo(name)
                entry.external_attr = mode << 16
                return entries + [(entry, b'private')]
            return transform

        def linked_existing(entries):
            entries[0][0].external_attr = (stat.S_IFLNK | 0o777) << 16
            return entries

        def extra_metadata(entries):
            entries[0][0].comment = b'private'
            return entries

        transforms = [linked_existing, extra_metadata, append(builder.ADDON_ID + '/private-token.json'),
                      append('../outside'), append('/absolute'),
                      append(builder.ADDON_ID + '/link', stat.S_IFLNK | 0o777),
                      lambda entries: entries + [entries[0]],
                      lambda entries: [(entry, b'changed' if entry.filename.endswith('/default.py') else data)
                                       for entry, data in entries],
                      lambda entries: entries[1:]]
        for index, transform in enumerate(transforms):
            with self.subTest(index=index):
                self.reject(self.rewrite(transform))
        with patch.object(builder, 'MAX_TOTAL', 1):
            self.reject(self.pair)
        with patch.object(builder, 'MAX_FILE', 1):
            self.reject(self.pair)

    def test_rehashed_private_production_and_noncanonical_configuration_fail(self):
        valid = {'schema': 1, 'environment': 'Development', 'client_id': CONFIG['TRAKT_CLIENT_ID'],
                 'redirect_uri': CONFIG['TRAKT_REDIRECT_URI']}
        invalid = [dict(valid, client_secret='PRIVATE'), dict(valid, environment='Production'),
                   dict(valid, schema=True), dict(valid, redirect_uri='/PRIVATE'),
                   dict(valid, client_id=''), {'schema': 1}]
        values = [json.dumps(value).encode() for value in invalid]
        values.extend((b'x' * (download.MAX_CONFIG_BYTES + 1),
                       json.dumps(valid).encode(),  # valid values, noncanonical packaged bytes
                       json.dumps(valid).replace('"schema": 1', '"schema": 1, "schema": 1').encode()))
        for data in values:
            with self.subTest(size=len(data)):
                def transform(entries):
                    return [(entry, data if entry.filename == download.CONFIG_PATH else content)
                            for entry, content in entries]
                self.reject(self.rewrite(transform))


class PageTests(DownloadFixture):
    """Check listing links, build identifiers and the install and widget guides."""

    def test_download_is_listable_and_existing_repository_bytes_are_unchanged(self):
        plain_files, plain_dirs = build_site._tree_bytes(self.plain)
        files, directories = build_site._tree_bytes(self.site)
        self.assertEqual(directories, plain_dirs)
        video_name = download.verify(files, video=True)
        self.assertIsNotNone(video_name)
        self.assertEqual(set(files) - set(plain_files), set(self.pair) | {'advanced/' + name for name in self.pair} | {video_name, video_name + '.sha256'})
        self.assertNotIn(b'plugin.video.homefx.development', files['repository/addons.xml'])
        for name, data in plain_files.items():
            if name not in {'index.html', 'advanced/index.html', 'install.html', 'widgets.html'}:
                self.assertEqual(files[name], data)
        self.assertNotIn(b'script.homefx.development', files['repository/addons.xml'])
        self.assertEqual(download.verify(plain_files), None)

        links = ListingLinks()
        links.feed(files['index.html'].decode('utf-8'))
        self.assertNotIn(self.name, links.kodi_names)
        self.assertIn('advanced/', links.kodi_names)
        self.assertEqual({name for name in links.kodi_names if name.endswith('.zip')}, {video_name, self.bootstrap})
        advanced = ListingLinks()
        advanced.feed(files['advanced/index.html'].decode('utf-8'))
        self.assertIn(self.name, advanced.kodi_names)
        self.assertEqual(files['advanced/' + self.name], files[self.name])
        self.assertIn(video_name, links.kodi_names)
        self.assertIn('Program diagnostics', files['advanced/index.html'].decode('utf-8'))
        self.assertNotIn(CONFIG['TRAKT_CLIENT_ID'], files['index.html'].decode('utf-8'))
        self.assertEqual(build_site.build_site(self.site, development_environment=CONFIG), self.site)

    def test_channel_navigation_only_targets_available_downloads_and_guide_sections(self):
        version = self.current['plugin.video.homefx']
        archive = 'plugin.video.homefx-' + version + '.zip'
        digest = hashlib.sha256(self.files[archive]).hexdigest()
        video = download.verify_video(self.files)
        guides = {}
        for name in ('widgets.html', 'install.html'):
            guides[name] = ListingLinks()
            guides[name].feed(self.files[name].decode())

        for program in (None, self.name):
            for build in (None, video):
                with self.subTest(program=bool(program), video=bool(build)):
                    page = build_site._page(version, archive, self.bootstrap, digest, program, build)
                    main = ListingLinks()
                    main.feed(page)
                    self.assertEqual(main.viewport, 'width=device-width,initial-scale=1')
                    self.assertFalse({'form', 'script', 'iframe', 'input'} & set(main.tags))
                    self.assertIn('#preview', main.hrefs)
                    self.assertIn(self.bootstrap, main.kodi_names)
                    self.assertIn(self.bootstrap + '.sha256', main.hrefs)
                    self.assertIn('advanced/', main.kodi_names)
                    self.assertEqual('program diagnostics' in page, bool(program))
                    self.assertNotIn(self.name, main.hrefs)
                    self.assertNotIn(archive, main.hrefs)
                    self.assertTrue(set(guides) <= set(main.hrefs))
                    for target in ('#development', 'widgets.html#check-a-saved-row-after-restart',
                                   'install.html#check-the-installed-video-build', 'install.html#check-the-video-zip',
                                   'install.html#development-zip-updates', video.name, video.name + '.sha256'):
                        self.assertEqual(target in main.hrefs, bool(build), target)
                    for href in main.hrefs:
                        path, _, fragment = href.partition('#')
                        if fragment and (not path or path in guides):
                            destination = guides[path] if path else main
                            self.assertEqual(destination.ids.count(fragment), 1, href)
                    self.assertEqual(video.name in main.kodi_names, bool(build))
                    self.assertEqual('ZIP SHA-256: <code>' in page, bool(build))
                    advanced = ListingLinks()
                    advanced.feed(build_site._advanced_page(archive, program))
                    self.assertEqual(self.name in advanced.kodi_names, bool(program))
                    self.assertNotIn(video.name, advanced.hrefs)

    def test_video_build_record_matches_the_download_and_omits_configuration(self):
        name = download.verify(self.files, video=True)
        with ZipFile(io.BytesIO(self.files[name])) as archive:
            record = json.loads(archive.read(builder.VIDEO_ID + '/resources/build.json'))
        page = self.files['index.html'].decode('utf-8')
        self.assertEqual(page.count('Source version: <code>' + record['source_version'] + '</code>'), 1)
        self.assertEqual(page.count('Runtime fingerprint: <code>' + record['runtime_sha256'] + '</code>'), 1)
        digest = hashlib.sha256(self.files[name]).hexdigest()
        self.assertNotEqual(record['runtime_sha256'], digest)
        self.assertEqual(page.count('ZIP SHA-256: <code>' + digest + '</code>'), 1)
        self.assertEqual(self.files[name + '.sha256'], (digest + '  ' + name + '\n').encode())
        self.assertIn('href="' + name + '.sha256"', page)
        self.assertIn('href="install.html#development-zip-updates"', page)
        self.assertIn(b'id="development-zip-updates"', self.files['install.html'])
        for key in ('TRAKT_CLIENT_ID', 'TRAKT_REDIRECT_URI'):
            self.assertNotIn(CONFIG[key], page)
        plain = (self.plain / 'index.html').read_bytes()
        self.assertNotIn(b'Source version:', plain)
        self.assertNotIn(b'Runtime fingerprint:', plain)
        self.assertNotIn(b'ZIP SHA-256:', plain)
        self.assertNotIn(digest.encode(), plain)
        self.assertNotIn(record['runtime_sha256'].encode(), plain)

    def test_guide_checks_match_the_archive_and_keep_the_worksheet_blank(self):
        name = download.verify(self.files, video=True)
        with ZipFile(io.BytesIO(self.files[name])) as archive:
            record = json.loads(archive.read(builder.VIDEO_ID + '/resources/build.json'))
        digest = hashlib.sha256(self.files[name]).hexdigest()
        self.assertEqual(self.files[name + '.sha256'], (digest + '  ' + name + '\n').encode())

        # Changing only the public app settings must not change the TV fingerprint.
        other = dict(CONFIG, TRAKT_CLIENT_ID='second-fabricated-application')
        path = builder.build(self.root / 'other-app', other, video=True)
        changed = download.verify_video({p.name: p.read_bytes() for p in path.parent.iterdir()})
        new_digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertNotEqual(digest, new_digest)

        for guide, anchor in (('install', 'check-the-installed-video-build'),
                              ('widgets', 'check-a-saved-row-after-restart')):
            source = ROOT / 'docs' / (guide + '.md')
            filename = guide + '.html'
            plain = (self.plain / filename).read_text(encoding='utf-8')
            self.assertEqual(plain, guide_page.build(source, guide=guide))
            baseline = PageElements()
            baseline.feed(plain)
            self.assertFalse(baseline.definitions)
            self.assertNotIn(record['runtime_sha256'], plain)
            self.assertNotIn(digest, plain)
            for page, checksum in ((self.files[filename].decode(), digest),
                                   (guide_page.build(source, guide=guide, video=changed), new_digest)):
                with self.subTest(guide=guide, changed=checksum == new_digest):
                    parsed = PageElements()
                    parsed.feed(page)
                    self.assertEqual(parsed.ids, baseline.ids)
                    self.assertIn('#' + anchor, parsed.focus_targets)
                    self.assertEqual(parsed.contents, baseline.contents)
                    self.assertEqual(parsed.blocks, baseline.blocks)
                    self.assertIn('index.html#development', parsed.links)
                    self.assertFalse({'script', 'form', 'input', 'iframe'} & set(parsed.tags))
                    self.assertFalse(parsed.event_handlers)
                    self.assertEqual(parsed.definitions, [
                        (anchor, 'dt', 'Source version'), (anchor, 'dd', record['source_version']),
                        (anchor, 'dt', 'Runtime fingerprint'), (anchor, 'dd', record['runtime_sha256']),
                        (anchor, 'dt', 'ZIP SHA-256'), (anchor, 'dd', checksum),
                    ])
                    for value in (CONFIG['TRAKT_CLIENT_ID'], CONFIG['TRAKT_REDIRECT_URI'], other['TRAKT_CLIENT_ID']):
                        self.assertNotIn(value, page)

    def test_guide_rejects_missing_targets_and_invalid_build_fields(self):
        video = download.verify_video(self.files)
        for guide in ('install', 'widgets'):
            with self.assertRaises(ValueError):
                guide_page.render('# No matching heading', guide=guide, video=video)
        for invalid in (video._replace(source_version='<script>'),
                        video._replace(runtime_sha256='a' * 63),
                        video._replace(name='../' + video.name),
                        video._replace(name=video.name[:-4] + '"><script>.zip')):
            with self.assertRaises(ValueError):
                guide_page.build(ROOT / 'docs/install.md', video=invalid)

    def test_staged_guide_drift_or_unexpected_record_fails_before_fetch(self):
        video = download.verify_video(self.files)
        digest = hashlib.sha256(self.files[video.name]).hexdigest().encode()
        fingerprint = video.runtime_sha256.encode()
        for filename, field, replacement in (('install.html', digest, fingerprint),
                                             ('widgets.html', fingerprint, digest)):
            with self.subTest(guide=filename):
                page = self.files[filename]
                self.assertEqual(page.count(field), 1)
                self.reject_page(self.site, page.replace(field, replacement), filename)
                self.reject_page(self.plain, page, filename)

    def test_build_record_drift_with_intact_download_fails_before_fetch(self):
        page = self.files['index.html']
        video = download.verify_video(self.files)
        source = b'Source version: <code>' + video.source_version.encode() + b'</code>'
        fingerprint = b'Runtime fingerprint: <code>' + video.runtime_sha256.encode() + b'</code>'
        digest = hashlib.sha256(self.files[video.name]).hexdigest().encode()
        zip_field = b'ZIP SHA-256: <code>' + digest + b'</code>'
        # Prove a corrupted record stops the full check before fetching.
        self.assertEqual(page.count(source), 1)
        self.reject_page(self.site, page.replace(source, b''))
        # Vary only the page bytes against the same verified site and ZIPs.
        for label, fragment, replacement in [
                ('missing fingerprint', fingerprint, b''),
                ('missing ZIP digest', zip_field, b''),
                ('duplicate ZIP digest', zip_field, zip_field * 2),
                ('runtime as ZIP digest', zip_field, zip_field.replace(digest, video.runtime_sha256.encode())),
                ('stale source', source, b'Source version: <code>0.0.0</code>'),
                ('wrong fingerprint', fingerprint, b'Runtime fingerprint: <code>' + b'0' * 64 + b'</code>'),
                ('duplicate', fingerprint, fingerprint * 2)]:
            with self.subTest(change=label), patch.object(check_published, '_fetch') as fetch:
                self.assertIn(fragment, page)
                changed = dict(self.files)
                changed['index.html'] = page.replace(fragment, replacement)
                with self.assertRaisesRegex(check_published.PublishedCheckError,
                                            '^local Development Video build information$'):
                    check_published._verify_pages(changed, self.repository, self.name, video)
                fetch.assert_not_called()
        self.reject_page(self.plain, (self.plain / 'index.html').read_bytes() + source + fingerprint)
        self.reject_page(self.plain, (self.plain / 'index.html').read_bytes() + zip_field)

    def reject_page(self, source, page, filename='index.html'):
        with tempfile.TemporaryDirectory() as temporary:
            site = Path(temporary) / 'site'
            shutil.copytree(source, site)
            (site / filename).write_bytes(page)
            fetch = Mock()
            with self.assertRaisesRegex(check_published.PublishedCheckError, '^local site verification failed$'):
                check_published.check(site, fetch=fetch)
            fetch.assert_not_called()


class PublicationTests(DownloadFixture):
    """Verify builds, published bytes and artifact extraction."""

    def test_explicit_configuration_and_rebuild_failure_preserve_existing_output(self):
        before = build_site._tree_bytes(self.site)
        with self.assertRaisesRegex(ValueError, 'Site output differs'):
            build_site.build_site(self.site, development_environment=dict(CONFIG, TRAKT_CLIENT_ID='other-app'))
        self.assertEqual(build_site._tree_bytes(self.site), before)
        fresh = self.root / 'invalid-config'
        with self.assertRaises(builder.BuildError):
            build_site.build_site(fresh, development_environment={})
        self.assertFalse(fresh.exists())
        with patch.object(build_site, 'build_site', return_value='output') as build, redirect_stdout(io.StringIO()):
            build_site.main([], CONFIG)
            build.assert_called_once_with(development_environment=None)
            build.reset_mock()
            build_site.main(['--development'], CONFIG)
            build.assert_called_once_with(development_environment=CONFIG)

    def test_published_verifier_checks_every_download_byte_and_rejects_partial_extension(self):
        requests = []
        def fetch(url, limit, timeout):
            name = url.removeprefix(check_published.BASE_URL)
            requests.append(name)
            self.assertEqual(limit, len(self.files[name]) + 1)
            return self.files[name]
        result = check_published.check(self.site, fetch=fetch)
        self.assertEqual(set(requests), set(self.files))
        self.assertEqual(result['files'], len(self.files))
        self.assertIn(self.name, requests)
        for bad in (self.name, self.name + '.sha256'):
            def corrupted(url, limit, timeout):
                name = url.removeprefix(check_published.BASE_URL)
                return b'wrong' if name == bad else self.files[name]
            with self.subTest(corrupt=bad):
                deadline = time.monotonic() + check_published.TOTAL_TIMEOUT
                with self.assertRaises(check_published.PublishedCheckError) as error:
                    check_published._compare(self.files, corrupted, deadline)
                self.assertEqual(str(error.exception), 'published content mismatch; file: ' + bad)
        with tempfile.TemporaryDirectory() as temporary:
            site = Path(temporary) / 'site'
            shutil.copytree(self.site, site)
            (site / (self.name + '.sha256')).unlink()
            fetch = Mock()
            with self.assertRaises(check_published.PublishedCheckError):
                check_published.check(site, fetch=fetch)
            fetch.assert_not_called()
            (site / self.name).unlink()
            with self.assertRaises(check_published.PublishedCheckError):
                check_published.check(site, fetch=fetch)
            fetch.assert_not_called()
            (site / self.name).write_bytes(self.pair[self.name])
            (site / (self.name + '.sha256')).write_bytes(self.pair[self.name + '.sha256'])
            (site / 'index.html').write_text('missing link')
            with self.assertRaises(check_published.PublishedCheckError):
                check_published.check(site, fetch=fetch)
            fetch.assert_not_called()

    def test_unpack_accepts_configured_site_and_rejects_tampered_download_without_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / 'site.tar'
            with tarfile.open(archive, 'w') as bundle:
                bundle.add(self.site, arcname='.')
            unpack_site.unpack(archive, root / 'valid')
            self.assertEqual(check_published._expected(root / 'valid'), self.files)
            (root / 'valid' / self.name).write_bytes(b'wrong')
            with tarfile.open(archive, 'w') as bundle:
                bundle.add(root / 'valid', arcname='.')
            with self.assertRaises(unpack_site.UnpackError):
                unpack_site.unpack(archive, root / 'invalid')
            self.assertFalse((root / 'invalid').exists())

    def test_configured_reproducibility_and_cli_require_explicit_opt_in(self):
        result = check_reproducibility.check(development_environment=CONFIG)
        self.assertEqual(result['site_files'], len(self.files))
        with patch.object(check_reproducibility, 'check', return_value=result) as check, redirect_stdout(io.StringIO()):
            check_reproducibility.main([], CONFIG)
            check.assert_called_once_with(development_environment=None)
            check.reset_mock()
            check_reproducibility.main(['--development'], CONFIG)
            check.assert_called_once_with(development_environment=CONFIG)
