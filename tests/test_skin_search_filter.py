"""Keep a visible title across explicit Search filter changes."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_unified_search as search
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class SearchFilterTests(TestCase):
    def setUp(self):
        self.scope = ('viewer', 4)
        self.probe = Mock(return_value=self.scope)
        self.items = tuple(Title(kind, i, f'Night {kind} {i}') for i in range(1, 1001)
                           for kind in ('show', 'movie'))
        self.catalogue = PlaylistCatalogue(*self.scope, [
            Playlist(1, 'Films', 'viewer', True, self.items)], self.probe)
        self.rows = HomeRows(self.catalogue)

    def last_movie(self, read=None):
        remote = SearchRemote(self.rows)
        remote.edit(401, ' Night ')
        remote.flush()
        if read is not None:
            remote.press('down')
            remote.search_trakt(read=read, cancelled=lambda: False)
        initial = remote.find_title('movie 999')
        self.assertEqual((initial.page, initial.card), (100, 17))
        self.probe.reset_mock()
        return remote, initial

    def test_filter_once_instead_of_returning_to_first_page_and_finding_again(self):
        for source in ('local', 'trakt'):
            read = Mock(return_value=self.items) if source == 'trakt' else None
            with self.subTest(source=source), patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
                remote, _ = self.last_movie(read)
                for key in ('up', 'right', 'down'):
                    remote.press(key)
                baseline = remote.find_title('movie 999')
                before = self.probe.call_count

                remote, original = self.last_movie(read)
                scan.reset_mock()
                movies = remote.filter_results(402)
                self.assertEqual((before, self.probe.call_count), (10, 2))
                self.assertEqual(movies, replace(baseline, matched=None))
                self.assertEqual((movies.page, movies.card), (50, 18))
                self.assertEqual(remote.press('select').panel.title, 'Night movie 999')
                self.assertEqual(remote.filter_results(401), SearchView('invalid'))
                self.assertEqual(remote.press('back'), movies)
                self.assertEqual(remote.filter_results(401), replace(original, matched=None))
                if read is not None:
                    self.assertEqual(remote.press('back').state, 'search_trakt')
                    self.assertEqual(remote.press('up').card, 0)
                    self.assertEqual(read.call_count, 2)
                scan.assert_not_called()

    def test_exclusion_or_failed_find_leaves_focus_on_filter(self):
        for miss in (False, True):
            remote, _ = self.last_movie()
            if miss:
                self.assertFalse(remote.find_title('absent').matched)
            view = remote.filter_results(402 if miss else 403)
            self.assertEqual((view.state, view.page, view.card), ('filter', 1, None))
            self.assertEqual(remote.press('select').state, 'card')

    def test_withdrawal_during_local_filter_discards_results(self):
        remote, _ = self.last_movie()
        self.probe.side_effect = lambda: self.catalogue.revoke(1) or self.scope
        self.assertEqual(remote.filter_results(402), SearchView('selection_lost'))
        self.assertEqual(remote.flush(), SearchView('input'))

    def test_profile_switch_during_response_filter_discards_results(self):
        remote, _ = self.last_movie(Mock(return_value=self.items))
        self.probe.return_value = ('viewer', 5)
        self.assertEqual(remote.filter_results(402), SearchView('selection_lost'))
        self.assertEqual(remote.flush(), SearchView('input'))

    def test_broadening_movie_only_response_does_not_invent_shows_or_run_a_new_query(self):
        remote = SearchRemote(self.rows)
        remote.edit(402, 'Night')
        local = remote.flush()
        remote.press('down')
        read = Mock(return_value=(self.items[1],))
        remote.search_trakt(read=read, cancelled=lambda: False)
        mixed = remote.filter_results(401)
        self.assertEqual((mixed.source, mixed.cards), ('trakt', (('movie', 1, 'Night movie 1'),)))
        shows = remote.filter_results(403)
        self.assertEqual((shows.state, shows.cards, shows.card), ('filter', (), None))
        self.assertEqual(remote.press('back').state, 'search_trakt')
        self.assertEqual(remote.press('up'), local)
        read.assert_called_once_with('Night', 402)

    def test_same_filter_preserves_find_and_invalid_input_does_not_erase_results(self):
        remote, original = self.last_movie()
        self.assertEqual(remote.filter_results(True), SearchView('invalid'))
        self.assertEqual(remote.filter_results(103), SearchView('invalid'))
        self.probe.assert_not_called()
        self.assertEqual(remote.filter_results(401), original)
        self.assertEqual(remote.find_title('movie 999'), original)
