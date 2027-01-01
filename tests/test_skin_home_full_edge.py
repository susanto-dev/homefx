"""Remote repeat at the last card should never open a missing Home page."""
from unittest import TestCase
from unittest.mock import patch

import test_skin_remote as home
from tools.skin_playlists import Playlist


class FullEdgeTests(TestCase):
    def setUp(self):
        self.case = home.RemoteTests()
        self.case.setUp()
        self.press = self.case.press

    def test_holding_right_at_a_full_end_reads_no_previews(self):
        for keys in (('down',), ('select', 'right', 'down'), ('select', 'left', 'down')):
            with self.subTest(keys=keys):
                size = 20 if keys == ('down',) else 40
                self.case.load([Playlist(i, f'Row {i}', 'viewer', True, self.case.items[:size])
                                for i in range(1, 101)])
                last = self.press(*keys, *['right'] * 19)
                self.assertEqual(last.card, 19)
                source = self.case.catalogue
                with patch.object(source, 'preview', wraps=source.preview) as read, \
                        patch.object(source, 'current', wraps=source.current) as probe:
                    self.assertEqual(self.press(*['right'] * 10), last)
                    read.assert_not_called()
                    self.assertEqual(probe.call_count, 20)
                self.assertEqual(self.press('down').row, 1)
                self.assertEqual(self.press('up'), last)

    def test_second_page_reachable_and_last_page_remains_selected(self):
        self.case.load([Playlist(5, 'Two pages', 'viewer', True, self.case.items[:40])])
        self.press('down', *['right'] * 19)
        source = self.case.catalogue
        with patch.object(source, 'preview', wraps=source.preview) as read:
            last = self.press(*['right'] * 20)
            self.assertEqual((last.window.page, last.card), (2, 19))
            self.assertEqual(self.press('right'), last)
            read.assert_called_once()
        self.assertEqual(self.press(*['left'] * 20).window.page, 1)

    def test_last_probe_can_withdraw_either_visible_pin(self):
        for key in (1, 2):
            self.case.load([Playlist(i, 'Row', 'viewer', True, self.case.items[:20]) for i in (1, 2)])
            self.press('down', *['right'] * 19)
            source = self.case.catalogue
            current = source.current

            def check():
                if probe.call_count == 2:
                    source.revoke(key)
                return current()

            with patch.object(source, 'current', side_effect=check) as probe:
                self.assertEqual(self.press('right').state, 'selection_lost')
