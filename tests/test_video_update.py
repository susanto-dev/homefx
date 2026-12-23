"""Check local Development Video downloads without a real profile or Trakt configuration."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import build_development_test as builder
import check_video_update as update


CONFIG = {'HOMEFX_TRAKT_ENVIRONMENT': 'Development', 'TRAKT_CLIENT_ID': 'PRIVATE-client',
          'TRAKT_REDIRECT_URI': 'urn:homefx:PRIVATE-redirect'}


def record(path):
    with ZipFile(path) as archive:
        return json.loads(archive.read(builder.VIDEO_ID + '/resources/build.json'))


class VideoUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix='PRIVATE-')
        cls.addClassCleanup(temporary.cleanup)
        cls.root = Path(temporary.name)
        cls.current = builder.build(cls.root / 'current', CONFIG, video=True)
        cls.build = record(cls.current)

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
            self.assertIn('Source version: ' + self.build['source_version'], out.getvalue())
            self.assertIn('Runtime fingerprint: ' + self.build['runtime_sha256'], out.getvalue())
        return out.getvalue()

    def test_no_previous_zip_does_not_assume_an_identity(self):
        self.assertIn('Trakt app identity: not compared', self.run_check(self.current))

    def test_configuration_changes_are_visible_even_with_identical_runtime(self):
        for key in ('TRAKT_CLIENT_ID', 'TRAKT_REDIRECT_URI'):
            with self.subTest(key=key):
                config = dict(CONFIG)
                config[key] += '-previous'
                old = builder.build(self.root / key, config, video=True)
                self.assertNotEqual(old.name, self.current.name)
                self.assertEqual(record(old), self.build)
                self.assertIn('Trakt app identity: changed', self.run_check(self.current, '--previous', old))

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
        self.assertIn('Trakt app identity: unchanged', self.run_check(self.current, '--previous', old))
        self.run_check(old, status=1)

    def test_duplicate_identity_field_blocks_both_roles_even_with_valid_checksum(self):
        canonical = builder._configuration(CONFIG)
        duplicate = b'{"client_id":"PRIVATE-other",' + canonical[1:]
        with patch.object(builder, '_configuration', return_value=duplicate):
            ambiguous = builder.build(self.root / 'duplicate', CONFIG, video=True)
        self.run_check(ambiguous, status=1)
        self.run_check(self.current, '--previous', ambiguous, status=1)

    def test_earlier_layout_without_build_record_still_requires_video_members(self):
        sources = builder._sources(builder.ROOT, builder._configuration(CONFIG), video=True)
        del sources['resources/build.json'], sources['resources/lib/development_info.py']
        with patch.object(builder, '_sources', return_value=sources):
            old = builder.build(self.root / 'legacy', CONFIG, video=True)
            sources['resources/PRIVATE.txt'] = b'PRIVATE'
            unexpected = builder.build(self.root / 'unexpected', CONFIG, video=True)
        self.assertIn('Trakt app identity: unchanged', self.run_check(self.current, '--previous', old))
        self.run_check(old, status=1)
        self.run_check(self.current, '--previous', unexpected, status=1)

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
