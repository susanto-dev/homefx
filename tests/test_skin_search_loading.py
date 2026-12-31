"""One explicit, cancellable Search Trakt read with synthetic data."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock, patch

from tools import skin_unified_search as search
from tools.skin_home import HomeRows
from tools.skin_playlists import Playlist, PlaylistCatalogue, Title
from tools.skin_search_remote import SearchRemote, SearchView


class SearchLoadingTests(TestCase):
    def setUp(self):
        self.probe = Mock(return_value=('viewer', 1))
        movies = tuple(Title('movie', i, f'Night {i}') for i in range(1, 41))
        listing = Playlist(5, 'Night', 'viewer', True, movies)
        self.catalogue = PlaylistCatalogue('viewer', 1, [listing], self.probe)
        self.remote = SearchRemote(HomeRows(self.catalogue))
        self.remote.edit(402, ' nIgHt ')
        self.remote.flush()
        self.remote.jump(2)
        self.card = self.remote.press('right')
        self.action = self.remote.press('down')
        self.response = (Title('show', 1, 'Night Series'), Title('movie', 45, 'Night Sky'))
        self.read = Mock(return_value=self.response)
        self.loading = Mock()
        self.cancelled = Mock(return_value=False)

    def search(self):
        return self.remote.search_trakt(read=self.read, cancelled=self.cancelled,
                                        show_loading=self.loading)

    def test_explicit_only_loading_before_one_read_and_back_to_local_card(self):
        self.remote.press('up')
        self.assertEqual(self.search(), SearchView('invalid'))
        self.loading.assert_not_called()
        self.cancelled.assert_not_called()
        self.read.assert_not_called()
        self.remote.press('down')
        events = []
        self.loading.side_effect = lambda: events.append('loading')
        self.read.side_effect = lambda *args: events.append(args) or self.response
        with patch.object(search, '_trakt_page', wraps=search._trakt_page) as scan:
            result = self.search()
            self.assertEqual(events, ['loading', (' nIgHt ', 402)])
            self.assertEqual(result.cards, (('movie', 45, 'Night Sky'),))
            self.assertEqual(self.search(), SearchView('invalid'))
            self.assertEqual(self.remote.press('back'), self.action)
            self.assertEqual(self.remote.press('up'), self.card)
            scan.assert_called_once()
        self.read.assert_called_once_with(' nIgHt ', 402)

    def test_cancel_before_loading_after_loading_or_after_read_skips_scan_and_can_retry(self):
        for stage in range(3):
            with self.subTest(stage=stage), patch.object(search, '_trakt_page') as scan:
                self.loading.reset_mock()
                self.read.reset_mock()
                self.cancelled.side_effect = [False] * stage + [True]
                self.assertEqual(self.search(), replace(self.action, state='cancelled'))
                self.assertEqual(self.loading.call_count, int(stage > 0))
                self.assertEqual(self.read.call_count, int(stage == 2))
                scan.assert_not_called()
                self.assertEqual(self.remote.flush(), self.action)
        result = self.remote.search_trakt(read=self.read, cancelled=lambda: False)
        self.assertEqual(result.source, 'trakt')
        self.assertEqual(self.remote.press('back'), self.action)
        self.assertEqual(self.remote.press('up'), self.card)

    def test_callback_failure_or_malformed_fixture_retains_focus_and_retry(self):
        for callback in (self.loading, self.cancelled, self.read):
            callback.side_effect = RuntimeError('private')
            self.assertEqual(self.search(), replace(self.action, state='unavailable'))
            callback.side_effect = None
            self.assertEqual(self.remote.flush(), self.action)
        self.read.assert_called_once()
        for response in (None, [], self.response * 2, self.response + (object(),)):
            self.read.return_value = response
            self.assertEqual(self.search(), replace(self.action, state='unavailable'))
            self.assertEqual(self.remote.press('up'), self.card)
            self.remote.press('down')
        self.read.return_value = ()
        self.assertEqual(self.search().state, 'filter')

    def test_profile_loss_before_loading_invokes_no_callback(self):
        self.probe.return_value = ('viewer', 2)
        self.assertEqual(self.search(), SearchView('selection_lost'))
        self.loading.assert_not_called()
        self.cancelled.assert_not_called()
        self.read.assert_not_called()

    def test_local_miss_retains_query_on_cancellation_and_can_retry_without_loading(self):
        self.remote.edit(103, 'Sky')
        miss = self.remote.flush()
        self.assertEqual((miss.state, miss.cards), ('search_trakt', ()))
        result = self.remote.search_trakt(read=self.read, cancelled=lambda: None)
        self.assertEqual(result, replace(miss, state='cancelled'))
        self.read.assert_not_called()
        result = self.remote.search_trakt(read=self.read, cancelled=lambda: False)
        self.read.assert_called_once_with('Sky', 103)
        self.assertEqual(result.cards, (('movie', 45, 'Night Sky'),))
        self.assertEqual(self.remote.press('back'), miss)

    def test_withdrawal_during_loading_stops_before_query(self):
        self.loading.side_effect = lambda: self.catalogue.revoke(5)
        self.assertEqual(self.search(), SearchView('selection_lost'))
        self.read.assert_not_called()
        self.assertEqual(self.remote.flush(), SearchView('input'))

    def test_profile_loss_in_failing_reader_overrides_retry(self):
        def fail(*args):
            self.probe.return_value = ('other', 1)
            raise RuntimeError('private')

        self.read.side_effect = fail
        self.assertEqual(self.search(), SearchView('selection_lost'))
        self.assertEqual(self.search(), SearchView('invalid'))
        self.read.assert_called_once()

    def test_profile_loss_in_final_cancellation_probe_discards_fixture(self):
        def check():
            if self.read.called:
                self.probe.return_value = ('other', 1)
            return False

        self.cancelled.side_effect = check
        with patch.object(search, '_trakt_page') as scan:
            self.assertEqual(self.search(), SearchView('selection_lost'))
            scan.assert_not_called()

    def test_nested_keys_and_repeated_select_are_busy_even_during_loading(self):
        nested = []

        def pump(*args):
            nested.append((self.search(), self.remote.press('back'),
                           self.remote.edit(401, 'Day'), self.remote.close()))
            return self.response if args else False

        self.loading.side_effect = self.read.side_effect = self.cancelled.side_effect = pump
        self.assertEqual(self.search().source, 'trakt')
        self.assertEqual(nested, [(SearchView('busy'), SearchView('busy'), False, False)] * 5)
        self.read.assert_called_once()
