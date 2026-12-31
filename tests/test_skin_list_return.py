"""Guard the journey back from list results without repeating stable title searches."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_remote import SearchRemote
from tools.skin_typing import TypingSearch


class ListReturnTests(TestCase):
    def setUp(self):
        self.scope = 'viewer', 1
        self.probe = Mock(return_value=self.scope)
        lists = [Playlist(1, 'Other', 'viewer', True, (Title('movie', 20, 'Night first'),)),
                 Playlist(2, 'Night', 'viewer', True, tuple(Title('movie', i, f'Night {i}') for i in range(1, 43)))]
        self.catalogue = PlaylistCatalogue(*self.scope, lists, self.probe)
        self.rows = HomeRows(self.catalogue)
        self.remote = SearchRemote(self.rows)
        self.remote.edit(402, 'Night')
        self.remote.flush()
        self.read = self.enterContext(patch.object(self.catalogue, 'search_titles', wraps=self.catalogue.search_titles))

    def test_list_back_restores_page_and_retires_previous_selection(self):
        self.remote.jump(3)
        prior = self.remote.press('right')
        old = self.remote._page
        self.assertEqual(self.remote.matching_lists().state, 'list')
        self.remote.press('select')
        self.assertEqual(self.remote.press('back').state, 'list')
        self.read.reset_mock()
        self.assertEqual(self.remote.press('back'), prior)
        self.read.assert_not_called()
        with self.assertRaises(PlaylistError):
            old.select(self.rows, *old.cards[1][:2])
        self.assertEqual(self.remote.press('select').state, 'details')

    def test_withdrawal_changes_order_and_relocates_original_title(self):
        prior = self.remote.press('right')
        self.remote.matching_lists()
        self.catalogue.revoke(1)
        restored = self.remote.press('back')
        self.assertEqual((restored.card, restored.cards[0]), (0, prior.cards[1]))
        self.read.assert_called_once()

    def test_withdrawal_during_final_profile_probe_cannot_keep_old_alias(self):
        tab = TypingSearch(self.rows)
        tab.edit(402, 'Night')
        tab.flush()

        def withdraw():
            self.catalogue.revoke(1)
            return self.scope

        # Revoke during the second probe, after the projection was counted.
        calls = iter((lambda: self.scope, withdraw, lambda: self.scope, lambda: self.scope))
        self.probe.side_effect = lambda: next(calls)()
        self.assertEqual(tab.local_page(1).cards[0], ('movie', 1, 'Night 1'))

    def test_new_keyboard_edit_during_return_supersedes_prior_projection(self):
        tab = TypingSearch(self.rows)
        tab.edit(402, 'Night')
        tab.flush()

        def edit():
            self.probe.side_effect = None
            tab.edit(402, 'Night 42')
            self.assertIsNone(tab.flush())
            return self.scope

        self.probe.side_effect = edit
        with self.assertRaises(PlaylistError):
            tab.local_page(1)
        self.assertEqual(tab.flush().cards, (('movie', 42, 'Night 42'),))
