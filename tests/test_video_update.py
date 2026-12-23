"""Check local Development Video downloads without a real profile or Trakt configuration."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_STORED

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import build_development_test as builder
import check_video_update as update
import development_download as download


CONFIG = {'HOMEFX_TRAKT_ENVIRONMENT': 'Development', 'TRAKT_CLIENT_ID': 'PRIVATE-client',
          'TRAKT_REDIRECT_URI': 'urn:homefx:PRIVATE-redirect'}


def record(path):
    with ZipFile(path) as archive:
        return json.loads(archive.read(builder.VIDEO_ID + '/resources/build.json'))


def files(path):
    sidecar = path.with_suffix('.zip.sha256')
    return {path.name: path.read_bytes(), sidecar.name: sidecar.read_bytes()}


class VideoUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix='PRIVATE-')
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        cls.current = builder.build(cls.root / 'current', CONFIG, video=True)
        cls.build = record(cls.current)
        cls.digest = hashlib.sha256(cls.current.read_bytes()).hexdigest()

    def run_check(self, *args, status=0):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = update.main(list(map(str, args)))
        self.assertEqual(code, status)
        if status:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(err.getvalue(), 'Development Video update check failed.\n')
        else:
            self.assertEqual(err.getvalue(), '')
            self.assertNotIn('PRIVATE', out.getvalue())
            self.assertIn('ZIP SHA-256: ' + self.digest, out.getvalue().splitlines())
            self.assertIn('Source version: ' + self.build['source_version'], out.getvalue())
            self.assertIn('Runtime fingerprint: ' + self.build['runtime_sha256'], out.getvalue())
        return out.getvalue()

    def assert_comparison(self, previous, *, same_zip, same_runtime, same_app):
        args = () if previous is None else ('--previous', previous)
        output = self.run_check(self.current, *args)
        current = files(self.current)
        prior = files(previous) if previous is not None else None
        expected = download.VideoDownload(self.current.name, self.build['source_version'], self.build['runtime_sha256'])
        result = download.compare_video_details(current, prior)
        self.assertEqual(result.download, expected)
        self.assertEqual(result.zip_sha256, self.digest)
        self.assertNotIn('PRIVATE', repr(result))
        labels = {None: 'not compared', True: 'unchanged', False: 'changed'}
        for field, actual, wanted in (('ZIP bytes', result.same_zip, same_zip),
                                      ('Runtime files', result.same_runtime, same_runtime),
                                      ('Trakt app identity', result.same_app, same_app)):
            self.assertIs(actual, wanted)
            self.assertEqual(output.splitlines().count(field + ': ' + labels[wanted]), 1)
        # Callers using the original two-value API still receive the app comparison.
        verified, same = download.compare_video(current, prior)
        self.assertEqual(verified, expected)
        self.assertIs(same, same_app)
        self.assertIn('Installation and login remain unverified', output)
        return output

    def previous_with(self, directory, changes):
        sources = builder._sources(builder.ROOT, builder._configuration(CONFIG), video=True)
        for member, contents in changes.items():
            if contents is None:
                del sources[member]
            else:
                sources[member] = contents
        with patch.object(builder, '_sources', return_value=sources):
            return builder.build(self.root / directory, CONFIG, video=True)

    def test_no_previous_zip_does_not_assume_an_identity(self):
        output = self.assert_comparison(None, same_zip=None, same_runtime=None, same_app=None)
        self.assertIn('--previous', output)

    def test_identical_bytes_at_a_different_path_match_every_comparison(self):
        old = shutil.copytree(self.current.parent, self.root / 'PRIVATE-saved') / self.current.name
        output = self.assert_comparison(old, same_zip=True, same_runtime=True, same_app=True)
        self.assertIn('Skip reinstalling', output)

    def test_repacking_without_compression_changes_only_zip_bytes(self):
        with patch.object(builder, 'ZIP_DEFLATED', ZIP_STORED):
            old = builder.build(self.root / 'repacked', CONFIG, video=True)
        self.assertNotEqual(old.name, self.current.name)
        output = self.assert_comparison(old, same_zip=False, same_runtime=True, same_app=True)
        self.assertIn('Only packaging or build metadata differs', output)

    def test_prior_build_metadata_does_not_define_runtime_or_leak_into_output(self):
        for label, data in (('missing', None), ('different', b'{"source_version":"PRIVATE-old"}')):
            with self.subTest(record=label):
                old = self.previous_with(label, {'resources/build.json': data})
                self.assert_comparison(old, same_zip=False, same_runtime=True, same_app=True)
                self.run_check(old, status=1)

    def test_stale_build_record_cannot_hide_changed_runtime_and_old_code_never_runs(self):
        marker = self.root / 'PRIVATE-executed'
        code = f'from pathlib import Path\nPath({str(marker)!r}).touch()\n'.encode()
        old = self.previous_with('stale', {'default.py': code})
        self.assertEqual(record(old), self.build)
        self.assert_comparison(old, same_zip=False, same_runtime=False, same_app=True)
        self.run_check(old, status=1)
        self.assertFalse(marker.exists())

    def test_configuration_changes_are_visible_even_with_identical_runtime(self):
        for key in ('TRAKT_CLIENT_ID', 'TRAKT_REDIRECT_URI'):
            with self.subTest(key=key):
                config = dict(CONFIG)
                config[key] += '-previous'
                old = builder.build(self.root / key, config, video=True)
                self.assertNotEqual(old.name, self.current.name)
                self.assertEqual(record(old), self.build)
                output = self.assert_comparison(old, same_zip=False, same_runtime=True, same_app=False)
                self.assertIn('separate local profile scope', output)

    def test_app_change_warning_takes_priority_even_when_runtime_changed_too(self):
        previous = dict(CONFIG, TRAKT_CLIENT_ID='PRIVATE-earlier')
        old = self.previous_with('both', {
            'resources/development.json': builder._configuration(previous),
            'LICENSE': b'PRIVATE-other bundled file',
        })
        output = self.assert_comparison(old, same_zip=False, same_runtime=False, same_app=False)
        self.assertIn('Pause before installing', output)
        self.assertNotIn('After updating', output)

    def test_other_runtime_is_comparable_but_not_verified_as_the_current_build(self):
        read = builder._read

        def older_source(path):
            data = read(path)
            if path.name == 'default.py':
                return b'raise AssertionError("PRIVATE archive must never run")\n'
            return data

        # Build a different runtime with a consistent build record, ZIP name and checksum.
        with patch.object(builder, '_read', older_source):
            old = builder.build(self.root / 'older', CONFIG, video=True)
        self.assertNotEqual(record(old)['runtime_sha256'], self.build['runtime_sha256'])
        output = self.assert_comparison(old, same_zip=False, same_runtime=False, same_app=True)
        self.assertIn('restart Kodi', output)
        self.assertNotIn(record(old)['runtime_sha256'], output)
        self.run_check(old, status=1)

    def test_duplicate_identity_field_blocks_both_roles_even_with_valid_checksum(self):
        canonical = builder._configuration(CONFIG)
        duplicate = b'{"client_id":"PRIVATE-other",' + canonical[1:]
        with patch.object(builder, '_configuration', return_value=duplicate):
            ambiguous = builder.build(self.root / 'duplicate', CONFIG, video=True)
        self.run_check(ambiguous, status=1)
        self.run_check(self.current, '--previous', ambiguous, status=1)

    def test_earlier_layout_without_build_record_still_requires_video_members(self):
        legacy = {'resources/build.json': None, 'resources/lib/development_info.py': None}
        old = self.previous_with('legacy', legacy)
        unexpected = self.previous_with('unexpected', {**legacy, 'resources/PRIVATE.txt': b'PRIVATE'})
        self.assert_comparison(old, same_zip=False, same_runtime=False, same_app=True)
        self.run_check(old, status=1)
        self.run_check(self.current, '--previous', unexpected, status=1)

    def test_private_configuration_is_rejected_without_a_partial_comparison(self):
        config = json.loads(builder._configuration(CONFIG))
        config['access_token'] = 'PRIVATE-value'
        raw = (json.dumps(config, sort_keys=True, separators=(',', ':')) + '\n').encode()
        old = self.previous_with('sensitive', {'resources/development.json': raw})
        self.run_check(old, status=1)
        self.run_check(self.current, '--previous', old, status=1)
        for compare in (download.compare_video_details, download.compare_video):
            with self.assertRaisesRegex(download.DownloadError, '^invalid Development download$'):
                compare(files(self.current), files(old))

    def test_invalid_or_symlinked_inputs_do_not_produce_partial_reports(self):
        pair = self.root / 'copy'
        pair.mkdir()
        archive = pair / self.current.name
        checksum = archive.with_suffix('.zip.sha256')
        original = self.current.with_suffix('.zip.sha256')
        shutil.copyfile(self.current, archive)
        self.run_check(archive, status=1)
        checksum.write_bytes(original.read_bytes().replace(b'  ', b' PRIVATE-'))
        self.run_check(self.current, '--previous', archive, status=1)
        checksum.unlink()
        checksum.symlink_to(original)
        self.run_check(archive, status=1)
        checksum.unlink()
        shutil.copyfile(original, checksum)
        archive.unlink()
        archive.symlink_to(self.current)
        self.run_check(self.current, '--previous', archive, status=1)
        alias = self.root / 'linked'
        alias.symlink_to(self.current.parent, target_is_directory=True)
        self.run_check(alias / self.current.name, status=1)
