"""A remote can skip directly to a distant page of the focused Home pin."""
from unittest import TestCase
from unittest.mock import Mock, patch

import test_skin_remote as remote
from tools.skin_playlists import Playlist, Title


class HomePageTests(TestCase):
    def setUp(self):
        self.case = remote.RemoteTests()
        self.case.setUp()
        self.home = self.case.remote
        self.press = self.case.press

    def test_later_row_jump_only_projects_destination_and_preserves_vertical_trail(self):
        items = tuple(Title('movie', i, f'Film {i}') for i in range(1, 2001))
        self.case.load([Playlist(i, f'Row {i}', 'viewer', True, items) for i in range(1, 4)])
        first = self.press('down')
        self.press('down', 'right')
        prompt = Mock(side_effect=[9, 9])
        catalogue = self.case.catalogue
        with patch.object(catalogue, 'preview', wraps=catalogue.preview) as read:
            last = self.case.remote.pick_page(prompt)
            self.assertEqual(read.call_count, 1)
            self.assertEqual(read.call_args.args[0], 2)
        self.assertEqual(self.case.position(last), (201, 2, 100, 1, 'movie', 1982))
        self.assertEqual([len(call.args[0]) for call in prompt.call_args_list], [10, 10])
        self.assertEqual(self.press('select').panel.title, 'Film 1982')
        self.assertEqual(self.press('back'), last)
        self.assertEqual(self.press('up'), first)
        self.assertEqual(self.press('down'), last)

    def test_filtered_tail_clamps_slot_and_back_preserves_card_without_reloading(self):
        self.press('select', 'left', 'down', *(['right'] * 15))
        chosen = self.home.pick_page(lambda labels, focus: 2)
        self.assertEqual(self.case.position(chosen), (203, 1, 3, 9, 'show', 50))
        for answer in (-1, False, 3, None):
            with self.subTest(answer=answer):
                prompt = Mock(return_value=answer)
                with patch.object(self.case.catalogue, 'preview', side_effect=AssertionError):
                    self.assertEqual(self.home.pick_page(prompt), chosen)
                self.assertEqual(prompt.call_args.args[1], 2)
                self.assertEqual(prompt.call_args.args[0][-1], 'Page 3 · 41–50')

    def test_revocation_during_prompt_cannot_shift_to_another_pin(self):
        self.press('down')
        observed = []

        def revoke(*_):
            observed.append((self.home.press('right').state, self.home.close()))
            self.case.catalogue.revoke(1)
            return 1

        with patch.object(self.case.catalogue, 'preview', side_effect=AssertionError):
            self.assertEqual(self.home.pick_page(revoke).state, 'selection_lost')
        self.assertEqual(observed, [('busy', False)])

    def test_only_cards_offer_a_jump(self):
        prompt = Mock()
        self.assertEqual(self.home.pick_page(prompt).state, 'invalid')
        self.press('down', 'select')
        self.assertEqual(self.home.pick_page(prompt).state, 'invalid')
        self.home.close()
        self.assertEqual(self.home.pick_page(prompt).state, 'closed')
        prompt.assert_not_called()
