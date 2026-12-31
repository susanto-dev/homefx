"""Bound full Home projections on an offline saved-folder visit."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_view
from tools.skin_folder import visit_folder
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_view import PlaylistView, playlist_view


class FolderCostTests(TestCase):
    def setUp(self):
        scope = ('synthetic-a', 1)
        items = (Title('movie', 10, 'Movie'),)
        pins = [Playlist(i, f'List {i}', scope[0], True, items) for i in range(1, 101)]
        self.probe = Mock(return_value=scope)
        self.catalogue = PlaylistCatalogue(*scope, pins, self.probe)
        self.rows = HomeRows(self.catalogue)
        for pin in pins:
            self.rows.pin(pin.id)
        self.selection = playlist_view(self.rows, 202, previous=100)
        self.probe.reset_mock()
        self.snapshot = Mock(return_value=(1, ['trakt-list:100'], ['a' * 64]))
        self.guard = Mock(return_value=None)
        movie = dict(kind='movie', trakt_id=10, id='trakt:movie:10', title='Movie',
                     item_ref='b' * 64, playable=False, watched=None)
        self.read = Mock(return_value=dict(items=[movie], guard=self.guard, unsupported_count=0))
        self.states = []

    def visit(self):
        return visit_folder(self.rows, self.selection, snapshot=self.snapshot, read_list=self.read,
                            show=lambda state, cards: self.states.append(state))

    def test_full_headers_only_for_initial_match_and_back(self):
        with (patch.object(self.rows, 'home', wraps=self.rows.home) as headers,
              patch.object(skin_view, '_plain', wraps=skin_view._plain) as plain,
              patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as preview):
            back = self.visit()
        self.assertEqual(back, self.selection)
        self.assertIsNot(back, self.selection)
        self.assertEqual(self.states, ['loading', 'ready'])
        self.assertEqual((headers.call_count, plain.call_count), (2, 400))
        self.assertEqual((self.probe.call_count, self.snapshot.call_count, self.guard.call_count), (14, 3, 3))
        self.read.assert_called_once_with('a' * 64)
        preview.assert_called_once_with(100, 'movie', page=1)

    def test_mismatched_neighbour_label_rejects_initial_selection(self):
        self.selection = replace(self.selection, labels=('Wrong',) + self.selection.labels[1:])
        self.assertEqual(self.visit(), PlaylistView('unavailable'))
        self.assertEqual(self.states, [])
        self.snapshot.assert_not_called()

    def test_neighbour_withdrawal_on_second_loading_probe_stops_before_video(self):
        def probe():
            if self.probe.call_count == 4:
                self.catalogue.revoke(1)
            return self.probe.return_value

        self.probe.side_effect = probe
        self.assertEqual(self.visit(), PlaylistView('unavailable'))
        self.assertEqual(self.states, ['loading'])
        self.snapshot.assert_not_called()
        self.assertIsNot(self.rows.revision, self.selection.revision)

    def test_withdrawal_outside_pins_keeps_current_selection(self):
        self.rows.unpin(1)
        self.selection = playlist_view(self.rows, 202, previous=100)
        self.guard.side_effect = lambda: self.catalogue.revoke(1)
        self.assertEqual(self.visit(), self.selection)
        self.assertEqual(self.states, ['loading', 'ready'])

    def test_hidden_pin_withdrawn_during_read_invalidates_selection(self):
        self.rows.hide(1)
        self.selection = playlist_view(self.rows, 202, previous=100)
        self.guard.side_effect = lambda: self.catalogue.revoke(1)
        self.assertEqual(self.visit(), PlaylistView('unavailable'))
        self.assertEqual(self.states, ['loading'])
        self.assertIsNot(self.rows.revision, self.selection.revision)
