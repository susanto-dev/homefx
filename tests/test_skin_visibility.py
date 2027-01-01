"""Select the pins to show on a synthetic Home without losing the others."""
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_details import open_details
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_restart import SavedHome
from tools.skin_view import home_window


class VisibilityTests(TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.scope = ('viewer', 4)
        self.lists = [
            Playlist(key, 'Queue $INFO[name]', 'viewer' if key % 2 else 'creator', bool(key % 2),
                     (Title('movie' if key % 2 else 'show', key, 'Title'),))
            for key in range(1, 101)
        ]

    def reopen(self):
        source = PlaylistCatalogue(*self.scope, self.lists, lambda: self.scope)
        return SavedHome(self.folder.name, source)

    def pinned(self, count=3):
        editor = self.reopen()
        for key in range(count, 0, -1):
            editor.rows.pin(key)
        editor.rows.hide(1)
        editor.save()
        return editor

    def test_pick_two_of_a_hundred_once_then_save_reopen_and_restore(self):
        editor = self.pinned(100)
        rows = editor.rows
        before = rows.settings()
        source = rows._snapshot()
        pick = Mock(return_value=[1, 84])
        with patch.object(source, '_pin_headers', wraps=source._pin_headers) as headers, patch.object(source, 'preview') as page:
            self.assertEqual(editor.choose_visible(pick), 'changed')
            self.assertLessEqual(headers.call_count, 2)
            page.assert_not_called()
        pick.assert_called_once()
        options, = pick.call_args.args
        self.assertEqual(len(options), 100)
        self.assertEqual(options[0], (100, 'Queue ＄INFO(name) · creator · Public', True))
        self.assertEqual(options[-1], (1, 'Queue ＄INFO(name) · viewer · Private', False))
        self.assertEqual([row.id for row in rows.home()], [84, 1])
        self.assertEqual([row.id for row in rows.home('movie')], [1])
        self.assertEqual([row.id for row in rows.home('show')], [84])
        self.assertEqual(self.reopen().rows.settings(), before)
        editor.save()
        fresh = self.reopen()
        self.assertEqual(fresh.rows.settings(), tuple((row, row.id in (1, 84)) for row, _ in before))
        with self.assertRaises(PlaylistError):
            fresh.rows.open_row(100)
        self.assertEqual(fresh.choose_visible(lambda _: ()), 'changed')
        self.assertEqual(home_window(fresh.rows, 201).state, 'empty')
        fresh.save()
        restored = self.reopen()
        self.assertEqual(restored.rows.home(), ())
        self.assertEqual(restored.choose_visible(lambda pins: [key for key, _, _ in pins]), 'changed')
        restored.save()
        self.assertEqual(self.reopen().rows.home(), tuple(row for row, _ in before))

    def test_empty_cancel_invalid_and_same_set_leave_focus_intact(self):
        pick = Mock()
        self.assertEqual(self.reopen().choose_visible(pick), 'empty')
        pick.assert_not_called()
        editor = self.pinned()
        rows = editor.rows
        before = rows.settings()
        details = open_details(rows, home_window(rows, 201), 3, 'movie', 3)
        self.assertEqual(editor.choose_visible(lambda _: None), 'cancelled')
        self.assertEqual(editor.choose_visible(Mock(side_effect=ValueError('private'))), 'cancelled')
        self.assertEqual(editor.choose_visible(lambda _: [2, 3]), 'unchanged')
        for invalid in (True, '1', [True], [1.0], [1, 1], [1, 4], [1, 2, 3, 4], [0], [[1]]):
            with self.subTest(reply=invalid):
                self.assertEqual(editor.choose_visible(lambda _: invalid), 'invalid')
        self.assertEqual(rows.settings(), before)
        self.assertEqual(details.card(rows), ('movie', 3, 'Title'))
        self.assertEqual(editor.choose_visible(lambda _: [3]), 'changed')
        with self.assertRaisesRegex(PlaylistError, '^selection_lost$'):
            details.card(rows)

    def test_reentrant_dialog_and_intervening_edit_do_not_overwrite_order(self):
        editor = self.pinned()
        nested = []

        def choose(_):
            nested.append(editor.choose_visible(lambda _: []))
            editor.rows.move(1, 0)
            return [1]

        self.assertEqual(editor.choose_visible(choose), 'stale')
        self.assertEqual(nested, ['busy'])
        self.assertEqual([(row.id, visible) for row, visible in editor.rows.settings()],
                         [(1, False), (3, True), (2, True)])

    def test_hidden_withdrawal_invalidates_the_entire_answer(self):
        editor = self.pinned()

        def choose(_):
            editor.rows._snapshot().revoke(1)
            return [3]

        self.assertEqual(editor.choose_visible(choose), 'stale')
        self.assertEqual([row.id for row in editor.rows.home()], [3, 2])
        editor.save()
        self.assertEqual([row.id for row, _ in self.reopen().rows.settings()], [3, 2])

    def test_profile_change_during_failed_picker_retires_editor(self):
        editor = self.pinned()

        def choose(_):
            self.scope = ('new_viewer', 4)
            raise RuntimeError('private')

        self.assertEqual(editor.choose_visible(choose), 'stale')
        self.scope = ('viewer', 4)
        self.assertEqual(home_window(editor.rows, 201).state, 'unavailable')
        with self.assertRaises(PlaylistError):
            editor.save()

    def test_later_profile_probe_cannot_rewrite_a_choice(self):
        editor = self.pinned()
        selected = [1]

        def choose(_):
            def probe():
                selected.clear()
                return self.scope

            editor.rows._snapshot()._probe = probe
            return selected

        self.assertEqual(editor.choose_visible(choose), 'changed')
        self.assertEqual(selected, [])
        self.assertEqual([row.id for row in editor.rows.home()], [1])

    def test_peer_save_wins_over_pending_visibility(self):
        editor = self.pinned()
        peer = self.reopen()
        self.assertEqual(editor.choose_visible(lambda _: [1]), 'changed')
        peer.rows.unpin(2)
        peer.save()
        with self.assertRaisesRegex(PlaylistError, '^stale$'):
            editor.save()
        self.assertEqual(self.reopen().rows.settings(), peer.rows.settings())
