"""Persist only the synthetic pin layout, recheck every list on restart."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_restart import SavedHome
from tools.skin_view import home_window


class RestartTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.scope = ('fixture_viewer', 4)
        self.card = Title('movie', 6378, 'Private title')
        self.mine = Playlist(971, 'Personal list', self.scope[0], True, (self.card,))
        self.public = Playlist(953, 'Public list', 'fixture_creator', False, (self.card,))

    def catalogue(self, lists=None):
        return PlaylistCatalogue(*self.scope, [self.mine, self.public] if lists is None else lists,
                                 lambda: self.scope)

    def create(self):
        editor = SavedHome(self.path, self.catalogue())
        editor.rows.pin(971)
        editor.rows.pin(953)
        editor.rows.move(953, 0)
        editor.rows.hide(971)
        editor.save()
        return editor

    def test_restart_reads_current_labels_and_retains_hidden_order(self):
        self.create()
        for file in self.path.iterdir():
            raw = file.read_bytes()
            for value in ('Personal list', 'fixture_viewer', 'Public list', 'Private title', 'fixture_creator'):
                self.assertNotIn(value.encode(), raw)
        updated = Playlist(953, 'Updated', 'fixture_creator', False, (Title('movie', 12, 'Current'),))
        editor = SavedHome(self.path, self.catalogue([self.mine, updated]))
        self.assertEqual([(h.id, v) for h, v in editor.rows.settings()], [(953, True), (971, False)])
        window = home_window(editor.rows, 201)
        self.assertEqual(len(window.rows), 1)
        self.assertIn('Updated', window.rows[0].heading)
        self.assertEqual(window.rows[0].cards, (('movie', 12, 'Current'),))
        editor.rows.unpin(953)
        editor.rows.pin(971)
        editor.save()
        self.assertEqual([h.id for h in SavedHome(self.path, self.catalogue()).rows.home()], [971])

    def test_withdrawn_and_reassigned_pins_stay_removed_on_later_grant(self):
        self.create()
        replacement = Playlist(953, 'Public list', 'other', False, (self.card,))
        self.assertEqual(SavedHome(self.path, self.catalogue([replacement])).rows.settings(), ())
        self.assertEqual(SavedHome(self.path, self.catalogue()).rows.settings(), ())

    def test_profile_change_prevents_write_and_wrong_generation_restore(self):
        editor = self.create()
        editor.rows.unpin(971)
        self.scope = ('fixture_viewer', 5)
        with self.assertRaises(PlaylistError):
            editor.save()
        with self.assertRaises(PlaylistError):
            SavedHome(self.path, self.catalogue())
        self.scope = ('fixture_viewer', 4)
        self.assertEqual(len(SavedHome(self.path, self.catalogue()).rows.settings()), 2)
        with self.assertRaises(PlaylistError):
            editor.rows.settings()

    def test_withdrawal_before_replacement_cannot_restore_a_new_pin_on_regrant(self):
        source = self.catalogue()
        editor = SavedHome(self.path, source)
        editor.rows.pin(971)
        editor.save()
        editor.rows.pin(953)
        read = editor._store._read_row

        def withdraw():
            snapshot = read()
            source.revoke(953)
            return snapshot

        with patch.object(editor._store, '_read_row', withdraw), self.assertRaisesRegex(PlaylistError, '^stale$'):
            editor.save()
        self.assertEqual(home_window(editor.rows, 201).state, 'unavailable')
        reopened = SavedHome(self.path, self.catalogue())
        self.assertEqual([row.id for row in reopened.rows.home()], [971])

    def test_edit_during_final_account_check_cannot_publish_a_hidden_row(self):
        editor = self.create()
        editor.rows.pin(971)
        source = editor.rows._snapshot()
        read = editor._store._read_row

        def hide():
            source._probe = lambda: self.scope
            editor.rows.hide(971)
            return self.scope

        def arm():
            snapshot = read()
            source._probe = hide
            return snapshot

        with patch.object(editor._store, '_read_row', arm), self.assertRaisesRegex(PlaylistError, '^stale$'):
            editor.save()
        reopened = SavedHome(self.path, self.catalogue())
        self.assertEqual([row.id for row in reopened.rows.home()], [953])

    def test_lost_update_retires_old_view(self):
        editor = self.create()
        peer = SavedHome(self.path, self.catalogue())
        peer.rows.unpin(971)
        peer.save()
        editor.rows.hide(953)
        with self.assertRaises(PlaylistError):
            editor.save()
        self.assertEqual(home_window(editor.rows, 201).state, 'unavailable')
        fresh = SavedHome(self.path, self.catalogue())
        self.assertEqual([(h.id, v) for h, v in fresh.rows.settings()], [(953, True)])

    def test_uncertain_save_does_not_automatically_replay(self):
        editor = self.create()
        editor.rows.unpin(971)
        save = editor._store.save

        def lost_reply(*args):
            save(*args)
            raise PlaylistError('unavailable')

        with patch.object(editor._store, 'save', side_effect=lost_reply) as attempt:
            for _ in range(2):
                with self.assertRaises(PlaylistError):
                    editor.save()
            self.assertEqual(attempt.call_count, 1)
        self.assertEqual(len(SavedHome(self.path, self.catalogue()).rows.settings()), 1)
