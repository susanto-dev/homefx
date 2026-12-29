"""Manifest coverage and private-store fail-closed checks without opening a profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tools import platform_readiness as platform
from resources.lib import debrid_store, request_limits, tmdb_cache, trakt_preferences, trakt_tokens


class PlatformReadinessTests(TestCase):
    def test_all_four_sources_remain_skin_independent(self):
        manifests = platform.manifests()
        self.assertEqual(set(manifests), {'plugin.video.homefx', 'plugin.video.homefx.development',
                                          'script.homefx.development', 'repository.homefx'})
        self.assertTrue(all(m['platform'] == 'all' for m in manifests.values()))

    def test_simulated_prerequisites_never_claim_device_success(self):
        report = platform.audit()
        self.assertIs(report['device_verified'], False)
        cases = report['simulated_private_storage']
        self.assertIn('profile permission', cases['Android or Linux with POSIX, fchmod and SQLite'])
        self.assertIn('missing SQLite', cases['POSIX without SQLite'])
        for key in ('POSIX without fchmod', 'Windows with SQLite'):
            self.assertIn('blocked by private file', cases[key])

    def test_manifest_regressions_require_review(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for source in platform._ADDONS.glob('*/addon.xml'):
                target = root / source.parent.name / 'addon.xml'
                target.parent.mkdir()
                target.write_bytes(source.read_bytes())
            self.assertEqual(platform.manifests(root), platform.manifests())
            for path in root.glob('*/addon.xml'):
                original = path.read_bytes()
                changes = [
                    (b'</platform>', b'<unexpected/></platform>'),
                    (b'<platform>all', b'<platform>linux'),
                    (b'</addon>', b'<requires><import addon="skin.example"/></requires></addon>'),
                    (b'</addon>', b'<extension point="xbmc.service"/></addon>'),
                ]
                if path.parent.name == 'repository.homefx':
                    changes.append((b'</dir>', b'</dir><unexpected/>'))
                else:
                    changes.extend([
                        (b'library="default.py"', b'library="default.py" library_linux="other.py"'),
                        (b'</provides>', b'<unexpected/></provides>'),
                        (b'</provides>', b'</provides><provides>audio</provides>'),
                        (b'version="3.0.1"/>', b'version="3.0.1"><unexpected/></import>'),
                    ])
                for old, new in changes:
                    self.assertIn(old, original)
                    path.write_bytes(original.replace(old, new))
                    with self.subTest(addon=path.parent.name, change=new), self.assertRaises(ValueError):
                        platform.manifests(root)
                path.write_bytes(original)
            (root / 'repository.homefx' / 'addon.xml').unlink()
            with self.assertRaisesRegex(ValueError, 'inventory'):
                platform.manifests(root)

    def test_unsupported_platforms_reject_private_stores_before_profile_access(self):
        for module, store, error, args in (
            (trakt_tokens, trakt_tokens.TokenStore, trakt_tokens.AuthError, ()),
            (trakt_preferences, trakt_preferences.AccountPreferences, trakt_preferences.PreferencesError, ()),
            (debrid_store, debrid_store.CredentialStore, debrid_store.AuthError, ()),
            (request_limits, request_limits.RequestLimits, request_limits.LimitError, ('trakt',)),
            (tmdb_cache, tmdb_cache.ArtworkCache, tmdb_cache.ArtworkError, ()),
        ):
            for host in (SimpleNamespace(name='nt', fchmod=lambda *_: None), SimpleNamespace(name='posix')):
                with self.subTest(store=store.__name__, host=host.name), patch.object(module, 'os', host), \
                        patch.object(module, 'Path', side_effect=AssertionError('profile access')) as path:
                    with self.assertRaises(error):
                        store(None, *args)
                    path.assert_not_called()
