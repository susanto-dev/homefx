"""Retry a malformed explicit response on a distant local Search card."""
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, PlaylistError, Title
from tools.skin_search_remote import SearchRemote, SearchView


class DistantRetryTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        lists = tuple(Playlist(k + 1, 'Films', 'viewer', True, tuple(
            Title('movie', i, f'Night {i}') for i in range(k * 2000 + 1, k * 2000 + 2001))) for k in range(5))
        self.catalogue = PlaylistCatalogue(*self.scope, lists, self.probe)
        self.remote = remote = SearchRemote(HomeRows(self.catalogue))
        remote.edit(402, 'Night')
        remote.flush()
        self.card = remote.find_title('Night 9999')
        self.assertEqual((self.card.page, self.card.card), (500, 18))
        self.action = remote.press('down')
        self.response = (Title('movie', 7, 'Night Sky'),)
        self.read = Mock(return_value=self.response * 2)
        self.probe.reset_mock()

    def lookup(self):
        return self.remote.search_trakt(read=self.read, cancelled=lambda: False)

    def test_retry_does_not_rescan_the_catalogue_or_revive_the_old_token(self):
        previous = self.remote._page
        with patch.object(self.catalogue, '_title_matches', wraps=self.catalogue._title_matches) as scans:
            self.assertEqual(self.lookup().state, 'unavailable')
            self.assertEqual(scans.call_count, 0)
            self.assertEqual(self.remote.flush(), self.action)
            with self.assertRaises(PlaylistError):
                previous._origin.check(self.remote._rows)
            self.read.assert_called_once()
            self.read.return_value = self.response
            self.assertEqual(self.lookup().source, 'trakt')
            self.assertEqual(self.remote.press('back'), self.action)
            self.assertEqual(self.remote.press('up'), self.card)
            self.assertEqual(self.read.call_count, 2)
            self.assertEqual(scans.call_count, 0)

    def test_withdrawal_in_final_access_check_cannot_reuse_old_title(self):
        def withdraw():
            if self.probe.call_count == 11:
                self.catalogue.revoke(5)
            return self.scope

        self.probe.side_effect = withdraw
        self.assertEqual(self.lookup(), SearchView('selection_lost'))
        self.assertEqual(self.remote.flush(), SearchView('input'))
        self.read.assert_called_once()

    def test_profile_loss_while_validating_response_retires_the_page(self):
        self.probe.side_effect = lambda: self.scope if self.probe.call_count < 9 else ('other', 5)
        self.assertEqual(self.lookup(), SearchView('selection_lost'))
        self.assertEqual(self.remote.flush(), SearchView('input'))
        self.read.assert_called_once()
