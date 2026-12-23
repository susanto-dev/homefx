"""Target Kodi's Python grammar without reinterpreting published archive history."""
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import package
import repository
from tools import check_quality


PYTHON_311 = b'try:\n    raise ExceptionGroup("synthetic", [ValueError()])\nexcept* ValueError:\n    pass\n'
PYTHON_312 = b'type SyntheticAlias = int\n'


class PythonPolicyTests(unittest.TestCase):
    def test_current_source_accepts_python311_exception_groups(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / 'source'
            shutil.copytree(package.ADDON, source)
            (source / 'default.py').write_bytes(PYTHON_311)
            self.assertEqual(package.validate(source), package.validate())
            archive = package.build(source, Path(temporary) / 'out')
            self.assertTrue(archive.is_file())

    def test_current_source_rejects_python312_only_syntax(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / 'source'
            shutil.copytree(package.ADDON, source)
            (source / 'default.py').write_bytes(PYTHON_312)
            output = Path(temporary) / 'out'
            with self.assertRaises(SyntaxError):
                package.build(source, output)
            self.assertFalse(output.exists())

    def video_manifest(self, version):
        manifest = package.parse_manifest((package.ADDON / 'addon.xml').read_bytes())
        manifest.set('version', version)
        return manifest

    def test_existing_video_versions_keep_legacy_python38_syntax(self):
        for version in ('0.8.0', '0.16.1', '0.17.0', '0.17.1', '0.17.2'):
            with self.subTest(version=version):
                manifest = self.video_manifest(version)
                repository._retained_contract(manifest, {'default.py': b'pass\n'}, 'plugin.video.homefx')
                with self.assertRaisesRegex(ValueError, '^Invalid retained Python syntax$'):
                    repository._retained_contract(manifest, {'default.py': PYTHON_311}, 'plugin.video.homefx')

    def test_future_video_versions_accept_python311_but_not_python312(self):
        for version in ('0.17.3', '0.18.0', '1.0.0'):
            with self.subTest(version=version):
                manifest = self.video_manifest(version)
                repository._retained_contract(manifest, {'default.py': PYTHON_311}, 'plugin.video.homefx')
                with self.assertRaisesRegex(ValueError, '^Invalid retained Python syntax$'):
                    repository._retained_contract(manifest, {'default.py': PYTHON_312}, 'plugin.video.homefx')

    def test_repository_archive_contract_is_not_broadened_with_video_policy(self):
        manifest = package.parse_manifest((repository.REPOSITORY / 'addon.xml').read_bytes())
        repository._retained_contract(manifest, {'fixture.py': b'pass\n'}, 'repository.homefx')
        with self.assertRaisesRegex(ValueError, '^Invalid retained Python syntax$'):
            repository._retained_contract(manifest, {'fixture.py': PYTHON_311}, 'repository.homefx')

    def test_reuse_requires_identical_bytes_and_policy_and_does_not_remember_failures(self):
        checks = repository._SyntaxChecks()
        current = self.video_manifest('0.17.3')
        legacy = self.video_manifest('0.17.2')

        def verify(manifest, data):
            repository._retained_contract(manifest, {'default.py': data}, 'plugin.video.homefx', checks)

        verify(current, PYTHON_311)
        for manifest, data in ((legacy, PYTHON_311), (current, PYTHON_312),
                               (current, PYTHON_311 + b'\xff'), (current, PYTHON_311 + b'\0')):
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, '^Invalid retained Python syntax$'):
                    verify(manifest, data)
        current.find('requires/import').set('version', '2.0.0')
        with self.assertRaisesRegex(ValueError, '^Invalid retained video contract$'):
            verify(current, PYTHON_311)

    def test_both_syntax_budgets_bound_reuse_without_skipping_validation(self):
        for entries, size in ((1, 100), (10, 4)):
            with self.subTest(entries=entries, size=size):
                checks = repository._SyntaxChecks()
                checks.MAX_ENTRIES, checks.MAX_BYTES = entries, size
                with patch.object(repository.ast, 'parse', wraps=repository.ast.parse) as parse:
                    for data in (b'pass', b'pass', b'x=1', b'x=1', b'pass'):
                        checks.check(data, (3, 11))
                    self.assertEqual([call.args[0] for call in parse.call_args_list], ['pass', 'x=1', 'x=1'])
                with self.assertRaisesRegex(ValueError, '^Invalid retained Python syntax$'):
                    checks.check(b'x=', (3, 11))

    def test_retention_shares_syntax_results_only_within_one_build(self):
        ident = 'plugin.video.homefx'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            records = []
            for version in ('0.17.3', '0.17.4'):
                path = root / f'{ident}-{version}.zip'
                manifest = self.video_manifest(version)
                with ZipFile(path, 'w') as archive:
                    archive.writestr(ident + '/addon.xml', ET.tostring(manifest))
                    for name in ('LICENSE', 'resources/art/icon.png'):
                        archive.write(package.ADDON / name, ident + '/' + name)
                    for name in ('default.py', 'resources/__init__.py', 'resources/lib/__init__.py'):
                        archive.writestr(ident + '/' + name, PYTHON_311)
                records.append((dict(id=ident, version=version, sha256=hashlib.sha256(path.read_bytes()).hexdigest()), path))
            with patch.object(repository.ast, 'parse', wraps=repository.ast.parse) as parse:
                for attempt in (1, 2):
                    staged = root / str(attempt)
                    (staged / ident).mkdir(parents=True)
                    repository._retain(records, staged, {ident: '0.17.5'})
                    self.assertEqual(parse.call_count, attempt)
                    for _, source in records:
                        self.assertEqual((staged / ident / source.name).read_bytes(), source.read_bytes())

    def test_quality_gate_targets_python311(self):
        with patch.object(check_quality.importlib.metadata, 'version', return_value=check_quality.RUFF_VERSION), \
                patch.object(check_quality.subprocess, 'run') as run:
            run.return_value.returncode = 0
            self.assertEqual(check_quality.check(), 0)
        command = run.call_args.args[0]
        self.assertEqual(command[command.index('--target-version') + 1], 'py311')
        self.assertFalse(run.call_args.kwargs.get('shell', False))
