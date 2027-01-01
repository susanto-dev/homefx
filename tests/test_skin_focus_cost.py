"""Repeated Home card checks need only the selected row, including on Video return."""
from unittest import TestCase
from unittest.mock import Mock, patch

from test_skin_source import MOVIE, local
from tools.skin_details import open_details
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_source import SkinSource
from tools.skin_view import home_window


class FocusCostTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        lists = [Playlist(i, f'Row {i}', 'viewer', True,
                          tuple(Title('movie', key, f'Film [{i}] {key}') for key in range(1, 21)))
                 for i in range(1, 6)]
        self.catalogue = PlaylistCatalogue(*self.scope, lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        for item in lists:
            self.rows.pin(item.id)
        self.window = home_window(self.rows, 201, count=4)
        self.details = open_details(self.rows, self.window, 3, 'movie', 8)
        self.probe.reset_mock()

    def test_choice_and_return(self):
        source = SkinSource(self.rows, lambda: False)
        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as preview:
            self.assertEqual(source.choose(self.details, MOVIE, requested=True, local=[local(MOVIE)],
                                           picker=lambda *_: 0), 'accepted')
            source.local_callbacks.callback('onPlayBackStopped')()
            self.assertEqual([call.args[0] for call in preview.call_args_list], [3] * 30)
            self.assertEqual(self.probe.call_count, 371)
            preview.reset_mock()
            self.assertEqual(self.details.return_focus(self.rows), (self.window, 2, 7))
            self.assertEqual([call.args[0] for call in preview.call_args_list], [1, 2, 3, 4])

    def test_focus_is_not_a_license_to_read_the_next_header(self):
        from dataclasses import replace

        with patch.object(self.catalogue, 'preview', wraps=self.catalogue.preview) as preview:
            with self.assertRaises(PlaylistError):
                replace(self.details, _row_id=5).card(self.rows)
            preview.assert_not_called()
            self.assertEqual(self.details.card(self.rows), ('movie', 8, 'Film (3) 8'))

    def test_withdrawal_during_each_row_check_loses_the_selection(self):
        for position in range(1, 13):
            with self.subTest(position=position):
                self.setUp()

                def probe():
                    if self.probe.call_count == position:
                        self.catalogue.revoke(2)
                    return self.scope

                self.probe.side_effect = probe
                with self.assertRaises(PlaylistError):
                    self.details.card(self.rows)
