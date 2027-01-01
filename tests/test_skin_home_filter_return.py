"""One Down returns to the same Home title after visiting the filter bar."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote as home
from tools.skin_playlists import Playlist, Title


class FilterReturnTests(TestCase):
    def setUp(self):
        case = self.case = home.RemoteTests()
        case.setUp()
        films = tuple(Title('movie', i, f'Film {i}') for i in range(1, 2001))
        case.load([Playlist(i, f'Row {i}', 'viewer', True, films if i == 100 else films[:1])
                   for i in range(1, 101)])
        self.remote = case.remote
        case.press('select')
        self.remote.pick_row(Mock(side_effect=[9, 9]))
        self.hit = self.remote.find_title('Film 1999')
        self.assertEqual(case.position(self.hit), (201, 100, 100, 18, 'movie', 1999))
        self.read = self.enterContext(patch.object(case.catalogue, 'preview', wraps=case.catalogue.preview))

    def test_down_restores_a_fresh_page_after_cancelled_row_jump(self):
        self.case.press('up')
        self.assertEqual(self.remote.pick_row(lambda _: None).state, 'filter')
        self.read.assert_not_called()
        restored = self.case.press('down')
        self.assertEqual(self.case.position(restored), self.case.position(self.hit))
        self.assertIsNone(restored.matched)
        self.assertEqual(self.remote.find_next().state, 'invalid')
        self.read.assert_called_once_with(100, 'all', page=100)
        self.assertEqual(self.case.press('select').panel.title, 'Film 1999')

    def test_filter_change_or_tab_exit_starts_fresh(self):
        first = self.case.press('up', 'right', 'left', 'down')
        self.assertEqual(first.window.rows[0].list_id, 1)
        self.case.press('up')
        self.remote.pick_row(Mock(side_effect=[9, 9]))
        self.assertEqual(self.case.press('up', 'back', 'down').window.rows[0].list_id, 1)

    def test_changed_layout_cannot_redirect_down(self):
        self.case.press('up')
        self.case.rows.hide(1)
        self.assertEqual(self.case.press('down').state, 'selection_lost')
        self.read.assert_not_called()

    def test_lost_pin_does_not_open_a_neighbour(self):
        self.case.press('up')
        self.case.catalogue.revoke(100)
        self.assertEqual(self.case.press('down').state, 'selection_lost')
        self.read.assert_not_called()

    def test_withdrawal_during_page_read_blocks_restoration(self):
        self.case.press('up')
        preview = self.read._mock_wraps

        def withdraw(*args, **kwargs):
            result = preview(*args, **kwargs)
            self.case.catalogue.revoke(1)
            return result

        self.read.side_effect = withdraw
        self.assertEqual(self.case.press('down').state, 'selection_lost')
        self.read.assert_called_once()

    def test_miss_stays_unselected_until_new_navigation(self):
        self.assertFalse(self.remote.find_title('absent').matched)
        restored = self.case.press('up', 'down')
        self.assertIsNone(restored.card)
        self.assertEqual(self.case.press('select'), restored)
        self.assertEqual(self.case.press('right').card, 0)
