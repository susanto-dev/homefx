"""Private profile pin checkpoint tests using temporary synthetic directories."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools.skin_playlists import PlaylistError
from tools.skin_store import SkinStore


def pins(count):
    return [[f'{i:064x}', i % 2 == 0] for i in range(count)]


class SkinStoreTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.profile = Path(folder.name)
        self.scope = ('private-synthetic-viewer', 4)
        self.store = self.reopen()
        self.namespace, revision, data = self.store.load()
        self.assertEqual((revision, data), (0, []))

    def reopen(self):
        return SkinStore(self.profile, lambda: self.scope)

    def test_maximum_layout_survives_reopen_without_raw_identity_or_aliases(self):
        self.assertRegex(self.namespace, r'^[0-9a-f]{64}$')
        data = pins(100)
        self.assertEqual(self.store.save(self.namespace, 0, data), 1)
        data[0][1] = False
        self.assertEqual(self.reopen().load(), (self.namespace, 1, pins(100)))
        self.store.load()[2].clear()
        self.assertEqual(self.store.load()[2], pins(100))
        self.assertLessEqual(self.store._path.stat().st_size, 16 * 1024)
        self.assertEqual(self.store._path.stat().st_mode & 0o077, 0)
        for path in self.profile.iterdir():
            self.assertNotIn(self.scope[0].encode(), path.read_bytes())
            self.assertNotIn(self.scope[0], path.name)

    def test_stale_editor_cannot_overwrite_newer_changes_or_clear(self):
        editor = self.reopen()
        namespace, old, _ = editor.load()
        first = self.store.save(namespace, old, pins(2))
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            editor.save(namespace, old, [])
        self.assertEqual(editor.load(), (namespace, first, pins(2)))
        current = editor.save(namespace, first, [])
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            self.store.save(namespace, first, pins(3))
        self.assertEqual(self.reopen().load(), (namespace, current, []))

    def test_even_an_empty_checkpoint_is_bound_to_account_generation_and_profile(self):
        original = self.scope
        for scope in [('other', 4), (original[0], 5), (original[0], True), None]:
            self.scope = scope
            with self.assertRaises(PlaylistError):
                self.store.save(self.namespace, 0, pins(1))
            with self.assertRaises(PlaylistError):
                self.reopen().load()
        self.scope = original
        with TemporaryDirectory() as folder:
            second = SkinStore(folder, lambda: self.scope)
            namespace, _, _ = second.load()
            self.assertNotEqual(namespace, self.namespace)
            with self.assertRaises(PlaylistError):
                second.save(self.namespace, 0, pins(1))
        self.assertEqual(self.store.load(), (self.namespace, 0, []))

    def test_switch_after_read_vetoes_save_before_replacement(self):
        original = self.scope
        read = self.store._read_row

        def switch():
            result = read()
            self.scope = ('replacement', 4)
            return result

        with patch.object(self.store, '_read_row', switch), self.assertRaises(PlaylistError):
            self.store.save(self.namespace, 0, pins(1))
        self.scope = original
        self.assertEqual(self.reopen().load(), (self.namespace, 0, []))

    def test_replacement_failure_preserves_previous_layout(self):
        self.store.save(self.namespace, 0, pins(2))
        with patch('resources.lib.state.os.replace', side_effect=OSError('private-path')):
            with self.assertRaisesRegex(PlaylistError, '^unavailable$'):
                self.store.save(self.namespace, 1, pins(3))
        self.assertEqual(self.reopen().load(), (self.namespace, 1, pins(2)))

    def test_invalid_edits_and_damaged_records_do_not_replace_or_reset(self):
        path = self.store._path
        self.store.save(self.namespace, 0, pins(2))
        saved = path.read_bytes()
        for data in (pins(101), [['private-title', True]], pins(1) * 2, [['a' * 64, 1]]):
            with self.assertRaises(PlaylistError):
                self.store.save(self.namespace, 1, data)
            self.assertEqual(path.read_bytes(), saved)
        for revision in (True, 1.0, -1):
            with self.assertRaises(PlaylistError):
                self.store.save(self.namespace, revision, [])
        bad = json.loads(saved)
        bad[-1] = [['private-title', True]]
        for raw in (b'[', b'["v1"]', json.dumps(bad).encode(), saved + b' ' * 16384):
            path.write_bytes(raw)
            with self.assertRaises(PlaylistError):
                self.reopen().load()
            with self.assertRaises(PlaylistError):
                self.store.save(self.namespace, 1, [])
            self.assertEqual(path.read_bytes(), raw)

    def test_missing_or_exposed_checkpoint_cannot_authorize_a_fresh_layout(self):
        path = self.store._path
        path.chmod(0o644)
        with self.assertRaises(PlaylistError):
            self.reopen().load()
        path.unlink()
        with self.assertRaises(PlaylistError):
            self.reopen().load()
        self.assertFalse(path.exists())
