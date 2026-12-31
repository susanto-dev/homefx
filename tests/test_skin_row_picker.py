"""A long Home can open one row directly without reading all preceding titles."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_remote import HomeRemote


class RowPickerTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        pins = [Playlist(i, f'Row [{i}]', 'viewer', True,
                         (Title('show' if i % 2 else 'movie', i, 'Sample'),)) for i in range(1, 101)]
        self.catalogue = PlaylistCatalogue(*self.scope, pins, lambda: self.scope)
        self.rows = HomeRows(self.catalogue)
        for pin in pins:
            self.rows.pin(pin.id)
        self.remote = HomeRemote(self.rows)
        self.remote.press('select')
        self.read = self.enterContext(patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview))

    def test_last_row_needs_one_preview_and_restores_on_back(self):
        choose = Mock(side_effect=[9, 9])
        card = self.remote.pick_row(choose)
        self.assertEqual(choose.call_args_list[0].args[0][-1], 'Rows 91–100')
        self.assertEqual(choose.call_args_list[1].args[0][-1], '100. Row (100) · viewer')
        self.assertEqual(card.window.rows[0].list_id, 100)
        self.assertEqual(self.read.call_count, 1)
        self.assertEqual(self.read.call_args.args[0], 100)
        self.assertEqual(self.remote.press('select').state, 'details')
        self.assertEqual(self.remote.press('back'), card)
        self.assertEqual(self.remote.press('up').state, 'filter')

    def test_movie_only_skips_hidden_and_does_not_open_the_next_pin(self):
        self.remote.press('right')
        for i in range(2, 82, 2):
            self.rows.hide(i)
        choose = Mock(return_value=2)
        card = self.remote.pick_row(choose)
        choose.assert_called_once()
        self.assertEqual(card.window.rows[0].list_id, 86)
        self.assertEqual(self.read.call_count, 1)
        self.assertEqual(self.remote.press('down').window.rows[0].list_id, 88)
        self.assertEqual(self.remote.press('up'), card)

    def test_cancel_or_invalid_answer_never_opens_any_row(self):
        for reply in ([-1], [True], [10], [8, None], [2, RuntimeError()]):
            self.assertEqual(self.remote.pick_row(Mock(side_effect=reply)).state, 'filter')
        self.read.assert_not_called()

    def test_lost_access_during_range_prevents_displaying_private_names(self):
        nested = []

        def switch(_):
            nested.append(self.remote.press('down').state)
            self.scope = ('other', 4)
            return 0

        self.assertEqual(self.remote.pick_row(switch).state, 'selection_lost')
        self.assertEqual(nested, ['busy'])
        self.read.assert_not_called()

    def test_reorder_during_choice_cannot_redirect_to_another_row(self):
        def reorder(labels):
            if labels[0].startswith('1.'):
                self.rows.move(1, 5)
            return 0

        self.assertEqual(self.remote.pick_row(reorder).state, 'selection_lost')
        self.read.assert_not_called()

    def test_saved_folder_for_row_100_returns_without_reading_neighbours(self):
        snapshot = Mock(return_value=(1, ['trakt-list:100'], ['a' * 64]))
        movie = dict(kind='movie', trakt_id=100, id='trakt:movie:100', title='Sample',
                     item_ref='b' * 64, playable=False, watched=None)
        reader = Mock(return_value=dict(items=[movie], guard=lambda: None, unsupported_count=0))
        display = Mock()
        original = self.remote.pick_row(Mock(side_effect=(9, 9)))
        reader.assert_not_called()
        self.assertEqual(self.remote.visit_folder(snapshot=snapshot, read_list=reader, show=display), original)
        self.assertEqual([call.args[0] for call in self.read.call_args_list], [100, 100])
        self.assertEqual([call.args[0] for call in display.call_args_list], ['loading', 'ready'])
        reader.assert_called_once_with('a' * 64)
        self.assertEqual(self.remote.press('up').state, 'filter')
