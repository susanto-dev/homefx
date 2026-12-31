"""Bounded page choices over a single already-requested fixture."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_unified_search
from tools.skin_home import HomeRows
from tools.skin_playlists import PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote


class PagePickerTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 1)
        self.remote = SearchRemote(HomeRows(PlaylistCatalogue(*self.scope, [], lambda: self.scope)))
        self.remote.edit(402, 'Night')
        self.remote.flush()

    def open(self, count=1983):
        fixture = tuple(Title('movie', n, f'Night {n}') for n in range(1, count + 1))
        return self.remote.press('select', fixture=fixture)

    def test_range_then_short_page_and_return_to_same_card(self):
        with patch.object(skin_unified_search, '_trakt_page', wraps=skin_unified_search._trakt_page) as read:
            self.open()
            for _ in range(4):
                self.remote.press('right')
            prompt = Mock(side_effect=[9, 9])
            card = self.remote.pick_page(prompt)
            self.assertEqual((card.page, card.card), (100, 2))
            self.assertEqual(prompt.call_args_list[0].args[0][-1], 'Pages 91–100')
            self.assertEqual(prompt.call_args_list[1].args[0][-1], 'Page 100 · 1981–1983')
            self.assertEqual(self.remote.press('select').panel.title, 'Night 1983')
            self.assertEqual(self.remote.pick_page(prompt).state, 'invalid')
            self.assertEqual(self.remote.press('back'), card)
            prompt = Mock(side_effect=[9, -1])
            self.assertEqual(self.remote.pick_page(prompt), card)
            self.assertEqual([call.args[1] for call in prompt.call_args_list], [9, 9])
            read.assert_called_once()

    def test_no_implicit_lookup_or_unnecessary_range(self):
        prompt = Mock(return_value=1)
        self.assertEqual(self.remote.pick_page(prompt).state, 'invalid')
        prompt.assert_not_called()
        self.open(200)
        self.assertEqual(self.remote.pick_page(prompt).page, 2)
        prompt.assert_called_once()

    def test_cancel_or_fault_keeps_card_and_blocks_nested_navigation(self):
        original = self.open()
        for answer in (-1, True, 10, None, RuntimeError()):
            self.assertEqual(self.remote.pick_page(Mock(side_effect=[answer])), original)
        nested = []

        def select(labels, focus):
            nested.append(self.remote.press('back').state)
            return 0

        self.assertEqual(self.remote.pick_page(select), original)
        self.assertEqual(nested, ['busy', 'busy'])

    def test_profile_switch_between_dialogs_drops_results(self):
        self.open()

        def change(labels, focus):
            self.scope = ('other', 2)
            return 9

        prompt = Mock(side_effect=change)
        self.assertEqual(self.remote.pick_page(prompt).state, 'selection_lost')
        prompt.assert_called_once()
