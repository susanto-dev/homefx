"""Keep local Find separate from a temporary explicit lookup."""
from unittest import TestCase
from unittest.mock import Mock

from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class LocalFindReturnTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=('viewer', 4))
        titles = tuple(Title('movie', i, f'Night {i}' + (' Bay' if i in (1, 22, 1999) else ''))
                       for i in range(1, 2000))
        lists = (Playlist(1, 'Movies', 'viewer', True, titles),
                 Playlist(2, 'Other', 'viewer', True, (Title('show', 1, 'Sea'),)))
        self.catalogue = PlaylistCatalogue('viewer', 4, lists, self.probe)
        self.remote = remote = SearchRemote(HomeRows(self.catalogue))
        remote.edit(402, 'Night')
        remote.flush()
        self.first = remote.find_title('Bay')
        self.second = remote.find_next()
        self.action = remote.press('down')
        self.read = Mock(return_value=(Title('movie', 20, 'Night Sky'),))

    def test_independent_response_find_then_continue_local_without_retyping(self):
        remote = self.remote
        remote.search_trakt(read=self.read, cancelled=lambda: False)
        self.assertTrue(remote.find_title('Sky').matched)
        self.assertEqual(remote.press('back'), self.action)
        self.assertEqual(remote.press('up'), self.second)
        self.assertEqual(remote.find_previous(), self.first)
        self.assertEqual(remote.find_next(), self.second)
        self.assertEqual(remote.find_next().page, 100)
        self.read.assert_called_once_with('Night', 402)

    def test_advance_from_returned_card_needs_no_second_keyboard_entry(self):
        remote = self.remote
        self.probe.reset_mock()
        remote.search_trakt(read=self.read, cancelled=lambda: False)
        self.assertEqual(remote.press('back'), self.action)
        self.assertEqual(remote.press('up'), self.second)
        last = remote.find_next()
        self.assertEqual((last.page, last.card), (100, 18))
        self.assertEqual(self.probe.call_count, 18)
        self.read.assert_called_once_with('Night', 402)

    def test_cancel_failure_and_retry_do_not_consume_the_local_match(self):
        remote = self.remote
        self.assertEqual(remote.search_trakt(read=self.read, cancelled=lambda: True).state, 'cancelled')
        self.read.assert_not_called()
        self.assertEqual(remote.press('up'), self.second)
        remote.press('down')
        self.assertEqual(remote.search_trakt(read=lambda *_: None, cancelled=lambda: False).state, 'unavailable')
        self.assertEqual(remote.press('up'), self.second)
        self.assertEqual(remote.find_next().page, 100)

    def test_withdrawal_even_outside_results_expires_the_old_offsets(self):
        remote = self.remote
        remote.search_trakt(read=self.read, cancelled=lambda: False)
        self.catalogue.revoke(2)
        self.assertEqual(remote.press('back'), self.action)
        self.assertIsNone(remote.press('up').matched)
        self.assertEqual(remote.find_next(), SearchView('invalid'))

    def test_miss_does_not_make_an_unrelated_title_selectable_after_return(self):
        remote = self.remote
        remote.press('up')
        miss = remote.find_title('absent')
        remote.press('down')
        remote.search_trakt(read=self.read, cancelled=lambda: False)
        remote.press('back')
        self.assertEqual(remote.press('up'), miss)
        self.assertEqual(remote.press('select'), miss)

    def test_withdrawal_drops_offsets_but_cannot_authorize_a_miss(self):
        remote = self.remote
        remote.press('up')
        miss = remote.find_title('absent')
        remote.press('down')
        remote.search_trakt(read=self.read, cancelled=lambda: False)
        self.catalogue.revoke(2)
        remote.press('back')
        self.assertEqual(remote.press('up'), miss)
        self.assertEqual(remote.press('select'), miss)
        self.assertEqual(remote.find_next(), SearchView('invalid'))
        self.assertEqual(remote.find_title('Bay'), self.first)

    def test_edit_and_profile_loss_discard_saved_find(self):
        remote = self.remote
        remote.edit(402, 'Night')
        remote.flush()
        remote.press('down')
        self.assertIsNone(remote.press('up').matched)
        self.assertEqual(remote.find_next(), SearchView('invalid'))
        remote.find_title('Bay')
        remote.press('down')
        self.probe.return_value = ('other', 5)
        self.assertEqual(remote.press('up'), SearchView('selection_lost'))
        self.assertEqual(remote.find_next(), SearchView('invalid'))
